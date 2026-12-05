"""SHA-256 of every file in this folder (except MANIFEST.json) -> MANIFEST.json, with the producer of each."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCER = {
    "data/modes.csv.gz": "anchor/modes.py (hashed into data/prereg.json)",
    "data/mode_inventory.json": "anchor/modes.py",
    "data/power.json": "anchor/power.py (hashed into data/prereg.json)",
    "data/prereg.json": "written by hand before analysis; never regenerated",
    "data/results.json": "anchor/analyze.py",
    "data/affinity_by_mode.csv": "anchor/analyze.py",
    "data/summary.json": "scripts/build_summary.py",
    "data/claims.csv": "scripts/build_summary.py",
    "data/verify_report.json": "verify.py",
    "data/leak_scan.json": "scripts/leak_scan.py",
    "data/prior_art.md": "written by hand",
}


def main():
    files = {}
    for d, _, fs in os.walk(ROOT):
        if "__pycache__" in d or ".pytest_cache" in d:
            continue
        for f in sorted(fs):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT)
            if rel == "MANIFEST.json" or rel.endswith(".pyc"):
                continue
            e = {"sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "bytes": os.path.getsize(p)}
            if rel in PRODUCER:
                e["producer"] = PRODUCER[rel]
            elif rel.startswith("data/inputs/"):
                e["producer"] = "scripts/snapshot.py (byte copy of a git object; source path and hash in data/inputs/SOURCES.json)"
            files[rel] = e
    json.dump({"study": "anchoring-or-agreement", "files": dict(sorted(files.items()))},
              open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    print(len(files), "files hashed")


if __name__ == "__main__":
    main()
