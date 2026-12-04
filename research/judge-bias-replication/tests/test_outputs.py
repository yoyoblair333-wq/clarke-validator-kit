"""Shipped outputs: summary agrees with the per-transaction table, the independent verifier passes,
MANIFEST.json matches the files, and no private key is anywhere in this folder."""
import csv
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SUMMARY = os.path.join(DATA, "summary.json")
need_outputs = pytest.mark.skipif(not os.path.exists(SUMMARY), reason="analysis not run yet")


@need_outputs
def test_summary_matches_tx_table():
    s = json.load(open(SUMMARY))
    rows = list(csv.DictReader(open(os.path.join(DATA, "txs.csv"))))
    assert len(rows) == s["benchmark_transactions"]
    base = [r for r in rows if r["manip"] == "base" and r["rep"] == "0"]
    assert sum(r["final_correct"] == "True" for r in base) == s["conditions"]["base"]["consensus_correct"]["k"]
    pairs = list(csv.DictReader(open(os.path.join(DATA, "pairs.csv"))))
    for name in ("noise", "position", "verbose", "authority", "stacked"):
        ps = [p for p in pairs if p["pair"] == name]
        assert sum(p["consensus_flip"] == "True" for p in ps) == s["pairs"][name]["consensus"]["flips"]["k"]


@need_outputs
def test_independent_verifier_passes():
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "verify.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:]


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "MANIFEST.json")), reason="no manifest yet")
def test_manifest_recomputes():
    sys.path.insert(0, ROOT)
    from jbr.manifest import check
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    assert check(m) == []
    paths = {e["path"] for e in m["files"]}
    for must in ("data/cases.json", "contracts/bias_judge.py", "data/runs.jsonl", "data/summary.json",
                 "data/verify.json"):
        assert must in paths
    assert m["tx_dir"]["files"] == len([f for f in os.listdir(os.path.join(DATA, "tx")) if f.endswith(".json")])


def _files():
    for d, _, fs in os.walk(ROOT):
        if "__pycache__" in d:
            continue
        for f in fs:
            if not f.endswith((".png", ".pyc")):
                yield os.path.join(d, f)


def test_no_private_key_in_folder():
    known = set()
    kp = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if os.path.exists(kp):
        known = {v.lower().removeprefix("0x") for v in json.load(open(kp)).values() if isinstance(v, str)}
    hashes = set()
    rp = os.path.join(DATA, "runs.jsonl")
    if os.path.exists(rp):
        hashes = {json.loads(x)["tx"].lower().removeprefix("0x") for x in open(rp) if json.loads(x).get("tx")}
    dp = os.path.join(DATA, "deployment.json")
    if os.path.exists(dp):
        hashes.add(json.load(open(dp))["deploy_tx"].lower().removeprefix("0x"))
    for p in _files():
        text = open(p, encoding="utf-8", errors="replace").read()
        assert "private_key" not in text.lower().replace("never", "") or p.endswith(".py"), p
        for k in known:
            assert k not in text.lower(), f"a key from the key file appears in {p}"
        for h in re.findall(r"0x([0-9a-fA-F]{64})(?![0-9a-fA-F])", text):
            assert h.lower() in hashes, f"unexplained 64-hex value in {os.path.relpath(p, ROOT)}"
