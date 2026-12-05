#!/usr/bin/env python3
"""One command: regenerate every number in README.md from the raw data (no network).

    python3 reproduce.py

Steps: build check -> scenario check -> ERC-8004 adapter -> offline replay (cross-check B) ->
evaluate (summary.json) -> independent verify.py -> pytest -> leak scan -> manifest check of the
raw files (data/live, data/outputs) against MANIFEST.json."""
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
PY = sys.executable


def run(*args):
    print("$", " ".join(args), flush=True)
    r = subprocess.run([PY, *args], cwd=ROOT)
    if r.returncode:
        sys.exit("FAILED: " + " ".join(args))


def raw_hashes_ok():
    man = json.loads((ROOT / "MANIFEST.json").read_text())["files_sha256"]
    raw = [k for k in man if k.startswith(("data/live/", "data/outputs/"))]
    bad = [k for k in raw if hashlib.sha256((ROOT / k).read_bytes()).hexdigest() != man[k]]
    print("raw data files: %d, hash mismatches: %d" % (len(raw), len(bad)))
    return not bad


if __name__ == "__main__":
    if not raw_hashes_ok():
        sys.exit("raw data differs from MANIFEST.json")
    run("build.py", "--check")
    run("scripts/make_scenario.py", "--check")
    run("adapter/erc8004_adapter.py")
    run("scripts/replay_offline.py")
    run("scripts/evaluate.py")
    run("verify.py")
    run("-m", "pytest", "-q")
    run("tools/leak_scan.py")
    run("tools/manifest.py", "--check")
    print("reproduce: OK")
