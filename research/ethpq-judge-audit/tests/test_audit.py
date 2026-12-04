import base64
import csv
import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest

from audit import calldata, materialize, stats

HERE = Path(__file__).resolve().parent.parent
D = HERE / "data"


def enc_str(s):
    b = s.encode()
    return bytes([(len(b) << 3) | 4]) + b


# ---------------------------------------------------------------- calldata
def test_decode_map_with_bool_int_str_list():
    body = bytes([(4 << 3) | 6])
    body += bytes([6]) + b"accept" + bytes([(2 << 3) | 0])
    body += bytes([7]) + b"novelty" + bytes([(2 << 3) | 1])
    body += bytes([5]) + b"award" + enc_str("600")
    body += bytes([4]) + b"refs" + bytes([(1 << 3) | 5]) + enc_str("pr-1")
    v = calldata.decode_result(base64.b64encode(b"\x00" + body).decode())
    assert v == {"accept": True, "novelty": 2, "award": "600", "refs": ["pr-1"]}


def test_decode_error_result_is_none():
    assert calldata.decode_result(base64.b64encode(b"\x01malformed adjudication").decode()) is None
    assert calldata.decode_result("") is None


def test_decode_negative_and_null():
    assert calldata.decode_result(base64.b64encode(b"\x00" + bytes([(4 << 3) | 2])).decode()) == -5
    assert calldata.decode_result(base64.b64encode(b"\x00\x00").decode()) is None


def test_uleb_multibyte_length():
    s = "x" * 200
    raw = s.encode()
    h = (len(raw) << 3) | 4
    hdr = bytes([(h & 0x7F) | 0x80, h >> 7])
    assert calldata.decode_result(base64.b64encode(b"\x00" + hdr + raw).decode()) == s


# ---------------------------------------------------------------- stats
def test_wilson_known_values():
    assert stats.wilson(0, 0) == [None, None]
    lo, hi = stats.wilson(80, 90)
    assert 0.80 < lo < 0.81 and 0.93 < hi < 0.94


def test_fisher_symmetric_and_bounds():
    p = stats.fisher_two_sided(9, 49, 4, 28)
    assert 0 < p <= 1
    assert abs(p - stats.fisher_two_sided(4, 28, 9, 49)) < 1e-12
    assert stats.fisher_two_sided(5, 0, 0, 5) < 0.01


def test_gini_extremes():
    assert stats.gini([1, 1, 1, 1]) == 0
    assert stats.gini([0, 0, 0, 10]) == pytest.approx(0.75)


def test_permutation_p_null():
    p = stats.permutation_p([1, 2, 3], [1, 2, 3], lambda x: sum(x) / len(x), n=500)
    assert p > 0.3


# ---------------------------------------------------------------- trimming
def test_trim_keeps_verdict_and_votes_drops_bulk():
    rep = {"id": "x", "record": {"verdict": {"accept": True}}, "evidenceJSON": "big", "attestation": {"a": 1},
           "transactions": {"adjudicate-r0": {"hash": "0x1", "intent": {"method": "adjudicate"},
                                              "receipt": {"result_name": "MAJORITY_AGREE", "data": {"calldata": {"raw": [1] * 1000}},
                                                          "consensus_data": {"big": 1},
                                                          "consensus_history": {"consensus_results": [
                                                              {"consensus_round": "Accepted", "monitoring": {"PENDING": 1},
                                                               "leader_result": [{"mode": "leader", "result": "AA==", "eq_outputs": "x"}],
                                                               "validator_results": [{"mode": "validator", "vote": "agree", "genvm_result": {}}]}]}}}}}
    t = materialize.trim_report(rep)
    assert "evidenceJSON" not in t and "attestation" not in t
    rc = t["transactions"]["adjudicate-r0"]["receipt"]
    assert "data" not in rc and "consensus_data" not in rc
    cr = rc["consensus_history"]["consensus_results"][0]
    assert cr["validator_results"] == [{"mode": "validator", "vote": "agree"}]
    assert cr["leader_result"][0]["result"] == "AA=="
    assert t["record"] == rep["record"]


# ---------------------------------------------------------------- shipped data invariants
S = json.loads((D / "summary.json").read_text())
SUBS = json.loads((D / "submissions.json").read_text())


def test_policy_caps_hold_on_every_verdict():
    for s in SUBS:
        if s.get("accept") is None:
            continue
        bands = [s["novelty"], s["significance"], s["reusability"]]
        assert all(0 <= b <= 3 for b in bands)
        if not s["accept"]:
            assert s["award"] == 0
        elif s["evidence_kind"] == "research-note":
            assert s["award"] == 300 and min(bands) >= 1
        else:
            assert s["award"] == 100 * sum(bands) and min(bands) >= 1


def test_funnel_adds_up():
    f = S["funnel"]["all"]
    assert f["verifier_invalid"] + f["registration_failed"] + f["expired_unregistered"] + f["judged"] == f["index_entries"]
    assert f["judge_accepted"] + f["judge_rejected"] == f["judged"]
    assert sum(S["funnel"][t]["points"] for t in S["funnel"] if t != "all") == f["points"]


def test_controls_show_no_effect():
    c = S["controls"]
    assert c["deterministic_tx_rotation_rounds"] == 0
    assert c["deterministic_tx_final_disagree_seats"] == 0
    assert c["deterministic_tx_leader_errors"] == 0
    assert all(v["with_rotation"] == 0 for v in c["register_rotation_by_comparator"].values())


def test_live_read_agrees_with_evidence_branch():
    x = S["cross_check_live_vs_evidence"]
    assert x["mismatches"] == [] and x["judged_compared"] == S["funnel"]["all"]["judged"]


def test_citation_split_conserves_reserve():
    c = S["citation_split"]
    assert c["paid_upstream_total"] + c["returned_to_author_total"] == c["reserve_budget_total"]


def test_rounds_csv_consistent_with_summary():
    rows = list(csv.DictReader(open(D / "rounds.csv")))
    adj = {(r["track"], r["id"], r["tx"]) for r in rows if r["kind"] == "adjudicate"}
    assert len(adj) == S["consensus"]["adjudicate"]["transactions"]


def test_pseudonyms_only_in_derived_tables():
    for s in SUBS:
        assert s["author"] is None or (s["author"].startswith("A") and len(s["author"]) == 3)
        assert s["wallet"] is None or (s["wallet"].startswith("W") and len(s["wallet"]) == 3)


def test_deployed_code_matches_pinned_source():
    assert all(v["code_matches_pinned_source"] for v in S["deployments"].values())


def test_verify_py_passes():
    r = subprocess.run([sys.executable, str(HERE / "verify.py")], capture_output=True, text=True, cwd=HERE)
    assert r.returncode == 0, r.stdout[-2000:]


def test_leak_scan_clean():
    r = subprocess.run([sys.executable, "-m", "audit.leakscan"], capture_output=True, text=True, cwd=HERE)
    assert r.returncode == 0, r.stdout
