#!/usr/bin/env python3
"""One command for everything offline-reproducible. Fixed seeds (C1 20261204, C2 20261205, E1 20261206).

    python3 reproduce.py            check: regenerate the 100,000 C1 values from the seed and compare their
                                    SHA-256 with data/, then analyze -> verify.py -> pytest -> leak scan ->
                                    MANIFEST check (seconds; needs only python3)
    python3 reproduce.py --full     also: fetch pinned sources, clean venv + npm, build Rust adapter, rerun every
                                    implementation over C1/C2/controls/E1 (about 15 min) and the clean-install repros
                                    (network for git/pip/npm/crates only; no keys, no studionet)
The studionet part (C3) is separate and spends transactions: work/venv/bin/python -m cdfuzz.live run
"""
import gzip
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
PY = sys.executable


def step(*a):
    print("+", " ".join(a), flush=True)
    subprocess.run(list(a), cwd=ROOT, check=True)


def main(argv):
    if "--full" in argv:
        step(PY, "scripts/fetch_sources.py")
        step(PY, "-m", "cdfuzz.run", "all")
        step(PY, "scripts/repros.py")
    from cdfuzz import gen
    h = hashlib.sha256()
    for r in gen.generate(100_000, 20261204):
        h.update((json.dumps(r, sort_keys=True) + "\n").encode())
    h2 = hashlib.sha256()
    with gzip.open(os.path.join(ROOT, "data", "c1", "values.jsonl.gz"), "rb") as f:
        h2.update(f.read())
    print("C1 values regenerated from seed:", "MATCH" if h.hexdigest() == h2.hexdigest() else "MISMATCH")
    if h.hexdigest() != h2.hexdigest():
        sys.exit(1)
    step(PY, "-m", "cdfuzz.analyze")
    step(PY, "verify.py")
    step(PY, "-m", "pytest")
    step(PY, "scripts/leak_scan.py")
    if "--full" in argv:
        step(PY, "-m", "cdfuzz.manifest")
    step(PY, "-m", "pytest", "-q", "tests/test_manifest.py")
    print("reproduce: OK")


if __name__ == "__main__":
    main(sys.argv[1:])
