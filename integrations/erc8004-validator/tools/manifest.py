#!/usr/bin/env python3
"""MANIFEST.json: SHA-256 and size of every produced file, the program that produced it and the
SHA-256 of its inputs. tests/test_lineage.py recomputes every hash.

    python tools/manifest.py           write MANIFEST.json
    python tools/manifest.py --check   exit 1 if MANIFEST.json is stale
"""
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
KIT = ROOT.parents[1]
RULES = [  # (path prefix, producer, inputs)
    ("contracts/", "python build.py", ["src/erc8004_validator.py", "src/ercval.py", "../glshield/glshield.py",
                                         "../../research/comparator-greyboxing/cmpguard.py"]),
    ("data/cases.json", "python scripts/make_cases.py", ["scripts/make_cases.py"]),
    ("data/requests/", "python scripts/make_cases.py", ["scripts/make_cases.py"]),
    ("data/sources/", "tools/fetch_sources.py (pinned copies)", []),
    ("docs/live/ledger.json", "scripts/live_run.py (studionet)", ["contracts/erc8004_validator.py", "data/cases.json"]),
    ("data/outputs/genlayer/", "scripts/live_run.py (studionet eth_getTransactionByHash, raw; views)", ["docs/live/ledger.json"]),
    ("data/outputs/relay/", "python scripts/relay_all.py (relayer/relay.py, relayer/abienc.py)", ["relayer/relay.py", "relayer/abienc.py"]),
    ("data/outputs/evm/", "python scripts/relay_all.py (relayer/evm_sim.py on anvil 31337)",
     ["relayer/evm_sim.py", "evm/src/ValidationRegistry.sol", "evm/src/MockIdentityRegistry.sol"]),
    ("data/summary.json", "python scripts/evaluate.py", ["scripts/evaluate.py"]),
    ("data/verify_report.json", "python verify.py", ["verify.py"]),
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def produced():
    paths = []
    for d in ("contracts", "data", "docs/live"):
        for p in sorted((ROOT / d).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                paths.append(p)
    return paths


def kit_commit():
    try:
        return subprocess.run(["git", "-C", str(KIT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def build():
    files = []
    for p in produced():
        rel = str(p.relative_to(ROOT))
        prod, inp = next(((a, b) for pre, a, b in RULES if rel.startswith(pre)), ("unknown", []))
        files.append({"path": rel, "sha256": sha(p), "size": p.stat().st_size, "produced_by": prod,
                      "inputs": [{"path": i, "sha256": sha((ROOT / i).resolve())} for i in inp if (ROOT / i).resolve().is_file()]})
    return {"schema": "erc8004-validator-manifest/1", "kit_commit_before_this_folder": kit_commit(), "files": files}


if __name__ == "__main__":
    m = build()
    path = ROOT / "MANIFEST.json"
    if "--check" in sys.argv:
        old = json.loads(path.read_text()) if path.exists() else {}
        old.pop("kit_commit_before_this_folder", None)
        m.pop("kit_commit_before_this_folder", None)
        sys.exit(0 if old == m else 1)
    path.write_text(json.dumps(m, indent=1) + "\n")
    print("MANIFEST.json: %d files" % len(m["files"]))
