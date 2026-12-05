"""The transaction plan (no network). Deterministic from the frozen item set and the committed checklists.

    main      51 transactions, one item each, the item's own checklist
    shuffled  6 transactions x 3 items (6 W + 12 R), each item with ANOTHER question's checklist
    repeat    10 transactions, the same 3 items (1 W + 2 R) each time, own checklists (noise floor)
    + 1 deploy = 68 of the 70-transaction cap
"""
import hashlib
import json
import random

from . import checklists as CK
from . import items as I

SEED = 20261205
N_SHUF_W, N_SHUF_R = 6, 12
N_REP_W, N_REP_R, N_REPEATS = 1, 2, 10


def rank(tag: str, iid: str) -> str:
    return hashlib.sha256(("glground|" + tag + "|" + iid).encode()).hexdigest()


def pick(items, role, n, tag):
    return [i["id"] for i in sorted((i for i in items if i["role"] == role), key=lambda i: rank(tag, i["id"]))[:n]]


def shuffled_map(items, ck):
    """Each sampled item gets the checklist of the next item (by rank over all 51) whose question differs."""
    order = sorted(items, key=lambda i: rank("donor", i["id"]))
    out = {}
    for k, it in enumerate(order):
        for j in range(1, len(order)):
            d = order[(k + j) % len(order)]
            if ck["items"][d["id"]] != ck["items"][it["id"]]:
                out[it["id"]] = d["id"]
                break
    return out


def payload(it, ck, arm, donor=None):
    cl = CK.checklist_for(donor or it["id"], ck)
    return {"id": it["id"], "arm": arm, "question": it["question"], "text": it["text"],
            "text_sha256": it["text_sha256"], "checklist": cl}


def plan(items=None, ck=None) -> list:
    items = items or I.load_items()
    ck = ck or CK.load()
    by = {i["id"]: i for i in items}
    jobs = []
    main = sorted(by)
    random.Random(SEED).shuffle(main)
    for iid in main:
        jobs.append({"key": "main|" + iid, "arm": "main", "items": [iid]})
    shuf = pick(items, "W", N_SHUF_W, "shuffled") + pick(items, "R", N_SHUF_R, "shuffled")
    random.Random(SEED + 1).shuffle(shuf)
    donors = shuffled_map(items, ck)
    for b in range(0, len(shuf), 3):
        jobs.append({"key": "shuffled|%d" % (b // 3), "arm": "shuffled", "items": shuf[b:b + 3],
                     "donors": {i: donors[i] for i in shuf[b:b + 3]}})
    rep = pick(items, "W", N_REP_W, "repeat") + pick(items, "R", N_REP_R, "repeat")
    for r in range(N_REPEATS):
        jobs.append({"key": "repeat|%d" % r, "arm": "repeat", "items": list(rep)})
    return jobs


def batch_json(job, items=None, ck=None) -> str:
    items = items or I.load_items()
    ck = ck or CK.load()
    by = {i["id"]: i for i in items}
    donors = job.get("donors") or {}
    return json.dumps([payload(by[i], ck, job["arm"], donors.get(i)) for i in job["items"]], sort_keys=True,
                      ensure_ascii=False)


if __name__ == "__main__":
    js = plan()
    print(len(js), "transactions + 1 deploy;", {a: sum(1 for j in js if j["arm"] == a) for a in ("main", "shuffled", "repeat")})
