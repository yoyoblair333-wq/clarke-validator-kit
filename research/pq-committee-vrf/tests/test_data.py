"""Saved data: pre-registration precedes every transaction; summary agrees with its sources; manifest is current."""
import hashlib
import json
import os

import pytest

from conftest import ROOT

D = os.path.join(ROOT, "data")


def load(*p):
    return json.load(open(os.path.join(D, *p)))


def test_prereg_before_first_transaction():
    pre = load("prereg.json")
    log = os.path.join(D, "live", "tx_log.jsonl")
    if not os.path.exists(log):
        pytest.skip("no live run yet")
    sent = [json.loads(line)["sent_at"] for line in open(log) if '"sent_at"' in line]
    assert pre["created_utc"] < min(sent)


def test_prereg_design_hash_matches_core():
    pre = load("prereg.json")
    now = hashlib.sha256(open(os.path.join(ROOT, "pqvrf", "core.py"), "rb").read()).hexdigest()
    assert pre["design_file_sha256"]["pqvrf/core.py"] == now


def test_stake_snapshot():
    s = load("sources", "bradbury_stake_epoch9.json")
    assert len(s["validators"]) == 48 and min(v["self_stake_gen"] for v in s["validators"]) >= 42000


def test_summary_consistent():
    if not os.path.exists(os.path.join(D, "summary.json")):
        pytest.skip("run scripts/analyze.py first")
    s = load("summary.json")
    assert s["transactions_sent"] <= s["transaction_budget"] == 40
    assert s["c3_proof_bytes_depth16"] == s["c3_proof_bytes_measured_in_blob"] == 548
    assert s["js_offline_proofs_verified"] == s["c2_offline_proofs_verified_python"] == 480000
    assert abs(s["js_primary_chi2"] - s["c2_primary_first_seat_chi2"]) < 1e-3


def test_manifest_current():
    p = os.path.join(ROOT, "MANIFEST.json")
    if not os.path.exists(p):
        pytest.skip("no manifest yet")
    m = load("..", "MANIFEST.json")["files"]
    for rel, h in m.items():
        if rel.startswith(("data/", "contracts/", "pqvrf/", "js/verify.mjs")):
            assert hashlib.sha256(open(os.path.join(ROOT, rel), "rb").read()).hexdigest() == h, rel
