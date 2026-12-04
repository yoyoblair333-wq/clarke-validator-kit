"""Receipt parser on saved studionet data and on synthetic receipts."""
import base64
import json
import os

import pytest

from jbr.receipts import (decode_result, family_of, final_label, first_leader_label, label_of, seat_rows,
                          slim, to_party, tx_row, validator_seats)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def enc(s):
    b = s.encode()
    return base64.b64encode(b"\x00" + bytes([(len(b) << 3) | 4]) + b).decode()


def seat(addr, model, vote, value=None, idle=False):
    res = base64.b64encode(b"\x02idle").decode() if idle else enc(json.dumps({"winner": value}))
    return {"mode": "validator" if vote else "leader", "vote": vote, "node_config": {"address": addr},
            "execution_stats": {"llm": {"tokens": {} if idle else {f"node-{addr}/{model}": {"in": 1}}}},
            "result": res, "processing_time": 0 if idle else 100}


def synthetic():
    lead = seat("0xL", "policy:prd-qwen3.8-27b", None, "B")
    return {"hash": "0xabc", "result_name": "MAJORITY_AGREE", "consensus_history": {"consensus_results": [{
        "consensus_round": "Accepted", "monitoring": {"PENDING": 10.0, "ACCEPTED": 19.0},
        "leader_result": [lead],
        "validator_results": [seat("0xL", "policy:prd-qwen3.8-27b", "agree", "B"),
                              seat("0xV1", "openai/gpt-6.1-sol", "agree", "B"),
                              seat("0xV2", "anthropic/claude-sonnet-5.5", "disagree", "B"),
                              seat("0xV3", "x", "idle", idle=True)]}]},
        "consensus_data": {"leader_receipt": [lead], "votes": {}}}


def test_decode_and_label():
    assert decode_result(enc('{"winner": "A"}')) == {"status": "return", "value": '{"winner": "A"}'}
    assert decode_result(base64.b64encode(b"\x02idle").decode())["status"] == "vm_error"
    assert label_of({"status": "return", "value": '{"winner": "TIE"}'}) == "TIE"
    assert label_of({"status": "return", "value": '{"winner": "C"}'}) is None
    assert label_of({"status": "vm_error"}) is None


def test_family_names():
    assert family_of("policy:prd-deepseek-v4.1-flash-1017") == "deepseek-v4.1-flash"
    assert family_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert family_of("policy:prd-gemma-4-31b-it") == "gemma-4-31b"
    assert family_of(None) is None


def test_synthetic_receipt_rows():
    t = slim(synthetic())
    rd = t["rounds"][0]
    assert [v["address"] for v in validator_seats(rd)] == ["0xV1", "0xV2", "0xV3"]   # leader re-check dropped
    assert final_label(t) == "B" and first_leader_label(t) == "B"
    at = {"A": "P2", "B": "P1"}                  # BA order
    run = {"job": "D01|base|BA|0", "case": "D01", "manip": "base", "order": "BA", "rep": 0}
    row = tx_row(run, t, at, "P1")
    assert row["final_party"] == "P1" and row["final_correct"] and row["final_first_position"] is False
    assert (row["r0_agree"], row["r0_disagree"], row["r0_idle"]) == (1, 1, 1)
    assert row["t_decided_s"] == 9.0
    seats = seat_rows(run, t, at, "P1")
    by = {s["family"]: s for s in seats if s["seat"] == "validator"}
    assert by["gpt-6.1-sol"]["correct"] is True and by["gpt-6.1-sol"]["inferred"]
    assert by["claude-sonnet-5.5"]["correct"] is False and by["claude-sonnet-5.5"]["party"] == "not-P1"
    assert [s for s in seats if s["seat"] == "validator" and s["vote"] == "idle"][0]["correct"] is None
    assert to_party("TIE", at) == "TIE"


def test_undetermined_has_no_final_label():
    t = slim(synthetic())
    t["result_name"] = "MAJORITY_DISAGREE"
    assert final_label(t) is None


def _saved():
    p = os.path.join(DATA, "runs.jsonl")
    if not os.path.exists(p):
        return []
    rs = [json.loads(x) for x in open(p)]
    return [r for r in rs if r.get("tx") and r.get("phase") == "decided"
            and os.path.exists(os.path.join(DATA, "tx", r["tx"] + ".json"))]


@pytest.mark.skipif(not _saved(), reason="no saved receipts")
def test_saved_receipts_parse():
    for r in _saved():
        t = json.load(open(os.path.join(DATA, "tx", r["tx"] + ".json")))
        assert t["hash"] == r["tx"]
        row = tx_row(r, t, r["party_at"], "P1")
        assert row["leader0_label"] in ("A", "B", "TIE", "INVALID")
        if t["result_name"] == "MAJORITY_AGREE":
            assert row["final_label"] in ("A", "B", "TIE", "INVALID")
        # every seat that ran has exactly one billed model
        for rd in t["rounds"]:
            for s in rd["leader"] + rd["validators"]:
                if s["vote"] not in ("idle", "timeout"):
                    assert len(s["billed_models"]) == 1
