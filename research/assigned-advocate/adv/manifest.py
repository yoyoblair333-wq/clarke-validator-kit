"""Evidence lineage: MANIFEST.json lists every file of this folder with its SHA-256, and for each derived
data file the script that produced it and the SHA-256 of that script and its inputs.
tests/test_integrity.py recomputes them.

    python -m adv.manifest
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "MANIFEST.json")
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP = {"MANIFEST.json"}
RAW = ["data/live/transactions.jsonl.gz", "data/live/run.json"]
INP = ["data/inputs/blindspot_v1.json", "data/inputs/jvs_items.jsonl", "data/inputs/SOURCES.json"]
LIVE_IN = ["contracts/assigned_advocate.py", "adv/live.py", "adv/data.py", "data/prereg.json"] + INP
AN_IN = RAW + INP + ["data/prereg.json", "adv/receipts.py", "adv/data.py"]
LINEAGE = {
    "data/inputs/SOURCES.json": ("scripts/snapshot.py", ["../burden-flip/data/blindspot_v1.json",
                                                          "../burden-flip/data/blindspot_v1.sha256",
                                                          "../jury-vs-single/data/items.jsonl"]),
    "data/prereg.json": ("adv/prereg.py", ["contracts/assigned_advocate.py", "adv/data.py"] + INP),
    "data/live/run.json": ("adv/live.py", LIVE_IN),
    "data/live/transactions.jsonl.gz": ("adv/live.py", LIVE_IN),
    "data/live/SHA256SUMS": ("sha256sum (after the live run)", RAW),
    "data/summary.json": ("adv/analyze.py", AN_IN),
    "data/items_scored.csv": ("adv/analyze.py", AN_IN),
    "data/seats.csv": ("adv/analyze.py", AN_IN),
    "data/claims.csv": ("adv/analyze.py", AN_IN),
    "data/verify_report.json": ("verify.py", RAW + INP + ["data/summary.json", "data/prereg.json"]),
    "data/genvm_lint.txt": ("genvm-lint check contracts/assigned_advocate.py", ["contracts/assigned_advocate.py"]),
    "data/leak_scan.json": ("adv/leakscan.py", []),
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


def all_files():
    out = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(d, f), ROOT)
            if rel not in SKIP:
                out.append(rel)
    return sorted(out)


def build():
    lineage = {}
    for rel, (producer, inputs) in sorted(LINEAGE.items()):
        if os.path.exists(os.path.join(ROOT, rel)):
            lineage[rel] = {"producer": producer, "producer_sha256": sha(producer),
                            "inputs": {i: sha(i) for i in inputs}}
    return {"schema": "assigned-advocate.manifest.v1", "files": {r: sha(r) for r in all_files()},
            "lineage": lineage}


def main():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(build(), f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote MANIFEST.json")


if __name__ == "__main__":
    main()
