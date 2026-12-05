"""The calibration corpus: every kit studionet verdict that has at least one re-adjudication of
the same question, read from the other kit folders (read-only; nothing there is changed).

A "verdict" is one transaction. Its group is the underlying question; other members of the group
are the same question decided again: a plain repeat, a translation (multilingual-consensus), a
swapped party order or a presentation-only change (judge-bias-replication), or a
meaning-preserving rewrite (glmorph). Each corpus's value is canonicalised so that equal
decisions compare equal. Transactions that did not reach MAJORITY_AGREE get the value
"<UNDETERMINED>": no verdict stood.

Standard library only."""
import csv
import glob
import json
import os

from .receipts import signals

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
UNDET = "<UNDETERMINED>"

SOURCES = {
    "multilingual-consensus": "research/multilingual-consensus",
    "judge-bias-replication": "research/judge-bias-replication",
    "jury-vs-single": "research/jury-vs-single",
    "glmorph": "tools/glmorph",
    "prediction-market-resolution": "research/prediction-market-resolution",
}


def _jsonl(p):
    with open(p) as f:
        return [json.loads(x) for x in f if x.strip()]


def _leader_value(tx):
    rs = tx.get("rounds") or []
    if not rs:
        return None
    ld = (rs[-1].get("leader") or [{}])[0]
    res = ld.get("result") or {}
    return res.get("value") if res.get("status") == "return" else None


def _loads(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def _canon_glmorph(v):
    v = _loads(v)
    if isinstance(v, list):
        return "|".join(str(x.get("v")) if isinstance(x, dict) else str(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, sort_keys=True)
    return str(v).strip().lower()


def input_files():
    """Every corpus file this module reads, relative to the kit root (for MANIFEST.json)."""
    out = []
    for d in SOURCES.values():
        out += sorted(os.path.relpath(p, KIT) for p in glob.glob(os.path.join(KIT, d, "data", "tx", "*.json")))
        for extra in ("runs.jsonl", "results.csv"):
            p = os.path.join(KIT, d, "data", extra)
            if os.path.exists(p):
                out.append(os.path.relpath(p, KIT))
    return out


def _txs(d):
    out = {}
    for p in glob.glob(os.path.join(KIT, d, "data", "tx", "*.json")):
        with open(p) as f:
            tx = json.load(f)
        out[tx["hash"].lower()] = tx
    return out


def load():
    """-> list of verdict dicts: corpus, hash, group, value, and the receipt signals."""
    rows = []

    def add(corpus, tx, group, value):
        """value None = the transaction produced no verdict (input rejected or VM error): skipped."""
        s = signals(tx)
        if value is None and not s["undetermined"]:
            return
        if s["undetermined"]:
            value = UNDET
        rows.append(dict(corpus=corpus, hash=tx["hash"].lower(), group=group, value=str(value), **s))

    # multilingual-consensus: question = case (all languages and modes)
    d = SOURCES["multilingual-consensus"]
    txs = _txs(d)
    for r in {x["tx"].lower(): x for x in _jsonl(os.path.join(KIT, d, "data", "runs.jsonl")) if x.get("tx")}.values():
        tx = txs.get(r["tx"].lower())
        if tx:
            v = _loads(_leader_value(tx))
            add("multilingual-consensus", tx, "ml:" + r["case"], v.get("outcome") if isinstance(v, dict) else None)

    # judge-bias-replication: question = case; value = the PARTY chosen (positions mapped back)
    d = SOURCES["judge-bias-replication"]
    txs = _txs(d)
    for r in {x["tx"].lower(): x for x in _jsonl(os.path.join(KIT, d, "data", "runs.jsonl")) if x.get("tx")}.values():
        tx = txs.get(r["tx"].lower())
        if tx:
            v = _loads(_leader_value(tx))
            w = v.get("winner") if isinstance(v, dict) else None
            add("judge-bias-replication", tx, "jbr:" + r["case"], r["party_at"].get(w) if w else None)

    # jury-vs-single: question = item (jury and single-model arms, pilots included)
    d = SOURCES["jury-vs-single"]
    txs = _txs(d)
    for r in {x["tx"].lower(): x for x in _jsonl(os.path.join(KIT, d, "data", "runs.jsonl")) if x.get("tx")}.values():
        tx = txs.get(r["tx"].lower())
        if tx:
            v = _leader_value(tx)
            add("jury-vs-single", tx, "jury:" + r["item"], str(v).strip().lower() if v is not None else None)

    # glmorph: question = (subject, seed); jury_judge seeds are jury-vs-single items, so they share a group
    d = SOURCES["glmorph"]
    txs = _txs(d)
    for r in {x["hash"].lower(): x for x in _jsonl(os.path.join(KIT, d, "data", "runs.jsonl"))
              if x.get("kind") == "sent" and x.get("hash")}.values():
        parts = r["job"].split("|")
        tx = txs.get(r["hash"].lower())
        if tx and len(parts) == 3 and parts[1] != "deploy":
            g = ("jury:" + parts[2]) if parts[0] == "jury_judge" else ("gm:%s:%s" % (parts[0], parts[2]))
            ok = tx.get("final_status") == "return"
            add("glmorph", tx, g, _canon_glmorph(tx.get("final_readable")) if ok else None)

    # prediction-market-resolution: question = qid; value = the study's decoded label
    d = SOURCES["prediction-market-resolution"]
    txs = _txs(d)
    with open(os.path.join(KIT, d, "data", "results.csv")) as f:
        for r in csv.DictReader(f):
            tx = txs.get(r["tx"].lower())
            if tx:
                add("prediction-market-resolution", tx, "pm:" + r["qid"], r["final"] or None)

    sizes = {}
    for r in rows:
        sizes[r["group"]] = sizes.get(r["group"], 0) + 1
    return sorted([dict(r, group_size=sizes[r["group"]]) for r in rows if sizes[r["group"]] >= 2],
                  key=lambda r: (r["group"], r["hash"]))


def overturn_label(rows):
    """For each verdict: n_others, n_disagreeing others, and q = share of the other decisions of the
    same question that differ from it (the chance that one fresh re-adjudication overturns it)."""
    by = {}
    for r in rows:
        by.setdefault(r["group"], []).append(r)
    out = []
    for r in rows:
        others = [o for o in by[r["group"]] if o["hash"] != r["hash"]]
        k = sum(1 for o in others if o["value"] != r["value"])
        out.append(dict(r, n_others=len(others), n_flip=k, q=k / len(others)))
    return out
