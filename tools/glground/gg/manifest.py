"""Evidence lineage: MANIFEST.json lists every shipped file with its SHA-256, the script that produced it
and the SHA-256 of that script's inputs. tests/test_release.py recomputes every hash.

    python -m gg.manifest
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "MANIFEST.json")
LIVE = ["data/live/run.json", "data/live/transactions.jsonl.gz"]
LINEAGE = {
    "glground.py": ("(source)", []),
    "contracts/ground_probe.py": ("build.py", ["src/ground_probe.py", "glground.py"]),
    "data/items_lock.json": ("gg/items.py", []),
    "data/blind_questions.json": ("gg/items.py", []),
    "data/checklists.json": ("gg/checklists.py", ["data/blind_questions.json", "glground.py"]),
    "data/checklists.commit.json": ("gg/checklists.py", ["data/checklists.json"]),
    "data/prereg.json": ("gg/prereg.py", ["glground.py", "contracts/ground_probe.py", "data/checklists.json",
                                          "gg/plan.py", "gg/live.py"]),
    "data/live/run.json": ("gg/live.py", ["contracts/ground_probe.py", "data/prereg.json"]),
    "data/live/transactions.jsonl.gz": ("gg/live.py", ["contracts/ground_probe.py", "data/prereg.json"]),
    "data/rows.json": ("gg/analyze.py", LIVE + ["data/checklists.json", "glground.py"]),
    "data/summary.json": ("gg/analyze.py", LIVE + ["data/checklists.json", "glground.py", "data/prereg.json"]),
    "data/verify.json": ("verify.py", LIVE + ["data/summary.json", "data/prereg.json", "data/checklists.json"]),
    "data/leak_scan.json": ("gg/leakscan.py", []),
    "README.md": ("(source)", []),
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
    return {"schema": "glground.manifest.v1",
            "external_inputs": {"research/burden-flip/data/blindspot_v1.json":
                                "faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c",
                                "research/jury-vs-single/data/items.jsonl":
                                "11a0fd1daa35a6831b3bfc8ccd99deef73bc7fcb617c13a2eec3e4d6fcc39129"},
            "files": files}


def main():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(build(), f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote MANIFEST.json")


if __name__ == "__main__":
    main()
