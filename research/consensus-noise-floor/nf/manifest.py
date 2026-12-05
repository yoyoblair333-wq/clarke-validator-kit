"""Evidence lineage: MANIFEST.json lists every data file with its SHA-256, the script that produced it,
that script's SHA-256 and the SHA-256 of its inputs at the time. tests/test_manifest.py recomputes them.

    python -m nf.manifest
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "MANIFEST.json")
LIVE_IN = ["contracts/noise_floor_v1.py", "contracts/noise_floor.py", "nf/live.py", "nf/prompts.py", "data/prereg.json"]
RAW = ["data/live/transactions.jsonl.gz", "data/live/run.json"]
AN_IN = RAW + ["data/prereg.json", "data/precheck.json", "nf/seats.py", "nf/stats.py", "nf/prompts.py"]

LINEAGE = {
    "data/prereg.json": ("nf/prereg.py", ["contracts/noise_floor_v1.py"]),
    "data/deviations.json": ("written by hand before the main run (see README, Deviations)",
                             ["contracts/noise_floor_v1.py", "contracts/noise_floor.py"]),
    "data/live/run.json": ("nf/live.py", LIVE_IN),
    "data/live/transactions.jsonl.gz": ("nf/live.py", LIVE_IN),
    "data/live/SHA256SUMS": ("sha256sum (after the live run)", RAW),
    "data/precheck.json": ("nf/precheck.py", RAW + ["nf/seats.py", "data/prereg.json"]),
    "data/seats.csv": ("nf/analyze.py", AN_IN),
    "data/per_model.csv": ("nf/analyze.py", AN_IN),
    "data/atlas_same_model.csv": ("nf/analyze.py", ["../receipts-atlas/data/atlas_seats.csv.gz"]),
    "data/atlas_same_model.csv.source.json": ("nf/analyze.py", ["../receipts-atlas/data/atlas_seats.csv.gz"]),
    "data/summary.json": ("nf/analyze.py", AN_IN + ["data/atlas_same_model.csv"]),
    "data/crosscheck.json": ("verify.py", RAW + ["data/summary.json", "data/prereg.json", "data/atlas_same_model.csv"]),
    "data/genvm_lint.txt": ("genvm-lint check contracts/*.py", ["contracts/noise_floor_v1.py", "contracts/noise_floor.py"]),
    "data/leak_scan.json": ("nf/leakscan.py", []),
}


def sha(rel):
    p = os.path.normpath(os.path.join(ROOT, rel))
    if not os.path.exists(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build():
    files = {}
    for rel, (producer, inputs) in sorted(LINEAGE.items()):
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        files[rel] = {"sha256": sha(rel), "producer": producer,
                      "producer_sha256": sha(producer) if os.path.exists(os.path.join(ROOT, producer)) else None,
                      "inputs": {i: sha(i) for i in inputs}}
    return {"schema": "consensus-noise-floor.manifest.v1", "files": files}


def main():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(build(), f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote MANIFEST.json")


if __name__ == "__main__":
    main()
