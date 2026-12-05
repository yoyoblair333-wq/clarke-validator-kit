#!/usr/bin/env python3
"""One command: regenerate every number in README.md from the saved raw data. No transaction is sent.
Order: check the vendored copies, rebuild items and the offline benchmark, recompute the tables from the
raw receipts, verify independently, scan for leaks, rewrite the manifest, run every test, lint both
contracts. data/prereg.json is never rewritten.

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
    sh(PY, "-m", "sfx.items")
    sh(PY, "-m", "sfx.offline")
    sh(PY, "-m", "sfx.analyze")
    sh(PY, "verify.py")
    sh(PY, "-m", "sfx.leakscan")
    sh(PY, "-m", "sfx.manifest")
    sh(PY, "-m", "pytest")
    for c in ("contracts/schema_probe.py", "contracts/control_probe.py"):
        sh("genvm-lint", "check", c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
