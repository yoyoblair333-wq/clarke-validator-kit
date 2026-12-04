#!/usr/bin/env python3
"""Write MANIFEST.json: SHA-256 of every shipped file, with the script that produced it and
the inputs it was produced from."""
import hashlib
import json
import os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {"MANIFEST.json", "PRIVATE-NOTES.md"}
BUILD_IN = ["data/inputs/jury_vs_single_seats.jsonl", "data/inputs/jury_vs_single_reported.json",
            "data/claims.json", "data/items_subset.jsonl", "data/live/runs.jsonl", "data/live/tx/"]
PRODUCER = {
    "data/calibration.json": ("scripts/build.py (odsec/calibrate.py)", BUILD_IN[:2]),
    "data/model_exact.csv": ("scripts/build.py (odsec/model.py exact)", ["data/calibration.json"]),
    "data/model_mc.csv": ("scripts/build.py (odsec/model.py simulate, seeds in file)", ["data/calibration.json"]),
    "data/honest_fraction.csv": ("scripts/build.py", ["data/calibration.json"]),
    "data/adversarial_3of5.csv": ("scripts/build.py", ["data/calibration.json"]),
    "data/live_summary.json": ("scripts/build.py (odsec/live.py)", BUILD_IN[3:]),
    "data/claims_table.csv": ("scripts/build.py (scripts/claims_table.py)", BUILD_IN),
    "data/summary.json": ("scripts/build.py", BUILD_IN),
    "data/live/runs.jsonl": ("scripts/run_live.py (studionet, append-only)", ["contracts/od_probe.py", "data/items_subset.jsonl"]),
    "data/items_subset.jsonl": ("one-off selection from research/jury-vs-single/data/items.jsonl + items_scored.csv "
                                "(the 12 items the jury got wrong + the first 4 contested items it got right, by id)",
                                ["research/jury-vs-single/data/items.jsonl", "research/jury-vs-single/data/items_scored.csv"]),
    "data/inputs/jury_vs_single_seats.jsonl": ("byte copy of research/jury-vs-single/data/seats.jsonl", []),
    "data/inputs/jury_vs_single_items_scored.csv": ("byte copy of research/jury-vs-single/data/items_scored.csv", []),
    "data/inputs/jury_vs_single_reported.json": ("excerpt of research/jury-vs-single/data/summary.json", []),
    "data/claims.json": ("hand-written from docs.genlayer.com / genlayer.com pages fetched 2026-12-04", []),
}


def main():
    files = []
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = sorted(d for d in dn if d not in ("__pycache__", ".pytest_cache"))
        for f in sorted(fn):
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            if rel in SKIP or f.endswith(".pyc"):
                continue
            h = hashlib.sha256(open(os.path.join(dp, f), "rb").read()).hexdigest()
            prod, inp = PRODUCER.get(rel, (None, None))
            if rel.startswith("data/live/tx/"):
                prod, inp = "scripts/collect.py (eth_getTransactionByHash, trimmed by odsec/receipts.slim)", ["data/live/runs.jsonl"]
            e = {"path": rel, "sha256": h, "bytes": os.path.getsize(os.path.join(dp, f))}
            if prod:
                e["producer"], e["inputs"] = prod, inp
            files.append(e)
    man = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source_hashes": {"research/jury-vs-single/data/seats.jsonl":
                             "52fe0023933fe948edadbcfc1a211a90a735c095d8ca6785bffc79bcdd1da3d4",
                             "research/jury-vs-single/data/items_scored.csv":
                             "bfe58b4daee28e90500152e6ab8cc5dfba4d3526a285fb7e04cfe9659872b884"},
           "files": files}
    with open(os.path.join(ROOT, "MANIFEST.json"), "w") as f:
        json.dump(man, f, indent=1)
        f.write("\n")
    print(f"MANIFEST.json: {len(files)} files")


if __name__ == "__main__":
    main()
