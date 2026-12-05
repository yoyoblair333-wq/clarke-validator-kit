"""SHA-256 of every file in the study folder (except MANIFEST.json and private/) -> MANIFEST.json, with producers."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCER = {
    "data/blindspot_v1.json": "scripts/freeze_blindspot.py (write-once shared asset)",
    "data/blindspot_v1.sha256": "scripts/freeze_blindspot.py",
    "data/prereg.json": "scripts/make_prereg.py (written before any studionet call)",
    "data/results.json": "bflip/analyze.py",
    "data/gate_plan.json": "bflip/analyze.py",
    "data/summary.json": "scripts/build_summary.py",
    "data/claims.csv": "scripts/build_summary.py",
    "data/live_run.json": "bflip/live.py submit + gate (studionet)",
    "data/verify_report.json": "verify.py",
    "data/leak_scan.json": "scripts/leak_scan.py",
    "data/genvm_lint.txt": "genvm-lint check contracts/burden_flip.py",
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
                files[rel]["producer"] = "scripts/snapshot.py (byte copy; origin in data/inputs/SOURCES.json)"
            elif rel.startswith("data/live/0x"):
                files[rel]["producer"] = "bflip/live.py (raw studionet receipt)"
    json.dump({"study": "burden-flip", "excluded": ["MANIFEST.json", "private/"],
               "files": dict(sorted(files.items()))}, open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    print(len(files), "files hashed")


if __name__ == "__main__":
    main()
