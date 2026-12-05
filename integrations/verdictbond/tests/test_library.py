"""Pure rules (verdictbond.py), the receipt reader, the corpus and the calibration outputs. Offline."""
import json
from pathlib import Path

import pytest

import verdictbond as vb
import calibrate as cal
from vbtools import receipts as R
from vbtools import corpus as CO
from vbtools import cases as CS

ROOT = Path(__file__).resolve().parents[1]
CALIB = json.loads((ROOT / "data" / "calibration.json").read_text())


def sig(**kw):
    s = {"rounds": 1, "rotations": 0, "disagree": 0, "timeouts": 0, "families": 3, "leader_only": 0, "undetermined": 0}
    s.update(kw)
    return s


# ------------------------------------------------------------------ tiers and pricing

@pytest.mark.parametrize("kw,tier", [
    ({}, "CALM"), ({"disagree": 1}, "MURMUR"), ({"disagree": 2, "timeouts": 3}, "MURMUR"),
    ({"disagree": 3}, "CONTESTED"), ({"rounds": 2, "rotations": 1}, "CONTESTED"),
    ({"leader_only": 1, "families": 1}, "UNWITNESSED"), ({"undetermined": 1, "disagree": 9}, "UNDETERMINED"),
    ({"leader_only": 1, "undetermined": 1}, "UNDETERMINED"), ({"timeouts": 4}, "CALM"),
])
def test_tiers(kw, tier):
    assert vb.vb_tier(sig(**kw)) == tier


def test_table_is_the_train_fit():
    """The contract prices with exactly the table calibrate.py fitted on the train split."""
    assert {t: list(v) for t, v in vb.VB_TABLE.items()} == CALIB["tier_table_bps"]
    assert set(vb.VB_TABLE) == set(vb.VB_TIERS)


