"""The observed sequences are built the way the README says."""
import json

from conftest import ROOT
import build_traces

CONF = ROOT / "data" / "conformance"


def studionet():
    return [json.loads(l) for l in (CONF / "studionet_transactions.jsonl").read_text().splitlines()]


def test_collapse_drops_only_consecutive_duplicates():
    assert build_traces.collapse(["PENDING", "PENDING", "PROPOSING", "PENDING"]) == \
        ["PENDING", "PROPOSING", "PENDING"]


def test_record_concatenates_rounds_then_current_status():
    rec = {"hash": "0x1", "status": "FINALIZED", "config_rotation_rounds": 3,
           "consensus_history": {
               "consensus_results": [
                   {"consensus_round": "Leader Rotation", "status_changes": ["PENDING", "PROPOSING", "COMMITTING", "REVEALING"]},
                   {"consensus_round": "Accepted", "status_changes": ["PROPOSING", "COMMITTING", "REVEALING", "ACCEPTED"]}],
               "current_status_changes": ["FINALIZED"]}}
    r = build_traces.studionet_record(rec)
    assert r["sequence"] == ["PENDING", "PROPOSING", "COMMITTING", "REVEALING", "PROPOSING",
                             "COMMITTING", "REVEALING", "ACCEPTED", "FINALIZED"]
    assert r["rotations"] == 3 and not r["duplicate_dropped"]


def test_every_studionet_sequence_starts_pending_and_is_collapsed():
    for t in studionet():
        s = t["sequence"]
        assert s[0] == "PENDING"
        assert all(a != b for a, b in zip(s, s[1:]))


def test_trace_counts_cover_every_finished_studionet_transaction():
    traces = json.loads((CONF / "traces.json").read_text())["traces"]
    done = [t for t in studionet() if t["status"] in ("FINALIZED", "CANCELED")]
    assert sum(t["count"] for t in traces if t["source"] == "studionet") == len(done)


def test_chain_classes_cite_their_evidence():
    for c in json.loads((CONF / "chain_classes.json").read_text())["classes"]:
        assert c["evidence"] and c["count"] > 0 and c["sequence"][0] == "PENDING"
        if c.get("timed"):
            assert c["window_ticks"] == 18
