#!/usr/bin/env python3
"""One command that regenerates every number in README.md from raw data, offline:

    python3 reproduce.py

Raw data: the kit corpus files listed in data/corpus_inputs.json (read-only, other kit folders)
and this folder's data/tx/ + data/live_run.json (the live run). Every raw and derived file is
hashed (SHA-256) in MANIFEST.json; the last steps check those hashes and scan for leaked keys.
Exit status is non-zero if any step fails. The live studionet run is not repeated (see README)."""
import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
STEPS = [
    [PY, "build.py", "--check"],
    ["genvm-lint", "contracts/verdict_bond.py"],
    [PY, "calibrate.py"],
    [PY, "-m", "pytest", "-q"],
    [PY, "evaluate.py"],
    [PY, "verify.py"],
    [PY, "vbtools/evidence.py"],
    [PY, "vbtools/lineage.py", "manifest"],
    [PY, "vbtools/lineage.py", "check"],
    [PY, "vbtools/lineage.py", "leaks"],
]


def main():
    for cmd in STEPS:
        print("==>", " ".join(cmd[1:] if cmd[0] == PY else cmd), flush=True)
        r = subprocess.run(cmd, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        tail = r.stdout.strip().splitlines()[-3:]
        print("   " + "\n   ".join(tail), flush=True)
        if r.returncode != 0:
            print("FAILED:", " ".join(cmd), flush=True)
            sys.exit(r.returncode)
    print("reproduce: all steps passed")


if __name__ == "__main__":
    main()
