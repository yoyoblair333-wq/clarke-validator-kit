"""The 30 study items: every W item of blindspot-set v1 plus 13 matched R items, chosen by a seeded rule.

    python -m adv.data        print the selection (no network)

Rules (fixed in data/prereg.json before any transaction):
  * W: all 17 W items of the frozen set.
  * R: each W item's slot-1 partner from the frozen set (same task type and gold where possible,
    tier recorded there). 17 partners exist and 13 are needed, so W items are ranked by
    SHA-256("assigned-advocate-v1|pickR|" + w_id) ascending and the first 13 contribute their
    slot-1 partner.
  * last_side (which case the debate arm shows LAST), balanced within each role: items of a role
    are ranked by SHA-256("assigned-advocate-v1|last|" + id) and alternate yes, no, yes, ...
  * swap set (order control D4): the 5 W and the 5 R items with the lowest
    SHA-256("assigned-advocate-v1|swap|" + id); each is re-judged once with last_side flipped.
Texts are resolved through each item's text_pointer and checked against its line and
question+text hashes.
"""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(ROOT, "data", "inputs")
SEED = "assigned-advocate-v1"
N_R = 13
N_SWAP_EACH = 5


def h(s: str) -> int:
    return int(hashlib.sha256(s.encode()).hexdigest(), 16)


def frozen():
    src = json.load(open(os.path.join(INP, "SOURCES.json")))
    p = os.path.join(INP, "blindspot_v1.json")
    got = hashlib.sha256(open(p, "rb").read()).hexdigest()
    if got != src["blindspot_v1.json"]["sha256_expected"]:
        raise SystemExit("blindspot_v1.json copy does not match the frozen SHA-256")
    return json.load(open(p))


def texts():
    lines = open(os.path.join(INP, "jvs_items.jsonl"), "rb").read().splitlines()
    return lines


def resolve(it, lines):
    tp = it["text_pointer"]
    raw = lines[tp["line"] - 1]
    if hashlib.sha256(raw).hexdigest() != tp["line_sha256"]:
        raise SystemExit("line hash mismatch for " + it["id"])
    rec = json.loads(raw)
    if rec["id"] != it["id"] or rec["gold"] != it["gold"]:
        raise SystemExit("pointer resolves to the wrong item for " + it["id"])
    if hashlib.sha256((rec["question"] + "\n" + rec["text"]).encode()).hexdigest() != tp["question_text_sha256"]:
        raise SystemExit("question/text hash mismatch for " + it["id"])
    return rec


def select():
    fz = frozen()
    lines = texts()
    W = sorted(fz["W"], key=lambda x: x["id"])
    R_by = {r["id"]: r for r in fz["R"]}
    ranked = sorted(W, key=lambda w: h(SEED + "|pickR|" + w["id"]))
    picks = [R_by[w["partners"][0]["id"]] for w in ranked[:N_R]]
    assert len({p["id"] for p in picks}) == N_R
    items = []
    for it in W + sorted(picks, key=lambda x: x["id"]):
        rec = resolve(it, lines)
        items.append({
            "id": it["id"], "role": it["role"], "type": it["type"], "gold": it["gold"],
            "reference_label": it["reference_label"], "matched_to": it.get("matched_to"),
            "match_tier": it.get("match_tier"), "question": rec["question"], "text": rec["text"],
            "text_sha256": hashlib.sha256(rec["text"].encode("utf-8")).hexdigest(),
            "source_task": rec.get("source_task"),
        })
    for role in ("W", "R"):
        pool = sorted([x for x in items if x["role"] == role], key=lambda x: h(SEED + "|last|" + x["id"]))
        for k, x in enumerate(pool):
            x["last_side"] = "yes" if k % 2 == 0 else "no"
    swap = []
    for role in ("W", "R"):
        pool = sorted([x for x in items if x["role"] == role], key=lambda x: h(SEED + "|swap|" + x["id"]))
        swap += [x["id"] for x in pool[:N_SWAP_EACH]]
    for x in items:
        x["swap"] = x["id"] in swap
    return items


def by_id():
    return {x["id"]: x for x in select()}


if __name__ == "__main__":
    its = select()
    for x in its:
        print("%-22s %s %-6s gold=%-3s ref=%-3s last=%-3s swap=%s len=%d" % (
            x["id"], x["role"], x["type"], x["gold"], x["reference_label"], x["last_side"], x["swap"], len(x["text"])))
    print(len(its), "items;", sum(x["role"] == "W" for x in its), "W;", sum(x["swap"] for x in its), "swap")
