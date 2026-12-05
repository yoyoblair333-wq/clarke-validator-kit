"""Evidence lineage: MANIFEST.json lists every shipped file with its SHA-256, the script that produced
it and the SHA-256 of that script's inputs. tests/test_manifest.py recomputes every hash.

    python -m sfx.manifest
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "MANIFEST.json")

LINEAGE = {
    "schemafix.py": ("(source)", []),
    "contracts/schema_probe.py": ("build.py", ["src/schema_probe.py", "schemafix.py"]),
    "contracts/control_probe.py": ("build.py", ["src/control_probe.py", "schemafix.py"]),
    "data/items.json": ("sfx/items.py", []),
    "data/prereg.json": ("sfx/prereg.py", ["schemafix.py", "contracts/schema_probe.py", "contracts/control_probe.py",
                                           "data/items.json"]),
    "data/offline.json": ("sfx/offline.py", ["schemafix.py"]),
    "data/ethpq_replay.json": ("sfx/offline.py", ["schemafix.py"]),
    "data/live/run.json": ("sfx/live.py", ["contracts/schema_probe.py", "contracts/control_probe.py", "data/items.json"]),
    "data/live/transactions.jsonl.gz": ("sfx/live.py", ["contracts/schema_probe.py", "contracts/control_probe.py"]),
    "data/rows.json": ("sfx/analyze.py", ["data/live/run.json", "data/live/transactions.jsonl.gz", "data/items.json"]),
    "data/summary.json": ("sfx/analyze.py", ["data/live/run.json", "data/live/transactions.jsonl.gz", "data/items.json",
                                             "data/offline.json", "data/ethpq_replay.json"]),
    "data/verify.json": ("verify.py", ["data/summary.json", "data/live/transactions.jsonl.gz", "data/prereg.json"]),
    "data/leak_scan.json": ("sfx/leakscan.py", []),
}


def sha(rel: str) -> str:
    h = hashlib.sha256()
    with open(os.path.join(ROOT, rel), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def build() -> dict:
    files = {}
    for rel, (producer, inputs) in sorted(LINEAGE.items()):
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        files[rel] = {"sha256": sha(rel), "producer": producer,
                      "producer_sha256": sha(producer) if producer != "(source)" else None,
                      "inputs": {i: sha(i) for i in inputs}}
    return {"schema": "schemafix.manifest.v1", "files": files}


def main():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(build(), f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote MANIFEST.json")


if __name__ == "__main__":
    main()
