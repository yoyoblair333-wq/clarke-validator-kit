import json

import jsonschema
import pytest

from settlement import inputs, policy, run

POLICY = inputs.HERE / "policy" / "settlement-policy.v1.json"
SCHEMA = inputs.HERE / "policy" / "settlement-policy.schema.json"


@pytest.fixture(scope="module")
def pol():
    return policy.build(inputs.load())


def test_policy_file_is_current_and_valid(pol):
    run.main(["--no-charts"])
    on_disk = json.loads(POLICY.read_text())
    assert on_disk == json.loads(json.dumps(pol))
    jsonschema.validate(on_disk, json.loads(SCHEMA.read_text()))


def test_guards_and_events_resolve(pol):
    for t in pol["tiers"]:
        for g in t["guards"]:
            assert g in pol["guards"]
    assert all(len(v) == 66 for v in pol["events"].values())
    assert pol["defaultTier"] == "T2_IRREVERSIBLE"


def test_irreversible_tiers_wait_for_finality(pol):
    tiers = {t["id"]: t for t in pol["tiers"]}
    assert tiers["T2_IRREVERSIBLE"]["waitFor"] == "FINALIZED"
    assert tiers["T3_BRIDGE"]["waitFor"] == "FINALIZED"
    assert tiers["T1_FAST_REVERSIBLE"]["minSecondsAfterDecision"] == 180


def _acc(**kw):
    base = dict(status=5, decision_ts=1000, decision_id="1", first_decision_id="1", window_seconds=1800)
    base.update(kw)
    return policy.TxView(**base)


@pytest.mark.parametrize("tx,now,act,why", [
    (_acc(), 1100, False, "waiting"),
    (_acc(), 1180, True, "guards passed"),
    (_acc(appeal_seen=True), 1500, False, "appeal on this"),
    (_acc(upstream_open_appeal=True), 1500, False, "upstream"),
    (_acc(decision_id="2"), 1500, False, "decision changed"),
    (_acc(decision_active=False), 1500, False, "decision changed"),
    (_acc(window_seconds=30), 1500, False, "fast lane off"),
    (_acc(window_seconds=None), 1500, False, "fast lane off"),
    (_acc(status=12), 1500, False, "not Accepted"),
    (_acc(receipt_success=False), 1500, False, "receipt"),
])
def test_fast_lane(pol, tx, now, act, why):
    ok, reason = policy.decide(pol, "T1_FAST_REVERSIBLE", tx, now)
    assert ok is act and why in reason


def test_caps(pol):
    caps = {"maxValuePerTx": 10, "maxUnfinalizedExposure": 50}
    assert policy.decide(pol, "T1_FAST_REVERSIBLE", _acc(), 2000, value=11, caps=caps)[0] is False
    assert policy.decide(pol, "T1_FAST_REVERSIBLE", _acc(), 2000, value=5, unfinalized_exposure=46, caps=caps)[0] is False
    assert policy.decide(pol, "T1_FAST_REVERSIBLE", _acc(), 2000, value=5, unfinalized_exposure=10, caps=caps)[0] is True


def test_finalized_tiers(pol):
    assert policy.decide(pol, "T2_IRREVERSIBLE", _acc(), 99999)[0] is False
    assert policy.decide(pol, "T2_IRREVERSIBLE", _acc(status=7), 0)[0] is True
    assert policy.decide(pol, "T0_PROVISIONAL", _acc(), 1000)[0] is True
    with pytest.raises(KeyError):
        policy.decide(pol, "NOPE", _acc(), 0)
