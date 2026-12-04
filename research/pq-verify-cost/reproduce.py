#!/usr/bin/env python3
"""One command: regenerate every number in the README from the raw data, then check it.

    python3 reproduce.py              # offline: tests, analysis from data/raw/, manifest, verify.py
    python3 reproduce.py --wasm       # also re-time the verifiers inside GenVM's CPython WASM
                                      #   (needs the `wasmtime` package and genvm-lint's cached release)
    python3 reproduce.py --vectors    # also re-download the upstream vectors and run all 870 + 24 cases

Raw data (inputs to the analysis): data/raw/ (runs.jsonl = what was sent, transactions.jsonl.gz =
the finalized transactions as read from studionet, deployment.json, caps.json, run_log.txt),
data/payloads.json, data/wasm_bench.json, data/offline_cost.json, data/vectors/. SHA-256 of
every raw file: data/raw/SHA256SUMS; of every shipped file: MANIFEST.json.
Everything else in data/ (metrics.jsonl, summary.json, summary.md) is regenerated here.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def run(*cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def check_raw():
    p = os.path.join(ROOT, "data", "raw", "SHA256SUMS")
    bad = 0
    for line in open(p):
        sha, name = line.split()
        got = hashlib.sha256(open(os.path.join(ROOT, "data", "raw", name), "rb").read()).hexdigest()
        bad += got != sha
        print(("OK   " if got == sha else "FAIL ") + "data/raw/" + name)
    if bad:
        sys.exit("raw data does not match data/raw/SHA256SUMS")


def main():
    py = sys.executable
    check_raw()
    if "--vectors" in sys.argv:
        run(py, "scripts/vectors.py", "fetch")
        run(py, "scripts/vectors.py", "full")
    if "--wasm" in sys.argv:
        run(py, "scripts/wasm_bench.py")
    run(py, "scripts/metrics_from_raw.py")     # data/metrics.jsonl from data/raw (no network)
    run(py, "scripts/analyze.py")              # data/summary.json, data/summary.md
    run(py, "-m", "pytest")
    run(py, "scripts/manifest.py", "--check")
    run(py, "verify.py")


if __name__ == "__main__":
    main()
