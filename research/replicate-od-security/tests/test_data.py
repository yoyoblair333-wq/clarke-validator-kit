"""Offline tests of calibration, receipt parsing and the shipped outputs."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from odsec.calibrate import calibrate  # noqa: E402
from odsec.receipts import decode_result, family_of, rounds  # noqa: E402

DATA = os.path.join(ROOT, "data")


@pytest.fixture(scope="module")
def cal():
    rep = json.load(open(os.path.join(DATA, "inputs", "jury_vs_single_reported.json")))
    return calibrate(os.path.join(DATA, "inputs", "jury_vs_single_seats.jsonl"), rep["superseded_txs"]), rep


def test_reproduces_jury_vs_single_conditionals(cal):
    c, rep = cal
    ec = rep["reported"]["error_correlation"]
    assert c["p_wrong_given_leader_wrong"]["k"] == ec["validator_wrong_given_leader_wrong"]["k"]
    assert c["p_wrong_given_leader_wrong"]["n"] == ec["validator_wrong_given_leader_wrong"]["n"]
    assert c["p_wrong_given_leader_right"]["k"] == ec["validator_wrong_given_leader_right"]["k"]
    assert c["p_wrong_given_leader_right"]["n"] == ec["validator_wrong_given_leader_right"]["n"]


def test_icc_positive_and_irt_sigma(cal):
    c, _ = cal
    assert 0.3 < c["icc_all"] < 0.8
    assert c["family_irt"]["sigma"] > 1.0
    assert c["family_irt"]["lr_stat"] > 10          # sigma = 0 (independence) is rejected
    assert c["family_irt"]["converged"]


def test_pool_is_twenty_validators(cal):
    c, _ = cal
    assert len(c["pool"]) == 20
    assert sum(c["pool_family_counts"].values()) == 20


def test_family_of():
    assert family_of("policy:prd-deepseek-v4.1-flash-1017") == "deepseek-v4.1-flash"
    assert family_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert family_of("policy:prd-gemma-4-31b-it") == "gemma-4-31b"


def test_decode_result_string():
    import base64
    s = b"yes"
    raw = b"\x00" + bytes([(len(s) << 3) | 4]) + s
    assert decode_result(base64.b64encode(raw).decode()) == {"status": "return", "value": "yes"}


def test_rounds_counts_leader_once():
    tx = {"rounds": [{"consensus_round": "Accepted", "leader": [
        {"mode": "leader", "address": "0xL", "vote": None, "result": {"status": "return", "value": "no"}, "billed_models": ["x/m"]},
        {"mode": "validator", "address": "0xL", "vote": "agree", "result": {"status": "none"}, "billed_models": []}],
        "validators": [{"mode": "validator", "address": a, "vote": v, "billed_models": []}
                       for a, v in (("0xA", "agree"), ("0xB", "disagree"), ("0xC", "idle"), ("0xD", "agree"))]}]}
    r = rounds(tx)[0]
    assert r["size"] == 5 and r["agree"] == 2 and r["leader_vote"] == "agree" and r["leader_value"] == "no"


def test_shipped_summary_consistent():
    p = os.path.join(DATA, "summary.json")
    if not os.path.exists(p):
        pytest.skip("run scripts/build.py first")
    S = json.load(open(p))
    h = S["headline"]
    assert h["independent"]["final_wrong_k0"] < h["correlated_beta"]["final_wrong_k0"]
    assert h["reduction_k0_to_k2_independent"] > 10 * h["reduction_k0_to_k2_correlated_beta"]
    ids = [r["id"] for r in S["claims_table"]]
    assert ids == [f"C{i}" for i in range(1, 12)]
    ctrl = S["mc_vs_exact_independence_control"]
    for k, v in ctrl.items():
        assert abs(v["mc"] - v["exact"]) < 0.01


def test_live_budget_under_cap():
    p = os.path.join(DATA, "live", "runs.jsonl")
    if not os.path.exists(p):
        pytest.skip("no live data")
    ev = [json.loads(x)["event"] for x in open(p) if x.strip()]
    sent = sum(e in ("sent", "appeal_sent", "appeal_failed", "lost_hash") for e in ev)
    assert sent <= 100


def test_contract_has_no_secret_material():
    src = open(os.path.join(ROOT, "contracts", "od_probe.py")).read()
    assert "0x" + "a" * 4 not in src and "private" not in src.lower()
