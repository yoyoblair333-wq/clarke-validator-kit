#!/usr/bin/env python3
"""MANIFEST.json: SHA-256 of every file in data/outputs, with the program that produced it and its
inputs. tests/test_manifest.py recomputes every hash.   python tools/manifest.py [--check]"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULES = [  # (path prefix, producer, inputs)
    ("data/outputs/x402/", "scripts/live_run.py (app/buyer.py, app/seller.py; x402 2.30.0)",
     ["data/fixtures/scenarios.json", "data/fixtures/summarize.spec.v1.json"]),
    ("data/outputs/spec.served.json", "scripts/live_run.py", ["data/fixtures/summarize.spec.v1.json"]),
    ("data/outputs/genlayer/", "scripts/glside.py (studionet eth_getTransactionByHash, raw)", ["contracts/refund_court.py", "docs/live/gl_ledger.json"]),
    ("data/outputs/evm/", "scripts/live_run.py (anvil receipts with logs)", ["evm/src/X402RefundEscrow.sol", "evm/src/VerdictInbox.sol", "evm/src/MockStable3009.sol"]),
    ("data/outputs/relay/", "../verdict-relay/relayer/src/cli.ts sign (unchanged), run by scripts/live_run.py", ["data/outputs/genlayer/"]),
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build():
    files = {}
    for p in sorted((ROOT / "data" / "outputs").rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(ROOT))
        prod, inp = next(((a, b) for pre, a, b in RULES if rel.startswith(pre)), ("unknown", []))
        files[rel] = {"sha256": sha(p), "bytes": p.stat().st_size, "producer": prod, "inputs": inp}
    inputs = sorted({i for f in files.values() for i in f["inputs"] if (ROOT / i).is_file()})
    return {"schema": "x402court-manifest/v1", "files": files, "input_sha256": {i: sha(ROOT / i) for i in inputs}}


if __name__ == "__main__":
    m = build()
    path = ROOT / "MANIFEST.json"
    if "--check" in sys.argv:
        sys.exit(0 if json.loads(path.read_text()) == m else 1)
    path.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    print(f"MANIFEST.json: {len(m['files'])} output files, {len(m['input_sha256'])} inputs")
