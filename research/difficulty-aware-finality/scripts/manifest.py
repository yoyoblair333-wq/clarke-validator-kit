"""SHA-256 of every file in the study folder (except MANIFEST.json and private/) -> MANIFEST.json, with producers."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCER = {
    "data/rounds.csv": "dfin/data.py (from data/inputs/)",
    "data/results.json": "dfin/evaluate.py",
    "data/summary.json": "scripts/build_summary.py",
    "data/claims.csv": "scripts/build_summary.py",
    "data/live/plan.json": "dfin/live.py plan",
    "data/live_run.json": "dfin/live.py submit (studionet)",
    "data/live_compare.json": "dfin/live.py compare",
    "data/verify_report.json": "verify.py",
    "data/leak_scan.json": "scripts/leak_scan.py",
    "data/genvm_lint.txt": "genvm-lint check contracts/difficulty_finality.py",
    "contracts/difficulty_finality.py": "scripts/make_contract.py (embeds dfin/core.py)",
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
                files[rel]["producer"] = "dfin/live.py submit (raw studionet receipt)"
    json.dump({"study": "difficulty-aware-finality", "excluded": ["MANIFEST.json", "private/"],
               "files": dict(sorted(files.items()))}, open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    print(len(files), "files hashed")


if __name__ == "__main__":
    main()
