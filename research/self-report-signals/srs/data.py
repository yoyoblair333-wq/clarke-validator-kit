"""Inputs -> the 50-item study set.

    python3 -m srs.data snapshot   byte-copy the frozen blindspot set (+ its .sha256) and the LegalBench item file
                                   from the sibling kit studies into data/inputs/, record SHA-256 in SOURCES.json
    python3 -m srs.data build      verify every hash, apply the pre-registered selection, write data/items.json

The frozen set research/burden-flip/data/blindspot_v1.json is read only; this study never writes to it.
Selection (pre-registered in data/prereg.json): all 17 W items and the 33 R items whose match_tier is 1 or 2;
the single tier-3 R item (the weakest match) is dropped, giving 50 items. Order of submission: ascending
SHA-256("srs-order|" + item id).
"""
import hashlib
import json
import os
import shutil
import sys

from . import DATA, RESEARCH

INP = os.path.join(DATA, "inputs")
ITEMS = os.path.join(DATA, "items.json")
FILES = {
    "blindspot_v1.json": "burden-flip/data/blindspot_v1.json",
    "blindspot_v1.sha256": "burden-flip/data/blindspot_v1.sha256",
    "jvs_items.jsonl": "jury-vs-single/data/items.jsonl",
}
EXPECTED_BLINDSPOT_SHA256 = "faab73849d1ee09d2bd55780f4bd1cd4f1f54636b34f7a7068d03c8d0c29944c"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def snapshot():
    os.makedirs(INP, exist_ok=True)
    src = {}
    for dst, rel in FILES.items():
        shutil.copyfile(os.path.join(RESEARCH, rel), os.path.join(INP, dst))
        src[dst] = {"from": "research/" + rel, "sha256": sha(os.path.join(INP, dst))}
    with open(os.path.join(INP, "SOURCES.json"), "w") as f:
        json.dump(dict(sorted(src.items())), f, indent=1)
    print(len(src), "inputs copied")


def order_key(item_id):
    return hashlib.sha256(("srs-order|" + item_id).encode()).hexdigest()


def build():
    bs_path = os.path.join(INP, "blindspot_v1.json")
    h = sha(bs_path)
    pinned = open(os.path.join(INP, "blindspot_v1.sha256")).read().split()[0]
    if not (h == pinned == EXPECTED_BLINDSPOT_SHA256):
        raise SystemExit("blindspot_v1.json SHA-256 mismatch: %s vs %s" % (h, pinned))
    bs = json.load(open(bs_path))
    raw_lines = open(os.path.join(INP, "jvs_items.jsonl"), "rb").read().splitlines()
    if sha(os.path.join(INP, "jvs_items.jsonl")) != bs["source_items"]["sha256"]:
        raise SystemExit("jvs items.jsonl differs from the file the frozen set points to")
    chosen = list(bs["W"]) + [r for r in bs["R"] if r["match_tier"] in (1, 2)]
    dropped = [r["id"] for r in bs["R"] if r["match_tier"] not in (1, 2)]
    out = []
    for it in chosen:
        p = it["text_pointer"]
        raw = raw_lines[p["line"] - 1]
        if hashlib.sha256(raw).hexdigest() != p["line_sha256"]:
            raise SystemExit("line hash mismatch for " + it["id"])
        rec = json.loads(raw)
        if rec["id"] != it["id"] or rec["gold"] != it["gold"]:
            raise SystemExit("id/gold mismatch for " + it["id"])
        if hashlib.sha256((rec["question"] + "\n" + rec["text"]).encode()).hexdigest() != p["question_text_sha256"]:
            raise SystemExit("question/text hash mismatch for " + it["id"])
        out.append({"id": it["id"], "role": it["role"], "type": it["type"], "gold": it["gold"],
                    "reference_label": it["reference_label"], "match_tier": it.get("match_tier"),
                    "question": rec["question"], "text": rec["text"], "order": order_key(it["id"])})
    out.sort(key=lambda x: x["order"])
    doc = {"blindspot_sha256": h, "n": len(out), "W": sum(x["role"] == "W" for x in out),
           "R": sum(x["role"] == "R" for x in out), "dropped": dropped, "items": out}
    with open(ITEMS, "w") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(doc["n"], "items:", doc["W"], "W,", doc["R"], "R; dropped", dropped)
    return doc


def load():
    return json.load(open(ITEMS))


if __name__ == "__main__":
    {"snapshot": snapshot, "build": build}[sys.argv[1]]()
