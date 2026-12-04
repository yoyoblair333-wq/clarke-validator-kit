"""MANIFEST.json: every file of this tool with its SHA-256 and size, and for generated files the
command that produced them and their inputs. tests/test_manifest.py recomputes every hash.

    python -m eqsynth.manifest
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", ".pytest_cache", "artifacts"}
SKIP_FILES = {"MANIFEST.json"}
LINEAGE = {
    "compiled/": ("python -m eqsynth compile-all specs -o compiled", ["specs/", "eqsynth/", "eqsynth/vendor/cmpguard.py"]),
    "contracts/eqsynth_probe.py": ("python -m eqsynth bundle specs/... -o contracts/eqsynth_probe.py", ["specs/", "eqsynth/"]),
    "data/live/run.json": ("python -m eqsynth.live deploy / run (studionet)", ["contracts/eqsynth_probe.py", "compiled/*/spec.json"]),
    "data/live/transactions.jsonl.gz": ("python -m eqsynth.live (raw receipts, contract state/code trimmed)", []),
    "data/live/run.log": ("python -m eqsynth.live run (console output)", []),
    "data/live_rows.json": ("python -m eqsynth.analyze", ["data/live/run.json", "data/live/transactions.jsonl.gz"]),
    "data/offline.json": ("python -m eqsynth.analyze", ["compiled/*/risk.json"]),
    "data/summary.json": ("python -m eqsynth.analyze", ["compiled/*/risk.json", "data/live/run.json", "data/live/transactions.jsonl.gz"]),
    "data/verify.json": ("python verify.py (independent)", ["data/summary.json", "data/live/transactions.jsonl.gz", "compiled/", "specs/"]),
    "data/leak_scan.json": ("python -m eqsynth.leakscan", []),
    "data/chain_reread.json": ("python3 crosscheck_chain.py (read-only re-read of every hash from studionet)", ["data/live/run.json", "specs/"]),
    "data/live/SHA256SUMS": ("python3 reproduce.py (hashes of the raw files in data/live/)", ["data/live/"]),
}
SOURCES = {"eqsynth/vendor/cmpguard.py": "copied verbatim from research/comparator-greyboxing/cmpguard.py (cmpguard v1.0, MIT)"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def files():
    out = []
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = sorted(d for d in dn if d not in SKIP_DIRS)
        for f in sorted(fn):
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            if rel not in SKIP_FILES and not f.endswith((".pyc", ".tmp")):
                out.append(rel)
    return sorted(out)


def producer(rel):
    for k, v in LINEAGE.items():
        if rel == k or (k.endswith("/") and rel.startswith(k)):
            return {"by": v[0], "inputs": v[1]}
    return None


def build():
    entries = []
    for rel in files():
        e = {"path": rel, "sha256": sha(os.path.join(ROOT, rel)), "bytes": os.path.getsize(os.path.join(ROOT, rel))}
        p = producer(rel)
        if p:
            e["produced"] = p
        if rel in SOURCES:
            e["source"] = SOURCES[rel]
        entries.append(e)
    return {"tool": "eqsynth", "version": "1.0", "files": entries}


def main():
    m = build()
    with open(os.path.join(ROOT, "MANIFEST.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1, sort_keys=True)
        f.write("\n")
    print("MANIFEST.json: %d files" % len(m["files"]))


if __name__ == "__main__":
    main()
