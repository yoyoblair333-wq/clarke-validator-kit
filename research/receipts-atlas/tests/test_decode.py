"""The independent decoder on every receipt shape the kit uses (small inline records modelled on real ones)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas import decode as D  # noqa: E402

A1, A2, A3 = "0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40
H = "0x" + "ab" * 32


def raw_seat(addr, mode, vote, model="policy:prd-gpt-6.1-sol", bill=None, ms=1200):
    s = {"mode": mode, "vote": vote, "execution_result": "SUCCESS", "processing_time": ms,
         "node_config": {"address": addr, "primary_model": {"model": model, "provider": "llm-router"}}}
    if bill:
        s["execution_stats"] = {"llm": {"tokens": {f"node-{bill}/{model}": {"input": 400, "output": 100, "total": 500}}}}
    return s


def raw_tx(rounds=1):
    crs = [{"consensus_round": "Rotate" if i < rounds - 1 else "Accepted",
            "monitoring": {"PENDING": 100.0 + i, "ACCEPTED": 104.5 + i},
            "leader_result": [raw_seat(A1, "leader", None, bill=A1), raw_seat(A1, "validator", "agree")],
            "validator_results": [raw_seat(A2, "validator", "disagree", "google/gemini-3.5-flash-lite", bill=A2),
                                  raw_seat(A3, "validator", "idle", ms=0)]} for i in range(rounds)]
    return {"hash": H, "to_address": A3, "from_address": A2, "created_at": "2026-12-04T03:00:00.5+00:00",
            "status": "FINALIZED", "result_name": "MAJORITY_AGREE", "rotation_count": rounds - 1,
            "consensus_history": {"consensus_results": crs, "current_monitoring": {"FINALIZED": 200.0}},
            "fees": {"deposit": "10", "consumed": {"executionConsumed": "7", "leaderTimeunitsUsed": "1"}}}


def test_raw_history_rounds_roles_and_bills():
    n = D.normalize_tx(raw_tx(2))
    assert n["kind"] == "raw_history" and n["n_rounds"] == 2 and n["rotation_count"] == 1
    roles = [s["role"] for s in n["rounds"][0]["seats"]]
    assert roles == ["leader", "leader_check", "validator", "validator"]
    v = n["rounds"][0]["seats"][2]
    assert v["billed_node"] == A2 and v["tokens_in"] == 400 and v["tokens_out"] == 100 and v["vote"] == "disagree"
    assert n["finalized_ts"] == 200.0 and n["accepted_ts"] == 104.5 and n["execution_consumed"] == 7


def test_python_repr_strings_are_read():
    t = raw_tx()
    t["consensus_history"] = repr(t["consensus_history"])
    assert D.normalize_tx(t)["kind"] == "raw_history"


def test_compact_rounds_and_vote_lists():
    rec = {"hash": H, "rounds": [{"consensus_round": "Accepted", "leader_model": ["policy:prd-glm-5.3"] * 2,
                                  "votes": "['idle', 'agree', 'agree', 'disagree']",
                                  "validator_models": ["policy:prd-grok-4.3"] * 4}], "result_name": "MAJORITY_AGREE"}
    n = D.normalize_tx(rec)
    assert n["kind"] == "compact_rounds" and len(n["rounds"][0]["seats"]) == 5
    assert D.short_model(n["rounds"][0]["seats"][1]["configured_model"]) == "grok-4.3"


def test_step_summary_and_last_round():
    step = {"tx": H, "result": "MAJORITY_AGREE", "votes": ["agree", "agree", "idle", "timeout", "agree"],
            "at": "2026-12-04T18:00:00Z"}
    found = list(D.find_records({"network": "studionet", "steps": [step]}))
    assert found and found[0][0] == "tx"
    n = D.normalize_tx(found[0][2])
    assert n["kind"] == "step_votes" and n["result_name"] == "MAJORITY_AGREE" and n["created_ts"] is not None
    lr = {"hash": H, "last_round": {"round": "0", "leader_index": "1", "round_validators": [A1, A2],
                                    "validator_votes": [1, 3]}}
    n = D.normalize_tx(lr)
    assert n["kind"] == "last_round_votes" and [s["vote"] for s in n["rounds"][0]["seats"]] == ["agree", "timeout"]
    assert n["n_rounds"] is None      # last_round.round stays 0 after rotations, so it is not a round count


def test_embedded_receipt_and_seat_rows():
    run = {"steps": [{"name": "x", "tx": H, "result": "MAJORITY_AGREE", "receipt": raw_tx()}]}
    kinds = [D.normalize_tx(r)["kind"] for t, h, r in D.find_records(run) if t == "tx"]
    assert "raw_history" in kinds
    rows = [{"tx": H, "round": 0, "mode": "leader", "vote": None, "label": "policy:prd-glm-5.3", "tokens_in": 5},
            {"tx": H, "round": 0, "mode": "validator", "vote": "agree", "label": "policy:prd-glm-5.3"}]
    assert all(D.is_seat_row(r) for r in rows)
    n = D.seat_rows_to_tx(H, rows)
    assert n["kind"] == "seat_rows" and n["rounds"][0]["seats"][0]["tokens_in"] == 5


def test_vote_and_model_normalisation():
    assert D.norm_vote("VoteType.AGREE") == "agree" and D.norm_vote(3) == "timeout" and D.norm_vote("2") == "disagree"
    assert D.short_model("policy:prd-gemma-4-31b-it") == "gemma-4-31b"
    assert D.maker_of("gpt-oss-120b") == "OpenAI" and D.maker_of("claude-sonnet-5.5") == "Anthropic"


def test_network_hint_and_candidates():
    assert D.network_hint({"network": "studionet (61999)"}) is True
    assert D.network_hint({"network": "bradbury 4221"}) is False
    assert not D.is_candidate("research/x/tests/fixtures/r.json")
    assert D.is_candidate("research/x/data/tx/0xab.json") and not D.is_candidate("docs/x.json")


def test_garbage_never_raises():
    for x in ({}, {"hash": "0x12"}, {"hash": H, "rounds": "nonsense"}, {"hash": H, "consensus_history": "{bad"}):
        n = D.normalize_tx(x)
        assert n["rounds"] == [] or isinstance(n["rounds"], list)
    assert list(D.objects_from_bytes("x.json.gz", b"not gzip")) == []
    assert list(D.objects_from_bytes("x.jsonl", b'{"a":1}\n{"b":2}\nnot json\n')) == [{"a": 1}, {"b": 2}]
