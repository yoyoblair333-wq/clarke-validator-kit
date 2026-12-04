"""Evidence lineage: MANIFEST.json lists every data and output file with its SHA-256, the script
that produced it and the SHA-256 of that script's inputs at the time. tests/test_manifest.py
recomputes every hash.

    python -m cgb.manifest          write MANIFEST.json
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "MANIFEST.json")

# file -> (producer, [inputs])
LINEAGE = {
    "contracts/comparator_probe.py": ("build.py", ["src/comparator_probe.py", "cmpguard.py",
                                                   "../../integrations/glshield/glshield.py"]),
    "data/cases.json": ("cgb/cases.py", []),
    "data/offline.json": ("cgb/offline.py", ["data/cases.json", "contracts/comparator_probe.py"]),
    "live/run.json": ("cgb/live.py", ["data/cases.json", "data/offline.json", "contracts/comparator_probe.py"]),
    "live/transactions.jsonl.gz": ("cgb/live.py", ["data/cases.json", "contracts/comparator_probe.py"]),
    "data/results.json": ("cgb/analyze.py", ["live/run.json", "data/cases.json", "data/offline.json"]),
    "data/summary.json": ("cgb/analyze.py", ["live/run.json", "data/cases.json", "data/offline.json"]),
}


def sha(rel: str) -> str:
    h = hashlib.sha256()
    with open(os.path.normpath(os.path.join(ROOT, rel)), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build() -> dict:
    files = {}
    for rel, (producer, inputs) in sorted(LINEAGE.items()):
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        files[rel] = {"sha256": sha(rel), "producer": producer, "producer_sha256": sha(producer),
                      "inputs": {i: sha(i) for i in inputs}}
    return {"schema": "comparator-greyboxing.manifest.v1", "files": files}


def main():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(build(), f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote MANIFEST.json")


if __name__ == "__main__":
    main()
