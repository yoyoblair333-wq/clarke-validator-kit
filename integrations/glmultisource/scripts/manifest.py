"""SHA-256 of every file in this folder (except MANIFEST.json itself, caches and temp files) -> MANIFEST.json."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCER = {
    "data/sources.json": "gms/sources.py",
    "data/results.csv": "gms/analysis.py", "data/seats.csv": "gms/analysis.py",
    "data/summary.json": "gms/analysis.py", "data/claims.csv": "gms/analysis.py",
    "data/run_log.json": "gms/live.py (studionet)", "data/verify_report.json": "verify.py",
    "data/leak_scan.json": "scripts/leak_scan.py",
    "data/genvm_lint.txt": "genvm-lint check contracts/*.py",
    "contracts/multisource_resolver.py": "build.py", "contracts/source_probe.py": "build.py",
    "docs/LIVE_EVIDENCE.md": "scripts/live_evidence.py", "docs/results.png": "scripts/chart.py",
}


def main():
    files = {}
    for d, dirs, fs in os.walk(ROOT):
        dirs[:] = sorted(x for x in dirs if x not in ("__pycache__", "artifacts", ".pytest_cache"))
        for f in sorted(fs):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT)
            if rel == "MANIFEST.json" or rel.endswith((".pyc", ".tmp")) or rel == "data/run_console.log":
                continue
            e = {"sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "bytes": os.path.getsize(p)}
            if rel in PRODUCER:
                e["producer"] = PRODUCER[rel]
            elif rel.startswith("data/tx/") or rel.startswith("data/probe/probe"):
                e["producer"] = "gms/live.py (raw studionet record)"
            elif rel.startswith("evidence/sha256/"):
                e["producer"] = "gms/analysis.py (leader evidence from the transaction record)"
            elif rel.startswith("data/inputs/"):
                e["producer"] = "byte copy of research/prediction-market-resolution/data/" + rel.split("pmr_", 1)[-1]
            files[rel] = e
    json.dump({"integration": "glmultisource", "files": dict(sorted(files.items()))},
              open(os.path.join(ROOT, "MANIFEST.json"), "w"), indent=1)
    print(len(files), "files hashed")


if __name__ == "__main__":
    main()
