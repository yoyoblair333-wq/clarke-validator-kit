#!/usr/bin/env python3
"""Freeze the published snapshot: sha256 of every raw studionet record, plus the expected
simulator verdict for any transaction that does not match (none at publication).

    SIM=<simulator> python scripts/manifest.py
"""
import glob
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import compare  # noqa: E402

raw = sorted(glob.glob(os.path.join(ROOT, "data", "raw", "*.json")))
expected = {}
convention = 0
for p in raw:
    tx = json.load(open(p))
    if tx.get("status") == "FINALIZED" and tx["data"]["fee_accounting"].get("settlement_rounds"):
        name = os.path.basename(p)[:-5]
        r = compare.compare(name, tx, {})
        if not r["sim_own"]["match"]:
            expected[name] = False
        convention += not r["sim_agree"]["match"]
m = {
    "simulator_commit": os.environ.get("SIM_COMMIT", "101c31e"),
    "raw_sha256": {os.path.basename(p): hashlib.sha256(open(p, "rb").read()).hexdigest() for p in raw},
    "expected_match": expected,
    "leader_convention_changes": convention,
}
json.dump(m, open(os.path.join(ROOT, "data", "manifest.json"), "w"), indent=1)
print(f"{len(raw)} raw files, {len(expected)} expected mismatches")
