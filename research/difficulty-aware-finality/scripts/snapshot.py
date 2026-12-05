"""Byte-copy the inputs from the sibling kit studies into data/inputs/ and record SHA-256 + origin in SOURCES.json."""
import glob
import hashlib
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(ROOT)
INP = os.path.join(ROOT, "data", "inputs")

FILES = {
    "pps_items.csv": "peer-prediction-scoring/data/items.csv",
    "pps_reports.csv": "peer-prediction-scoring/data/reports.csv",
    "jvs_items_scored.csv": "jury-vs-single/data/items_scored.csv",
    "jvs_seats.jsonl": "jury-vs-single/data/seats.jsonl",
    "jbr_txs.csv": "judge-bias-replication/data/txs.csv",
    "pmr_results.csv": "prediction-market-resolution/data/results.csv",
    "mlc_runs.jsonl": "multilingual-consensus/data/runs.jsonl",
    "odsec_runs.jsonl": "replicate-od-security/data/live/runs.jsonl",
    "odsec_items_subset.jsonl": "replicate-od-security/data/items_subset.jsonl",
    # receipts-atlas creation times, already filtered to the pps transactions by decorrelated-consensus
    "atlas_created_ts.csv": "decorrelated-consensus/data/inputs/atlas_created_ts.csv",
}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    os.makedirs(os.path.join(INP, "odsec_tx"), exist_ok=True)
    src = {}
    for dst, rel in FILES.items():
        shutil.copyfile(os.path.join(KIT, rel), os.path.join(INP, dst))
        src[dst] = {"from": "research/" + rel, "sha256": sha(os.path.join(INP, dst))}
    runs = [json.loads(x) for x in open(os.path.join(INP, "odsec_runs.jsonl")) if x.strip()]
    judge = {r["tx"] for r in runs if r.get("event") == "sent" and str(r.get("job", "")).startswith("E4|judge|")}
    for f in sorted(glob.glob(os.path.join(KIT, "replicate-od-security/data/live/tx/*.json"))):
        h = os.path.basename(f)[:-5]
        if h in judge:
            d = "odsec_tx/" + h + ".json"
            shutil.copyfile(f, os.path.join(INP, d))
            src[d] = {"from": "research/replicate-od-security/data/live/tx/" + h + ".json", "sha256": sha(os.path.join(INP, d))}
    json.dump(dict(sorted(src.items())), open(os.path.join(INP, "SOURCES.json"), "w"), indent=1)
    print(len(src), "inputs copied")


if __name__ == "__main__":
    main()
