"""Evidence lineage: MANIFEST.json lists every data file with its SHA-256, the script that produced
it, that script's SHA-256 and the SHA-256 of its inputs at the time. tests/test_manifest.py
recomputes every hash.

    python -m iex.manifest          write MANIFEST.json
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "MANIFEST.json")
PAGES = ["data/pages/p%02d.txt" % i for i in range(12)]
LIVE_IN = ["contracts/independence_canary.py", "iex/canary.py", "data/pages.json"]
AN_IN = ["data/live/transactions.jsonl.gz", "data/live/run.json", "data/pages.json", "iex/lazy.py", "iex/stats.py",
         "iex/canary.py"]

# file -> (producer, [inputs])
LINEAGE = {
    "data/pages.json": ("iex/pages.py", []),
    **{p: ("iex/pages.py", []) for p in PAGES},
    "data/live/run.json": ("iex/live.py", LIVE_IN),
    "data/live/transactions.jsonl.gz": ("iex/live.py", LIVE_IN),
    "data/live/SHA256SUMS": ("sha256sum (after the live run)", ["data/live/run.json", "data/live/transactions.jsonl.gz"]),
    "data/crosscheck.json": ("verify.py", ["data/live/transactions.jsonl.gz", "data/live/run.json", "data/pages.json",
                                           "data/summary.json"]),
    "data/seats.csv": ("iex/analyze.py", AN_IN),
    "data/transactions.csv": ("iex/analyze.py", AN_IN),
    "data/by_family.csv": ("iex/analyze.py", AN_IN),
    "data/by_validator.csv": ("iex/analyze.py", AN_IN),
    "data/lazy_sim.json": ("iex/analyze.py", AN_IN),
    "data/summary.json": ("iex/analyze.py", AN_IN),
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
        files[rel] = {"sha256": sha(rel), "producer": producer,
                      "producer_sha256": sha(producer) if os.path.exists(os.path.join(ROOT, producer)) else None,
                      "inputs": {i: sha(i) for i in inputs}}
    return {"schema": "independent-execution.manifest.v1", "files": files}


def main():
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(build(), f, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote MANIFEST.json")


if __name__ == "__main__":
    main()
