"""SHA-256 of every file in the study folder (except MANIFEST.json itself) -> MANIFEST.json, with producers."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCER = {
    "data/seats_gold.csv": "decor/data.py (from data/inputs/)",
    "data/results.json": "decor/evaluate.py",
    "data/summary.json": "scripts/build_summary.py",
    "data/claims.csv": "scripts/build_summary.py",
    "data/live/plan.json": "decor/live.py plan",
    "data/live/ledger.txt": "decor/live.py plan",
    "data/live_run.json": "decor/live.py submit (studionet)",
    "data/live_compare.json": "decor/live.py compare",
    "data/verify_report.json": "verify.py",
    "data/leak_scan.json": "scripts/leak_scan.py",
    "data/genvm_lint.txt": "genvm-lint check contracts/decorr_consensus.py",
    "contracts/decorr_consensus.py": "scripts/make_contract.py (embeds decor/core.py)",
}


def main():
    files = {}
    for d, _, fs in os.walk(ROOT):
        if "__pycache__" in d or "/private" in d or d.endswith("private"):
            continue
        for f in sorted(fs):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT)
            if rel == "MANIFEST.json" or rel.endswith(".pyc") or rel.endswith(".tmp"):
                continue
            files[rel] = {"sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "bytes": os.path.getsize(p)}
            if rel in PRODUCER:
                files[rel]["producer"] = PRODUCER[rel]
            elif rel.startswith("data/inputs/"):
                files[rel]["producer"] = "scripts/snapshot.py (byte copy; source in data/inputs/SOURCES.json)"
            elif rel.startswith("data/live/0x"):
                files[rel]["producer"] = "decor/live.py submit (raw studionet receipt)"
    json.dump({"study": "decorrelated-consensus", "files": dict(sorted(files.items()))},
              open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    print(len(files), "files hashed")


if __name__ == "__main__":
    main()
