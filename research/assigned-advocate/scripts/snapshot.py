"""Copy the two read-only inputs into data/inputs/ and record their SHA-256 in data/inputs/SOURCES.json.

    python scripts/snapshot.py

The item set research/burden-flip/data/blindspot_v1.json is frozen by a sibling study and is never
written here: its SHA-256 is checked against research/burden-flip/data/blindspot_v1.sha256 and the
file is copied byte for byte. The item texts come from research/jury-vs-single/data/items.jsonl
(LegalBench tasks, CC BY 4.0), the file the item set points into.
"""
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEARCH = os.path.dirname(HERE)
OUT = os.path.join(HERE, "data", "inputs")
SRC = {"blindspot_v1.json": "burden-flip/data/blindspot_v1.json",
       "jvs_items.jsonl": "jury-vs-single/data/items.jsonl"}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def main():
    want = open(os.path.join(RESEARCH, "burden-flip", "data", "blindspot_v1.sha256")).read().split()[0]
    bs = os.path.join(RESEARCH, SRC["blindspot_v1.json"])
    if sha(bs) != want:
        sys.exit("blindspot_v1.json does not match blindspot_v1.sha256: refusing to use it")
    os.makedirs(OUT, exist_ok=True)
    rec = {}
    for name, rel in SRC.items():
        shutil.copyfile(os.path.join(RESEARCH, rel), os.path.join(OUT, name))
        rec[name] = {"source": "research/" + rel, "sha256": sha(os.path.join(OUT, name))}
    rec["blindspot_v1.json"]["sha256_file"] = "research/burden-flip/data/blindspot_v1.sha256"
    rec["blindspot_v1.json"]["sha256_expected"] = want
    items_sha = json.load(open(os.path.join(OUT, "blindspot_v1.json")))["source_items"]["sha256"]
    if items_sha != rec["jvs_items.jsonl"]["sha256"]:
        sys.exit("items.jsonl is not the file the item set was frozen against")
    json.dump(rec, open(os.path.join(OUT, "SOURCES.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(rec, indent=1))


if __name__ == "__main__":
    main()
