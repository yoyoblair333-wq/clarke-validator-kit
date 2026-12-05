"""Responsible-disclosure split. Inputs tied to the two behaviours reported privately to the GenLayer team
are moved out of data/ into private/ (gitignored); the public files keep counts only.

    python -m cdfuzz.redact          idempotent; run after cdfuzz.run (reproduce.py --full does it)

Rules:
  * C2: every input on which any decoder gave no answer within its time limit ('T') leaves
    data/c2/{inputs.jsonl.gz, matrix.jsonl.gz, disagreements.jsonl}; private/c2_withheld.jsonl keeps them.
  * K1: such rows keep their place in data/controls/k1_corpus_decode.jsonl with the bytes removed and
    the code 'T' replaced by 'W' (withheld).
  * Live: probe records named in private/withheld_probe_names.json (if present) move to
    private/live_withheld.json.
  * data/withheld.json holds the counts that verify.py and the README use.
"""
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
PRIV = os.path.join(ROOT, "private")


def rj(p):
    op = gzip.open if p.endswith(".gz") else open
    with op(p, "rt") as f:
        return [json.loads(x) for x in f]


def wj(p, rows):
    if p.endswith(".gz"):
        with open(p, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
            for r in rows:
                f.write((json.dumps(r, sort_keys=True) + "\n").encode())
    else:
        with open(p, "w") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")


def append_private(name, rows):
    p = os.path.join(PRIV, name)
    old = {json.dumps(r, sort_keys=True) for r in rj(p)} if os.path.exists(p) else set()
    with open(p, "a") as f:
        for r in rows:
            s = json.dumps(r, sort_keys=True)
            if s not in old:
                f.write(s + "\n")


def main():
    os.makedirs(PRIV, exist_ok=True)
    wpath = os.path.join(DATA, "withheld.json")
    counts = json.load(open(wpath)) if os.path.exists(wpath) else {"c2_inputs": 0, "c2_by_decoder": {}, "k1_rows": 0,
                                                                     "live_probes": 0}
    # C2
    m = rj(os.path.join(DATA, "c2", "matrix.jsonl.gz"))
    bad = {r["id"] for r in m if "T" in r["c"]}
    if bad:
        from cdfuzz.pins import DECODERS
        inputs = rj(os.path.join(DATA, "c2", "inputs.jsonl.gz"))
        dis = rj(os.path.join(DATA, "c2", "disagreements.jsonl"))
        append_private("c2_withheld.jsonl", [dict(x, matrix=next(r for r in m if r["id"] == x["id"]))
                                             for x in inputs if x["id"] in bad])
        append_private("c2_withheld_disagreements.jsonl", [d for d in dis if d["id"] in bad])
        for r in m:
            if r["id"] in bad:
                for i, c in enumerate(r["c"]):
                    if c == "T":
                        counts["c2_by_decoder"][DECODERS[i]] = counts["c2_by_decoder"].get(DECODERS[i], 0) + 1
        counts["c2_inputs"] += len(bad)
        counts["c2_mutants"] = counts.get("c2_mutants", 0) + sum(1 for x in inputs if x["id"] in bad and x["family"] == "M_mutant")
        wj(os.path.join(DATA, "c2", "inputs.jsonl.gz"), [x for x in inputs if x["id"] not in bad])
        wj(os.path.join(DATA, "c2", "matrix.jsonl.gz"), [r for r in m if r["id"] not in bad])
        wj(os.path.join(DATA, "c2", "disagreements.jsonl"), [d for d in dis if d["id"] not in bad])
    # K1
    kp = os.path.join(DATA, "controls", "k1_corpus_decode.jsonl")
    k1 = rj(kp)
    hits = [r for r in k1 if "T" in r["c"]]
    if hits:
        append_private("k1_withheld.jsonl", hits)
        for r in hits:
            r["c"] = r["c"].replace("T", "W")
            r["h"] = "withheld"
            r["file"] = "withheld"
        counts["k1_rows"] += len(hits)
        wj(kp, k1)
    # live
    lp = os.path.join(DATA, "live", "run.json")
    if os.path.exists(lp):
        L = json.load(open(lp))
        names_p = os.path.join(PRIV, "withheld_probe_names.json")
        names = json.load(open(names_p)) if os.path.exists(names_p) else []
        moved = {k: L["probes"].pop(k) for k in names if k in L["probes"]}
        if moved:
            pp = os.path.join(PRIV, "live_withheld.json")
            old = json.load(open(pp)) if os.path.exists(pp) else {}
            old.update(moved)
            json.dump(old, open(pp, "w"), indent=1, sort_keys=True)
            json.dump(L, open(lp, "w"), indent=1, sort_keys=True)
        pp = os.path.join(PRIV, "live_withheld.json")
        if os.path.exists(pp):
            counts["live_probes"] = len(json.load(open(pp)))
    # counts are recomputed from private/ when it exists (deduplicated), so reruns never double-count
    if os.path.exists(os.path.join(PRIV, "c2_withheld.jsonl")):
        from cdfuzz.pins import DECODERS
        priv = rj(os.path.join(PRIV, "c2_withheld.jsonl"))
        counts["c2_inputs"] = len(priv)
        counts["c2_mutants"] = sum(1 for x in priv if x["family"] == "M_mutant")
        byd = {}
        for x in priv:
            for i, c in enumerate(x["matrix"]["c"]):
                if c == "T":
                    byd[DECODERS[i]] = byd.get(DECODERS[i], 0) + 1
        counts["c2_by_decoder"] = byd
    if os.path.exists(os.path.join(PRIV, "k1_withheld.jsonl")):
        counts["k1_rows"] = len(rj(os.path.join(PRIV, "k1_withheld.jsonl")))
    json.dump(counts, open(wpath, "w"), indent=1, sort_keys=True)
    print("withheld:", json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    main()
