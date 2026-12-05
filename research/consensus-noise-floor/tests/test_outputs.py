"""summary.json is internally consistent, matches the pre-registered thresholds, and verify.py agrees."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(os.path.join(ROOT, "data", "summary.json"), encoding="utf-8"))
P = json.load(open(os.path.join(ROOT, "data", "prereg.json"), encoding="utf-8"))


def test_budget():
    assert S["transactions"]["sent_total"] <= 80


def test_every_claim_reported_with_verdict():
    for c in P["registration"]["claims"]:
        got = S["claims"][c["id"]]
        assert "observed" in got and got["verdict"] in ("supported", "not supported", "not testable")


def test_rates_are_matches_over_pairs():
    for kind in ("within_model", "between_model"):
        for cls, b in S[kind].items():
            for tag in ("exact", "normalized"):
                x = b[tag]
                if x["pairs"]:
                    assert abs(x["rate"] - x["matches"] / x["pairs"]) < 1e-6
                    assert x["ci95"][0] <= x["rate"] + 1e-9 and x["rate"] <= x["ci95"][1] + 1e-9


def test_normalized_never_below_exact():
    for kind in ("within_model", "between_model"):
        for cls, b in S[kind].items():
            if b["exact"]["pairs"] and b["normalized"]["pairs"] == b["exact"]["pairs"]:
                assert b["normalized"]["matches"] >= b["exact"]["matches"]


def test_chain_votes_agree_with_hash_comparison():
    for g in ("short", "long"):
        v = S["consensus_same_model_disagree"][g]["vote_consistent_with_hash"]
        assert v["consistent"] == v["n"]


def test_verify_passes():
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "verify.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:]
