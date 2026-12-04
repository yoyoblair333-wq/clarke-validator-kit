#!/usr/bin/env python3
"""
Independent verifier for glmorph's headline numbers.

    python verify.py            exit 0 if every check passes; writes data/verify.json

Shares no code with glmorph/ or scripts/. It starts from the raw records only:

  seeds/seeds.json      the seed texts (what "original" means)
  data/runs.jsonl       which transaction hash belongs to which job
  data/tx/<hash>.json   the trimmed transaction as studionet returned it

and re-derives, with its own parsing:
  1. lineage: the on-chain calldata of every transaction (decoded here with a 25-line GenVM
     calldata decoder) carries exactly the texts whose SHA-256 the run log recorded, and every
     'original' / 'control' text is byte-identical to the seed;
  2. every decision label, from the accepted leader's returned value;
  3. flips per subject (relations and controls), flips per relation pooled over subjects, the
     transaction-level dissent table;
and compares each with data/summary.json. A relation item whose text equals the seed's is a
relation that did not apply to that seed (only possible inside a batch) and is excluded.
"""
import base64
import glob
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")


def h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ------------------------------------------------------------ GenVM calldata, decoded independently

def calldata(b):
    pos = [0]

    def uleb():
        out = shift = 0
        while True:
            x = b[pos[0]]
            pos[0] += 1
            out |= (x & 0x7F) << shift
            shift += 7
            if not x & 0x80:
                return out

    def take(n):
        s = b[pos[0]:pos[0] + n]
        pos[0] += n
        return s

    def val():
        code = uleb()
        t, n = code & 7, code >> 3
        if t == 0:
            return {0: None, 1: False, 2: True}.get(n) if n != 3 else "0x" + take(20).hex()
        if t == 1:
            return n
        if t == 2:
            return -n - 1
        if t == 3:
            return bytes(take(n))
        if t == 4:
            return take(n).decode("utf-8")
        if t == 5:
            return [val() for _ in range(n)]
        if t == 6:
            return {take(uleb()).decode("utf-8"): val() for _ in range(n)}
        raise ValueError("bad calldata type %d" % t)
    v = val()
    assert pos[0] == len(b), "trailing calldata"
    return v


def sent_texts(subject, args):
    if subject == "jury_judge":
        return [args[1]]
    if subject == "eq_bench":
        return [args[0]]
    return [x["description"] for x in json.loads(args[1])]


def labels(subject, tx, n):
    if (tx.get("lifecycle") or {}).get("outcome") != "accepted":
        return ["NO_CONSENSUS"] * n
    v = json.loads(tx["final_readable"])
    if subject == "jury_judge":
        return [v if v in ("yes", "no", "invalid") else "OTHER:%s" % str(v)[:40]]
    if subject == "eq_bench":
        return [str(v["days"]) if isinstance(v, dict) and isinstance(v.get("days"), int) else "OTHER:%s" % str(v)[:40]]
    return [str(x.get("x")) for x in v] if isinstance(v, list) and len(v) == n else ["OTHER"] * n


def disagrees(tx):
    return sum(1 for r in tx.get("rounds") or [] for s in r.get("validators") or [] if s.get("vote") == "disagree")


