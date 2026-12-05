#!/usr/bin/env python3
"""One command: regenerate every number in README.md from the saved raw data. No transaction is sent.
Order: verify the frozen item set and the vendored copy, re-check the checklist commit, recompute the tables
from the raw receipts, verify independently, scan for leaks, rewrite the manifest, run every test, lint the
contract. data/prereg.json and data/checklists.json are never rewritten.

    python3 reproduce.py
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def sh(*args):
    print("+", " ".join(args), flush=True)
    subprocess.run(list(args), cwd=ROOT, check=True)


def main():
    sh(PY, "build.py", "--check")
    sh(PY, "-m", "gg.items")
    sh(PY, "-m", "gg.checklists", "check")
    sh(PY, "-m", "gg.analyze")
    sh(PY, "verify.py")
    sh(PY, "-m", "gg.leakscan")
    sh(PY, "-m", "gg.manifest")
    sh(PY, "-m", "pytest")
    sh("genvm-lint", "check", "contracts/ground_probe.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
