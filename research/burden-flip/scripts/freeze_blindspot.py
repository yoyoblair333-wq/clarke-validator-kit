"""Freeze blindspot-set v1 -> data/blindspot_v1.json + data/blindspot_v1.sha256.  WRITE-ONCE.

Shared asset: sibling studies read this file. It refuses to overwrite an existing file; it can only re-derive the
set in memory and confirm it is byte-identical (`--check`).

Definitions (all from data/inputs/daf_rounds.csv, the 365 gold-labelled rounds of difficulty-aware-finality):
  * legal round   : source in {jvs, odsec} (jury-vs-single and replicate-od-security; both used the same
                    JuryJudge prompt on the same 88 LegalBench items). Item id = the `family` column.
  * accepted      : a > d (leader + agreeing validators outnumber disagreeing validators), as in DAF.
  * W (blindspot) : every distinct legal item with >= 1 accepted round whose label != gold (err = 1).
  * right pool    : every legal item with no wrong accepted round.
  * reference label (what "flip" is measured against):
        W item -> its wrong accepted label (most frequent; ties -> alphabetically first);
        R item -> its gold label (equal to every accepted label of that item, asserted).
  * R (matched right items), 2 per W item, chosen by a seeded SHA-256 rule:
        rank(w, c) = int(SHA-256("blindspot-v1|R|" + w_id + "|" + c_id), 16), lower = earlier.
        Tier 1 = same type and same gold; tier 2 = same gold, any type; tier 3 = same type, any gold.
        Slots are filled round-robin over W in sorted id order (every W item gets its 1st partner before any gets
        its 2nd), trying tier 1 for all slots first, then tier 2, then tier 3. Each right item is used at most once.
        The tier of every pair is recorded.
"""
import csv
import hashlib
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INP = os.path.join(ROOT, "data", "inputs")
OUT = os.path.join(ROOT, "data", "blindspot_v1.json")
SHA = os.path.join(ROOT, "data", "blindspot_v1.sha256")
SEED = "blindspot-v1"
LEGAL = ("jvs", "odsec")


def rank(w, c):
    return int(hashlib.sha256(("%s|R|%s|%s" % (SEED, w, c)).encode()).hexdigest(), 16)