def test_quote_math():
    q = vb.vb_quote(10000, sig())
    risk, load = vb.VB_TABLE["CALM"]
    assert q["premium_bps"] == risk + load + vb.VB_MARGIN_BPS
    assert q["premium"] == -(-10000 * q["premium_bps"] // 10000)
    assert vb.vb_quote(1, sig(disagree=5))["premium"] == 1          # rounds up, capped at payout
    assert vb.vb_quote(3, sig())["premium"] == 1
    with pytest.raises(vb.VbError):
        vb.vb_quote(0, sig())
    with pytest.raises(vb.VbError):
        vb.vb_quote(vb.VB_MAX_PAYOUT + 1, sig())


def test_premium_increases_with_risk_tier_order():
    p = {t: vb.vb_quote(10000, s)["premium"] for t, s in [
        ("CALM", sig()), ("UNWITNESSED", sig(leader_only=1)), ("UNDETERMINED", sig(undetermined=1))]}
    assert p["CALM"] < p["UNWITNESSED"] < p["UNDETERMINED"]
    assert vb.vb_quote(10000, sig(disagree=1))["premium"] > p["CALM"]


@pytest.mark.parametrize("bad", [
    {"rounds": 1}, dict(sig(), extra=1), sig(rounds=0), sig(disagree=-1), sig(leader_only=2),
    sig(rotations=1), sig(families=True), sig(timeouts="1"), "not json", "[]",
])
def test_signals_rejected(bad):
    with pytest.raises(vb.VbError):
        vb.vb_signals(bad)


def test_signals_ok_from_json():
    assert vb.vb_signals(json.dumps(sig(disagree=2))) == sig(disagree=2)


@pytest.mark.parametrize("text,ok", [("YES,NO", True), ("A,B,C", True), ("YES", False), ("YES,YES", False),
                                     ("yes,no", False), ("A,B,C,D,E,F,G", False), ("YES, NO", True)])
def test_labels(text, ok):
    if ok:
        assert vb.vb_labels(text)
    else:
        with pytest.raises(vb.VbError):
            vb.vb_labels(text)


def test_verdict_of():
    assert vb.vb_verdict_of({"status": "OK", "answer": {"verdict": "NO"}}) == "NO"
    assert vb.vb_verdict_of({"status": "INVALID_OUTPUT", "answer": {}}) == vb.VB_NO_VERDICT
    assert vb.vb_verdict_of(None) == vb.VB_NO_VERDICT


def test_epoch():
    assert vb.vb_epoch("1970-01-01T00:01:00Z") == 60
    assert vb.vb_epoch("2026-12-04T22:37:32.123+00:00") == vb.vb_epoch("2026-12-04T22:37:32Z")


# ------------------------------------------------------------------ settlement

def bond(state="ACTIVE", v="YES"):
    return {"state": state, "insured_verdict": v, "payout": 1000, "premium": 50}


@pytest.mark.parametrize("b,verdict,state,buyer,uw", [
    (bond(), "YES", "EXPIRED", 0, 1050), (bond(), "NO", "PAID", 1000, 50),
    (bond(state="OFFERED"), "NO", "REFUNDED", 50, 0), (bond(v="YES"), vb.VB_NO_VERDICT, "PAID", 1000, 50),
])
def test_settlement(b, verdict, state, buyer, uw):
    s = vb.vb_settlement(b, {"verdict": verdict, "deadline": 100}, 101)
    assert (s["state"], s["to_buyer"], s["to_underwriter"]) == (state, buyer, uw)
    assert s["to_buyer"] + s["to_underwriter"] == (b["payout"] + b["premium"] if b["state"] == "ACTIVE" else b["premium"])


def test_settlement_guards():
    with pytest.raises(vb.VbError):
        vb.vb_settlement(bond(), {"verdict": "YES", "deadline": 100}, 100)        # window closes AFTER the deadline second
    with pytest.raises(vb.VbError):
        vb.vb_settlement(bond(state="PAID"), {"verdict": "YES", "deadline": 100}, 200)


# ------------------------------------------------------------------ receipts

def test_family():
    assert R.family("policy:prd-gpt-6.1-sol") == "gpt"
    assert R.family("openai/gpt-6.1-sol") == "gpt"
    assert R.family("google/gemini-3.5-flash-lite") == "gemini"
    assert R.family("policy:prd-qwen3.8-27b") == "qwen"
    assert R.family(None) == ""


def _rounds_tx(rounds, result="MAJORITY_AGREE", rot=0, leader_only=False):
    return {"result_name": result, "rotation_count": rot, "leader_only": leader_only, "rounds": rounds}


def _round(leader_model, votes):
    return {"consensus_round": "Accepted",
            "leader": [{"mode": "leader", "vote": None, "configured_model": leader_model, "execution_result": "SUCCESS"},
                       {"mode": "validator", "vote": "agree", "configured_model": leader_model, "execution_result": "SUCCESS"}],
            "validators": [{"mode": "validator", "vote": v, "configured_model": m,
                            "execution_result": "ERROR" if v == "idle" else "SUCCESS"} for v, m in votes]}


def test_signals_rounds_shape():
    tx = _rounds_tx([_round("policy:prd-gpt-6.1-sol", [("disagree", "anthropic/claude-sonnet-5.5"), ("disagree", "policy:prd-qwen3.8-27b"),
                                                         ("disagree", "google/gemini-3.5-flash-lite"), ("idle", None)]),
                     _round("policy:prd-grok-4.3", [("agree", "anthropic/claude-sonnet-5.5"), ("timeout", "policy:prd-glm-5.3"),
                                                    ("agree", "policy:prd-qwen3.8-27b"), ("idle", None)])], rot=1)
    s = R.signals(tx)
    assert (s["rounds"], s["rotations"], s["disagree"], s["disagree_last"], s["timeouts"], s["idle"]) == (2, 1, 3, 0, 1, 2)
    assert s["families"] == 3 and s["leader_family"] == "grok" and s["undetermined"] == 0 and s["leader_only"] == 0


def test_signals_raw_shape_and_leader_only():
    raw = {"result_name": "MAJORITY_DISAGREE", "rotation_count": 0, "consensus_history": {"consensus_results": [
        {"consensus_round": "Undetermined",
         "leader_result": [{"mode": "leader", "vote": None, "node_config": {"model": "policy:prd-glm-5.3"}, "execution_result": "SUCCESS"}],
         "validator_results": [{"vote": "disagree", "node_config": {"model": "policy:prd-gemma-4-31b-it"}, "execution_result": "SUCCESS"}]}]}}
    s = R.signals(raw)
    assert s["undetermined"] == 1 and s["disagree"] == 1 and s["families"] == 2
    lo = _rounds_tx([{"consensus_round": "Accepted", "leader": [{"mode": "leader", "vote": None, "configured_model": "x/gpt-1",
                                                                  "execution_result": "SUCCESS"}], "validators": []}], leader_only=True)
    assert R.signals(lo)["leader_only"] == 1


# ------------------------------------------------------------------ corpus and calibration

@pytest.fixture(scope="module")
def rows():
    return CO.overturn_label(CO.load())


def test_corpus_size(rows):
    assert len(rows) == CALIB["n_verdicts"] and len({r["group"] for r in rows}) == CALIB["n_groups"]
    assert all(r["group_size"] >= 2 for r in rows)


def test_overturn_label_definition(rows):
    by = {}
    for r in rows:
        by.setdefault(r["group"], []).append(r)
    for r in rows[:60]:
        others = [o for o in by[r["group"]] if o["hash"] != r["hash"]]
        assert r["n_others"] == len(others)
        assert r["n_flip"] == sum(o["value"] != r["value"] for o in others)


def test_no_question_in_both_splits(rows):
    tr = {r["group"] for r in rows if not cal.is_test(r["group"])}
    te = {r["group"] for r in rows if cal.is_test(r["group"])}
    assert tr and te and not (tr & te)


def test_split_is_deterministic():
    assert cal.is_test("ml:B2") == cal.is_test("ml:B2")
    assert CALIB["split"]["test_groups"] + CALIB["split"]["train_groups"] == CALIB["n_groups"]


def test_brier_formula_equals_explicit_pairs(rows):
    sub = rows[:80]
    by = {}
    for r in rows:
        by.setdefault(r["group"], []).append(r)
    explicit = 0.0
    for r in sub:
        others = [o for o in by[r["group"]] if o["hash"] != r["hash"]]
        explicit += sum((0.3 - (o["value"] != r["value"])) ** 2 for o in others) / len(others)
    assert abs(cal.brier(sub, lambda r: 0.3) - explicit / len(sub)) < 1e-12


def test_auc_perfect_and_null():
    a = [{"q": 1.0, "s": 0.9}, {"q": 0.0, "s": 0.1}]
    assert cal.auc(a, lambda r: r["s"]) == 1.0
    assert cal.auc(a, lambda r: 0.5) == 0.5


def test_calibration_headlines_sane():
    s = CALIB["test_scores"]
    assert s["tier"]["brier"] < s["base"]["brier"] and 0 < s["tier"]["bss"] < 1
    assert s["tier"]["auc"] > 0.5
    assert [c["tier"] for c in CALIB["calibration_curve_test"]] == list(vb.VB_TIERS)


def test_tier_fit_shrinks_toward_base():
    rows_ = [{"tier": "CALM", "q": 0.0}] * 8 + [{"tier": "MURMUR", "q": 1.0}] * 2
    base, t = cal.fit_tiers(rows_)
    assert base == 0.2
    assert abs(t["MURMUR"]["p"] - (2 + 2 * 0.2) / 4) < 1e-12
    assert abs(t["CONTESTED"]["p"] - 0.2) < 1e-12                  # empty tier = base rate


# ------------------------------------------------------------------ demo cases

def test_demo_cases():
    cs = CS.load()
    assert len(cs) == 12 and len({c["id"] for c in cs}) == 12
    assert sum(not c["underwrite"] for c in cs) == 2
    import glshield
    for c in cs:
        assert 10 <= len(c["question"]) <= vb.VB_MAX_QUESTION
        assert glshield.gls_sanitize(c["question"], html=False, reserved=("verdict",))["removed"] == 0


def test_signals_raw_shape_primary_model():
    """Studionet's newer receipts put the model under node_config.primary_model."""
    raw = {"result_name": "MAJORITY_AGREE", "rotation_count": 0, "consensus_history": {"consensus_results": [
        {"consensus_round": "Accepted",
         "leader_result": [{"mode": "leader", "vote": None, "execution_result": "SUCCESS",
                            "node_config": {"primary_model": {"model": "policy:prd-gemma-4-31b-it"}}}],
         "validator_results": [{"vote": "agree", "execution_result": "SUCCESS",
                                "node_config": {"primary_model": {"model": "openai/gpt-6.1-sol"}}},
                               {"vote": "idle", "execution_result": "ERROR", "node_config": {"model": "policy:prd-glm-5.3"}}]}]}}
    s = R.signals(raw)
    assert s["families"] == 2 and s["leader_family"] == "gemma" and s["idle"] == 1
