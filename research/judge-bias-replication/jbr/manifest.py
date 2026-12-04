"""Evidence lineage: MANIFEST.json with the SHA-256 of every data and output file, the script that
produced it (with that script's hash) and the hashes of its inputs.

    python -m jbr.manifest          # write MANIFEST.json
    python -m jbr.manifest --check  # exit 1 if any recorded hash no longer matches
"""
import glob
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(path):
    h = hashlib.sha256()
    with open(os.path.join(ROOT, path), "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def rel(pattern):
    return sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, pattern)))


def exists(paths):
    return [p for p in paths if os.path.exists(os.path.join(ROOT, p))]


def tx_dir_hash():
    """One hash for the receipt folder: sha256 over 'name sha' lines, sorted by name."""
    lines = [f"{os.path.basename(p)} {sha(p)}" for p in rel("data/tx/*.json")]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), len(lines)


def groups():
    cases = ["data/cases.json"]
    contract = ["contracts/bias_judge.py"]
    live = exists(["data/runs.jsonl", "data/deployment.json"]) + rel("data/run_log*.txt")
    tx = rel("data/tx/*.json")
    analysed = exists(["data/txs.csv", "data/seats.csv", "data/pairs.csv", "data/families.csv", "data/summary.json"])
    charts = rel("charts/*.png")
    return [
        {"files": cases, "producer": "hand-written disputes", "uses": [], "inputs": []},
        {"files": contract, "producer": "hand-written Intelligent Contract", "uses": [], "inputs": []},
        {"files": live + tx, "producer": "scripts/run.py + scripts/collect.py (studionet)",
         "uses": ["scripts/run.py", "scripts/collect.py", "jbr/manipulate.py", "jbr/receipts.py"],
         "inputs": cases + contract},
        {"files": analysed, "producer": "jbr/analyze.py",
         "uses": ["jbr/analyze.py", "jbr/receipts.py", "jbr/stats.py", "jbr/manipulate.py"],
         "inputs": cases + ["data/runs.jsonl", "data/tx/"]},
        {"files": charts, "producer": "jbr/charts.py", "uses": ["jbr/charts.py"],
         "inputs": exists(["data/summary.json", "data/families.csv"])},
        {"files": exists(["data/verify.json"]), "producer": "verify.py", "uses": ["verify.py"],
         "inputs": cases + ["data/runs.jsonl", "data/tx/", "data/summary.json"]},
    ]


def build():
    txh, txn = tx_dir_hash()

    def h(p):
        return txh if p == "data/tx/" else sha(p)
    entries = []
    for g in groups():
        for f in g["files"]:
            entries.append({"path": f, "sha256": sha(f), "bytes": os.path.getsize(os.path.join(ROOT, f)),
                            "producer": g["producer"],
                            "producer_sha256": {p: sha(p) for p in g["uses"]} or None,
                            "inputs": {i: h(i) for i in g["inputs"]}})
    return {"generated_by": "jbr/manifest.py", "tx_dir": {"sha256": txh, "files": txn}, "files": entries}


def check(m=None):
    """List of mismatches between MANIFEST.json and the files on disk (empty = all good)."""
    m = m or json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    bad = []
    txh, txn = tx_dir_hash()
    if m["tx_dir"]["sha256"] != txh or m["tx_dir"]["files"] != txn:
        bad.append("data/tx/")
    for e in m["files"]:
        if not os.path.exists(os.path.join(ROOT, e["path"])) or sha(e["path"]) != e["sha256"]:
            bad.append(e["path"])
        for p, v in (e.get("producer_sha256") or {}).items():
            if sha(p) != v:
                bad.append(f"{e['path']} <- producer {p}")
        for p, v in e["inputs"].items():
            if (txh if p == "data/tx/" else sha(p)) != v:
                bad.append(f"{e['path']} <- input {p}")
    return bad


def main():
    if "--check" in sys.argv:
        bad = check()
        print("MANIFEST ok" if not bad else "MANIFEST mismatch: " + ", ".join(bad[:10]))
        return 1 if bad else 0
    m = build()
    with open(os.path.join(ROOT, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1)
    print(len(m["files"]), "files in MANIFEST.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