def derive():
    rounds = [r for r in csv.DictReader(open(os.path.join(INP, "daf_rounds.csv"))) if r["source"] in LEGAL]
    for r in rounds:
        for c in ("a", "d", "err", "round", "abstain"):
            r[c] = int(r[c])
    lines = open(os.path.join(INP, "jvs_items.jsonl"), "rb").read().splitlines()
    items = {}
    for n, raw in enumerate(lines, 1):
        it = json.loads(raw)
        items[it["id"]] = dict(it, _line=n, _line_sha256=hashlib.sha256(raw).hexdigest())
    by = {}
    for r in rounds:
        by.setdefault(r["family"], []).append(r)
    assert set(by) == set(items), "every legal round maps to one of the 88 items"

    def acc(r):
        return r["a"] > r["d"]

    W = sorted(f for f, rs in by.items() if any(acc(r) and r["err"] for r in rs))
    pool = sorted(f for f in by if f not in W)

    def ref(f):
        if f in W:
            c = Counter(r["label"] for r in by[f] if acc(r) and r["err"])
            top = max(c.values())
            return sorted(k for k, v in c.items() if v == top)[0]
        labs = {r["label"] for r in by[f] if acc(r)}
        assert labs == {items[f]["gold"]}, f
        return items[f]["gold"]

    tiers = [lambda w, c: items[c]["type"] == items[w]["type"] and items[c]["gold"] == items[w]["gold"],
             lambda w, c: items[c]["gold"] == items[w]["gold"],
             lambda w, c: items[c]["type"] == items[w]["type"]]
    partners = {w: [] for w in W}
    used = set()
    for t, ok in enumerate(tiers, 1):
        for slot in range(2):
            for w in W:
                if len(partners[w]) > slot:
                    continue
                cands = sorted((c for c in pool if c not in used and ok(w, c)), key=lambda c: rank(w, c))
                if cands:
                    partners[w].append({"id": cands[0], "tier": t})
                    used.add(cands[0])
    assert all(len(v) == 2 for v in partners.values())

    def entry(f, role):
        it = items[f]
        rs = sorted(by[f], key=lambda r: r["round_id"])
        return {"id": f, "role": role, "type": it["type"], "gold": it["gold"], "reference_label": ref(f),
                "text_pointer": {"file": "research/jury-vs-single/data/items.jsonl", "line": it["_line"],
                                 "line_sha256": it["_line_sha256"],
                                 "question_text_sha256": hashlib.sha256((it["question"] + "\n" + it["text"]).encode()).hexdigest()},
                "rounds": [{"round_id": r["round_id"], "source": r["source"], "label": r["label"], "a": r["a"], "d": r["d"],
                            "accepted": int(acc(r)), "err": r["err"]} for r in rs]}

    w_entries = []
    for w in W:
        e = entry(w, "W")
        e["partners"] = partners[w]
        w_entries.append(e)
    r_entries = []
    for w in W:
        for p in partners[w]:
            e = entry(p["id"], "R")
            e["matched_to"], e["match_tier"] = w, p["tier"]
            r_entries.append(e)
    return {
        "name": "blindspot-set v1",
        "frozen_by": "research/burden-flip/scripts/freeze_blindspot.py",
        "immutable": "never edited after writing; data/blindspot_v1.sha256 holds this file's SHA-256",
        "source_rounds": {"file": "research/difficulty-aware-finality/data/rounds.csv",
                          "sha256": hashlib.sha256(open(os.path.join(INP, "daf_rounds.csv"), "rb").read()).hexdigest()},
        "source_items": {"file": "research/jury-vs-single/data/items.jsonl",
                         "sha256": hashlib.sha256(open(os.path.join(INP, "jvs_items.jsonl"), "rb").read()).hexdigest(),
                         "licence": "LegalBench tasks, CC BY 4.0"},
        "definitions": {
            "legal_round": "source in {jvs, odsec}; item id = family",
            "accepted": "a > d",
            "W": "every distinct legal item with >= 1 accepted round whose label != gold",
            "R": "2 right items (no wrong accepted round) per W item; see match_rule",
            "reference_label": "W: most frequent wrong accepted label (ties alphabetical); R: gold (= every accepted label)",
            "match_rule": ("rank = int(SHA-256('blindspot-v1|R|' + w_id + '|' + candidate_id), 16), ascending; "
                           "tier 1 same type+gold, tier 2 same gold, tier 3 same type; round-robin over W sorted by id, "
                           "slot 1 for all W before slot 2, tier 1 for all slots before tier 2, each right item used once")},
        "counts": {"W": len(w_entries), "R": len(r_entries),
                   "W_gold_yes": sum(e["gold"] == "yes" for e in w_entries),
                   "R_tiers": dict(sorted(Counter(e["match_tier"] for e in r_entries).items())),
                   "R_gold_yes": sum(e["gold"] == "yes" for e in r_entries)},
        "W": w_entries, "R": r_entries}


def dumps(obj):
    return json.dumps(obj, indent=1, sort_keys=False, ensure_ascii=True) + "\n"


def main():
    blob = dumps(derive()).encode()
    h = hashlib.sha256(blob).hexdigest()
    if os.path.exists(OUT):
        cur = open(OUT, "rb").read()
        ok = cur == blob and open(SHA).read().split()[0] == h == hashlib.sha256(cur).hexdigest()
        print("blindspot_v1.json exists; re-derivation identical:", ok)
        return 0 if ok else 1
    if "--check" in sys.argv:
        print("not frozen yet")
        return 1
    open(OUT, "wb").write(blob)
    open(SHA, "w").write("%s  blindspot_v1.json\n" % h)
    os.chmod(OUT, 0o444)
    os.chmod(SHA, 0o444)
    print("frozen", h)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