def main():
    seeds = json.load(open(os.path.join(ROOT, "seeds", "seeds.json")))["subjects"]
    summary = json.load(open(os.path.join(DATA, "summary.json")))
    recs = [json.loads(x) for x in open(os.path.join(DATA, "runs.jsonl")) if x.strip()]
    sent = {}
    for r in recs:
        if r["kind"] == "sent":
            sent[r["job"]] = r
    done = {r["job"]: r["hash"] for r in recs if r["kind"] == "decided"}
    txs = {os.path.basename(p)[:-5]: json.load(open(p)) for p in glob.glob(os.path.join(DATA, "tx", "*.json"))}
    checks, problems = [], []

    obs = []                                    # (subject, variant, seed, label, disagree_votes, tx)
    canceled_h = {r["hash"] for r in recs if r["kind"] == "canceled"}
    for job, hsh in sorted(done.items()):
        if job.endswith("|deploy") or hsh in canceled_h:
            continue
        subject, variant, key = job.split("|")
        tx = txs.get(hsh)
        if tx is None:
            problems.append("missing tx file for " + job)
            continue
        ss = seeds[subject]
        group = [s for s in ss if s["id"] == key] if not key.startswith("batch") else \
            ss[4 * int(key[5:]):4 * int(key[5:]) + 4]
        cd = calldata(base64.b64decode(tx["calldata_b64"]))
        texts = sent_texts(subject, cd["args"])
        if [h(t) for t in texts] != sent[job]["texts"]:
            problems.append("calldata texts differ from run log: " + job)
        if subject == "proposal_guard":
            acts = [x["actions"] for x in json.loads(cd["args"][1])]
            if acts != [s["actions"] for s in group]:
                problems.append("batch actions do not match seed order: " + job)
        if variant == "original" or variant.startswith("control"):
            if any(t != s["text"] for t, s in zip(texts, group)):
                problems.append("baseline text is not the seed text: " + job)
        labs = labels(subject, tx, len(group))
        for s, t, lab in zip(group, texts, labs):
            if variant not in ("original",) and not variant.startswith("control") and t == s["text"]:
                continue                            # relation did not apply to this seed
            obs.append((subject, variant, s["id"], lab, disagrees(tx), hsh, len(tx.get("rounds") or [])))
    checks.append(("calldata of every transaction matches the run log and seeds", not problems, problems[:5]))

    base = {(o[0], o[2]): o[3] for o in obs if o[1] == "original"}
    flips = {}
    for subject, variant, seed, lab, dis, _, _r in obs:
        if variant == "original" or (subject, seed) not in base:
            continue
        kind = "control" if variant.startswith("control") else "relation"
        f = lab != base[(subject, seed)]
        for key in ((subject, kind), ("ALL", kind), ("REL", variant if kind == "relation" else "control")):
            k, n = flips.get(key, (0, 0))
            flips[key] = (k + f, n + 1)

    ps = summary["per_subject"]
    for subject in seeds:
        for kind, field in (("relation", "relation_obs"), ("control", "control_obs")):
            mine = flips.get((subject, kind), (0, 0))
            theirs = (ps[subject][field]["k"], ps[subject][field]["n"])
            checks.append(("%s %s flips %d/%d" % (subject, kind, *mine), mine == theirs, theirs))
    for kind, field in (("relation", "relations_pooled"), ("control", "controls_pooled")):
        mine = flips.get(("ALL", kind), (0, 0))
        theirs = (summary[field]["k"], summary[field]["n"])
        checks.append(("pooled %s flips %d/%d" % (kind, *mine), mine == theirs, theirs))
    for rel, v in summary["pooled_by_relation"].items():
        mine = flips.get(("REL", rel), (0, 0))
        theirs = (v["flips"]["k"], v["flips"]["n"])
        checks.append(("relation %s flips %d/%d" % (rel, *mine), mine == theirs, theirs))
    # baseline majority: the label two of a seed's three baseline runs gave
    runs = {}
    for subject, variant, seed, lab, dis, hsh, nr in obs:
        if variant == "original" or variant.startswith("control"):
            b = runs.setdefault((subject, seed), {"labels": [], "busy": False})
            b["labels"].append(lab)
            b["busy"] |= dis > 0 or nr > 1
    maj, contested = {}, {}
    for k, b in runs.items():
        top = max(set(b["labels"]), key=b["labels"].count)
        maj[k] = top if b["labels"].count(top) >= 2 else None
        contested[k] = len(set(b["labels"])) > 1 or b["busy"]
    rel = [o for o in obs if o[1] != "original" and not o[1].startswith("control") and maj.get((o[0], o[2]))]
    fm = [o for o in rel if o[3] != maj[(o[0], o[2])]]
    for name, mine, key in (
            ("relations vs baseline majority", (len(fm), len(rel)), "relations_pooled_vs_majority"),
            ("relations on calm seeds vs majority", (sum(1 for o in fm if not contested[(o[0], o[2])]),
                                                     sum(1 for o in rel if not contested[(o[0], o[2])])),
             "relations_on_calm_seeds_vs_majority"),
            ("relations on contested seeds vs majority", (sum(1 for o in fm if contested[(o[0], o[2])]),
                                                          sum(1 for o in rel if contested[(o[0], o[2])])),
             "relations_on_contested_seeds_vs_majority")):
        theirs = (summary[key]["k"], summary[key]["n"])
        checks.append(("%s %d/%d" % (name, *mine), mine == theirs, theirs))
    per_tx = {}
    for o in rel:
        d = per_tx.setdefault(o[5], [False, o[4] > 0])
        d[0] |= o in fm
    mine = [sum(1 for f, d in per_tx.values() if f and d), sum(1 for f, d in per_tx.values() if f and not d),
            sum(1 for f, d in per_tx.values() if not f and d), sum(1 for f, d in per_tx.values() if not f and not d)]
    t = summary["tx_level_dissent"]["per_transaction"]
    theirs = [t["flip_with_disagree"], t["flip_without"], t["noflip_with_disagree"], t["noflip_without"]]
    checks.append(("per-transaction flip x dissent table %s" % mine, mine == theirs, theirs))

    n_tx = len({o[5] for o in obs})
    canceled = {r["hash"] for r in recs if r["kind"] == "canceled"}
    checks.append(("call transactions with a consensus outcome %d" % n_tx, n_tx == summary["call_transactions_scored"],
                   summary["call_transactions_scored"]))
    n_sent = len({r["hash"] for r in recs if r["kind"] == "sent"})
    n_dep = len({r["hash"] for r in recs if r["kind"] == "sent" and r["job"].endswith("|deploy")})
    checks.append(("transactions sent %d = %d deploys + %d scored calls + %d canceled by Studio" % (n_sent, n_dep, n_tx, len(canceled)),
                   n_sent == n_dep + n_tx + len(canceled) and n_sent == summary["transactions_sent"] and n_sent <= 100,
                   summary["transactions_sent"]))

    ok = all(c[1] for c in checks)
    out = {"result": "PASS" if ok else "FAIL",
           "checks": [{"check": c[0], "pass": c[1], "summary_value": c[2]} for c in checks]}
    json.dump(out, open(os.path.join(DATA, "verify.json"), "w"), indent=1, sort_keys=True)
    for c in checks:
        print("%s  %s" % ("PASS" if c[1] else "FAIL", c[0]))
    print(out["result"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
