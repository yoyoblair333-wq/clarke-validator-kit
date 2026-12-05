"""Copy the input files this study reads from sibling kit studies into data/inputs/ (byte copies), and record
their source path and SHA-256 in data/inputs/SOURCES.json. Run once; everything downstream reads data/inputs/ only.
The atlas transaction table is large, so only (hash, created_ts) for the transactions used here is extracted."""
import csv
import glob
import gzip
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from decor import DATA, RESEARCH  # noqa: E402

INP = os.path.join(DATA, "inputs")
COPY = {
    "pps_items.csv": "peer-prediction-scoring/data/items.csv",
    "pps_reports.csv": "peer-prediction-scoring/data/reports.csv",
    "jvs_items_scored.csv": "jury-vs-single/data/items_scored.csv",
    "jvs_seats.jsonl": "jury-vs-single/data/seats.jsonl",
    "jbr_txs.csv": "judge-bias-replication/data/txs.csv",
    "pmr_results.csv": "prediction-market-resolution/data/results.csv",
    "mlc_runs.jsonl": "multilingual-consensus/data/runs.jsonl",
    "odsec_runs.jsonl": "replicate-od-security/data/live/runs.jsonl",
    "odsec_items_subset.jsonl": "replicate-od-security/data/items_subset.jsonl",
    "bradbury_stake_epoch9.json": "pq-committee-vrf/data/sources/bradbury_stake_epoch9.json",
}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    os.makedirs(os.path.join(INP, "odsec_tx"), exist_ok=True)
    src = {}
    for dst, rel in COPY.items():
        p = os.path.join(RESEARCH, rel)
        shutil.copyfile(p, os.path.join(INP, dst))
        src[dst] = {"from": "research/" + rel, "sha256": sha(p)}
    runs = [json.loads(x) for x in open(os.path.join(INP, "odsec_runs.jsonl")) if x.strip()]
    judge = {r["tx"] for r in runs if r.get("event") == "sent" and "|judge|" in r.get("job", "")}
    for f in sorted(glob.glob(os.path.join(RESEARCH, "replicate-od-security/data/live/tx/*.json"))):
        if json.load(open(f)).get("hash") in judge:
            dst = "odsec_tx/" + os.path.basename(f)
            shutil.copyfile(f, os.path.join(INP, dst))
            src[dst] = {"from": "research/replicate-od-security/data/live/tx/" + os.path.basename(f), "sha256": sha(f)}
    want = {r["tx"].lower() for r in csv.DictReader(open(os.path.join(INP, "pps_items.csv")))}
    atlas = os.path.join(RESEARCH, "receipts-atlas/data/atlas_tx.csv.gz")
    rows = []
    with gzip.open(atlas, "rt") as f:
        for r in csv.DictReader(f):
            if r["hash"].lower() in want:
                rows.append((r["hash"].lower(), r["created_ts"]))
    with open(os.path.join(INP, "atlas_created_ts.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["hash", "created_ts"])
        w.writerows(sorted(rows))
    src["atlas_created_ts.csv"] = {"from": "research/receipts-atlas/data/atlas_tx.csv.gz (hash, created_ts columns, "
                                   "rows whose hash is in pps_items.csv)", "sha256": sha(atlas)}
    json.dump(src, open(os.path.join(INP, "SOURCES.json"), "w"), indent=1, sort_keys=True)
    print(len(src), "inputs;", len(judge), "odsec judge txs;", len(rows), "atlas timestamps")


if __name__ == "__main__":
    main()
