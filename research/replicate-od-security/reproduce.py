#!/usr/bin/env python3
"""One command that regenerates every number in README.md from the raw data in data/:

    python3 reproduce.py           # offline: build -> tests -> verify (cross-check) -> MANIFEST -> verify

Raw data (hash-listed in MANIFEST.json): data/inputs/ (jury-vs-single seat receipts),
data/live/runs.jsonl + data/live/tx/ (this study's studionet receipts), data/claims.json,
data/items_subset.jsonl. Add --live to re-run the studionet measurements first (spends
transactions; needs /tmp/glv/bin/python with genlayer-py 0.19.x)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def run(*cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


if __name__ == "__main__":
    py = sys.executable
    if "--live" in sys.argv:
        gl = os.environ.get("GLPY", "/tmp/glv/bin/python")
        run("genvm-lint", "check", "contracts/od_probe.py")
        run(gl, "-u", "scripts/run_live.py", "--max-tx", "95")
        run(gl, "-u", "scripts/collect.py")
    run(py, "scripts/build.py")
    run(py, "-m", "pytest", "-q")
    run(py, "verify.py")
    run(py, "scripts/manifest.py")
    run(py, "verify.py")
