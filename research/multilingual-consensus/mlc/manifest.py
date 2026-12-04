"""Evidence lineage: MANIFEST.json with the SHA-256 of every data and output file, the script that
produced it (and that script's hash) and the hashes of its inputs.

    python -m mlc.manifest          # write MANIFEST.json
"""
import glob
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(path):
    h = hashlib.sha256()
    with open(os.path.join(ROOT, path), "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def rel(paths):
    return sorted(os.path.relpath(p, ROOT) for p in paths)


def tx_dir_hash():
    """One hash for the receipt folder: sha256 over 'name sha' lines, sorted by name."""
    lines = [f"{os.path.basename(p)} {sha(p)}" for p in rel(glob.glob(os.path.join(ROOT, "data", "tx", "*.json")))]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), len(lines)


def groups():
    cases = rel(glob.glob(os.path.join(ROOT, "data", "cases", "*.json")))
    contract = ["contracts/mlc_judge.py"]
    tx = rel(glob.glob(os.path.join(ROOT, "data", "tx", "*.json")))
    live = [p for p in ["data/runs.jsonl", "data/deployment.json"] + rel(glob.glob(os.path.join(ROOT, "data", "run_log_*.txt")))
            if os.path.exists(os.path.join(ROOT, p))]
    analysed = [p for p in ["data/txs.csv", "data/per_language.csv", "data/flips.csv", "data/borderline.csv",
                            "data/summary.json"] if os.path.exists(os.path.join(ROOT, p))]
    charts = rel(glob.glob(os.path.join(ROOT, "charts", "*.png")))
    return [
        {"files": cases, "producer": "hand-written translations (see review_notes in each file)", "inputs": []},
        {"files": contract, "producer": "hand-written Intelligent Contract", "inputs": []},
        {"files": live + tx, "producer": "scripts/run.py + scripts/collect.py (studionet)",
         "inputs": cases + contract},
        {"files": analysed, "producer": "mlc/analyze.py",
         "inputs": cases + ["data/runs.jsonl", "data/tx/"], "uses": ["mlc/receipts.py", "mlc/stats.py"]},
        {"files": charts, "producer": "mlc/charts.py",
         "inputs": [p for p in analysed if p.endswith(".csv")]},
        {"files": [p for p in ["data/verify.json"] if os.path.exists(os.path.join(ROOT, p))],
         "producer": "verify.py", "inputs": cases + ["data/runs.jsonl", "data/tx/", "data/summary.json"]},
    ]


def build():
    txh, txn = tx_dir_hash()

    def h(p):
        return txh if p == "data/tx/" else sha(p)
    entries = []
    for g in groups():
        prod = g["producer"].split(" ")[0]
        prod_files = [x for x in g["producer"].replace("+", " ").split() if x.endswith(".py")]
        for f in g["files"]:
            entries.append({"path": f, "sha256": sha(f), "bytes": os.path.getsize(os.path.join(ROOT, f)),
                            "producer": g["producer"],
                            "producer_sha256": {p: sha(p) for p in prod_files + g.get("uses", [])} or None,
                            "inputs": {i: h(i) for i in g["inputs"]}})
        del prod
    return {"generated_by": "mlc/manifest.py", "tx_dir": {"sha256": txh, "files": txn},
            "files": entries}


def main():
    m = build()
    with open(os.path.join(ROOT, "MANIFEST.json"), "w") as f:
        json.dump(m, f, indent=1)
    print(len(m["files"]), "files in MANIFEST.json")


if __name__ == "__main__":
    main()
