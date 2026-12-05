"""SHA-256 of every file in the study folder (except MANIFEST.json and private/) -> MANIFEST.json, with producers."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCER = {
    "data/items.json": "srs/data.py build (from data/inputs/)",
    "data/prereg.json": "srs/prereg.py (written before the first transaction)",
    "data/live/run.json": "srs/live.py (studionet)",
    "data/live/transactions.jsonl.gz": "srs/live.py (raw studionet records, eth_getTransactionByHash)",
    "data/items_results.csv": "srs/analyze.py",
    "data/seats.csv": "srs/analyze.py",
    "data/score_input.txt": "srs/analyze.py",
    "data/results.json": "srs/analyze.py",
    "data/live_compare.json": "srs/compare.py",
    "data/summary.json": "scripts/build_summary.py",
    "data/claims.csv": "scripts/build_summary.py",
    "data/verify_report.json": "verify.py",
    "data/leak_scan.json": "scripts/leak_scan.py",
    "data/genvm_lint.txt": "genvm-lint check contracts/self_report.py",
}


def main():
    files = {}
    for d, dirs, fs in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in ("private", "__pycache__", "artifacts")]
        for f in sorted(fs):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT)
            if rel == "MANIFEST.json" or rel.endswith((".pyc", ".tmp")):
                continue
            files[rel] = {"sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "bytes": os.path.getsize(p)}
            if rel in PRODUCER:
                files[rel]["producer"] = PRODUCER[rel]
            elif rel.startswith("data/inputs/"):
                files[rel]["producer"] = "srs/data.py snapshot (byte copy; origin in data/inputs/SOURCES.json)"
    json.dump({"study": "self-report-signals", "excluded": ["MANIFEST.json", "private/"],
               "files": dict(sorted(files.items()))}, open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    print(len(files), "files hashed")


if __name__ == "__main__":
    main()
