"""Inputs, pre-registration and the published files hang together."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"
S = json.loads((D / "summary.json").read_text())


def test_inputs_match_their_sums():
    from pps.snapshot import check
    assert check() == []


def test_live_receipts_match_their_sums():
    for line in (D / "live" / "SHA256SUMS").read_text().splitlines():
        h, name = line.split()
        assert hashlib.sha256((D / "live" / name).read_bytes()).hexdigest() == h


def test_prereg_is_pinned_and_predates_the_live_run():
    pre = json.loads((D / "prereg.json").read_text())
    assert hashlib.sha256((D / "prereg.json").read_bytes()).hexdigest() == S["prereg_sha256"]
    live = json.loads((D / "live_run.json").read_text())
    assert pre["written_at_utc"] < min(s["sent_at"] for s in live["steps"])
    assert set(pre["claims"]) == {"C1", "C2", "C3", "null"}


def test_precheck_passed_the_stop_rule():
    pc = json.loads((D / "precheck.json").read_text())
    assert pc["proceed"] and pc["rounds_with_a_split_total"] >= 15
    assert pc["token_verification_benchmark"]["seats_with_an_address"] == 0


def test_matrix_hash_and_shape():
    m = (D / "matrix.csv").read_text()
    assert hashlib.sha256(m.encode()).hexdigest() == S["matrix_sha256"]
    lines = m.splitlines()
    assert lines[0] == "item,seat,report,kind" and len(lines) - 1 == S["matrix_rows"]
    assert len({tuple(l.split(",")[:2]) for l in lines[1:]}) == len(lines) - 1


def test_reports_are_votes_with_consistent_correctness():
    items = {r["item"]: r for r in csv.DictReader(open(D / "items.csv"))}
    for r in csv.DictReader(open(D / "reports.csv")):
        assert r["report"] in ("0", "1")
        assert int(r["vote_correct"]) == int(int(r["report"]) == int(items[r["item"]]["proposal_correct"]))


def test_abstain_proposals_are_never_correct():
    for r in csv.DictReader(open(D / "items.csv")):
        if r["abstain"] == "1":
            assert r["proposal_correct"] == "0"
