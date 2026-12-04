#!/usr/bin/env python3
"""Step 1: read the determinism-replay crawl of studionet and write the two private inputs of this study.

    $RAW_DIR (default /tmp/determinism-raw)   <- written by ../../determinism-replay/scripts/collect.py
                                                 and sample_blocks.py (the studionet crawl)
    $WEBDEPS_RAW (default /tmp/webdeps-raw)
        corpus.json.gz     {code_sha: source}   every distinct contract source (5,219)
        txs.jsonl.gz       one slim record per transaction (no pre-state, no result bytes)

Both stay outside the repository: they hold contract addresses and source code. Only aggregates
leave this machine (see analyze.py).

Usage: python scripts/build_corpus.py
"""
import base64
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "determinism-replay", "scripts"))
from replay import RAW_DIR, iter_raw, code_of  # noqa: E402

import hashlib  # noqa: E402

from genlayer_py.abi import calldata  # noqa: E402

OUT = os.environ.get("WEBDEPS_RAW", "/tmp/webdeps-raw")


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def eq_summary(eq):
    """[(code, short text)] for each recorded non-deterministic block output, in order."""
    out = []
    for k in sorted((eq or {}), key=lambda x: int(x) if str(x).isdigit() else 0):
        try:
            b = base64.b64decode(eq[k])
        except Exception:
            out.append([9, ""])
            continue
        code = b[0] if b else 9
        if code == 0:
            try:     # the block's return value, as text, for the soft-failure markers in observe.py
                txt = str(calldata.decode(b[1:]))[:400]
            except Exception:
                txt = ""
        else:
            txt = b[1:400].decode("utf-8", "replace")
        out.append([code, txt])
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    corpus = {}
    sd = os.path.join(RAW_DIR, "sources")
    for f in sorted(os.listdir(sd)):
        src = open(os.path.join(sd, f), errors="replace").read()
        corpus[sha(src)] = src
    seen = {}
    n = 0
    for origin, t in iter_raw():
        n += 1
        c = code_of(t)
        k = None
        if c is not None:
            k = hashlib.sha256(c.encode()).hexdigest()[:16]
            corpus.setdefault(k, c)
        h = t["hash"]
        if h in seen:
            seen[h]["origins"] = sorted(set(seen[h]["origins"]) | {origin})
            if k and not seen[h]["code_sha"]:
                seen[h]["code_sha"] = k
            continue
        L = t.get("leader") or {}
        seen[h] = {
            "hash": h, "type": t.get("type"), "status": t.get("status"), "to": t.get("to"), "from": t.get("from"),
            "created_at": t.get("created_at"), "leader_only": t.get("leader_only"), "appealed": t.get("appealed"),
            "triggered_by": bool(t.get("triggered_by")), "exec_result": t.get("exec_result"),
            "calldata": t.get("calldata"), "code_sha": k, "origins": [origin],
            "leader_exec": L.get("execution_result"), "leader_nondet_disagree": L.get("nondet_disagree"),
            "leader_result_code": (base64.b64decode(L["result"])[:1].hex() if L.get("result") else None),
            "eq": eq_summary(L.get("eq_outputs")),
            "leader_error": list(t.get("leader_error") or [None, ""]),
            "validators": [[v.get("vote"), v.get("nondet_disagree"), v.get("execution_result")]
                           for v in (t.get("validators") or [])],
            "rounds": t.get("rounds"),
        }
        if n % 10000 == 0:
            print(f"  {n} records", flush=True)
    with gzip.open(os.path.join(OUT, "corpus.json.gz"), "wt") as f:
        json.dump(corpus, f)
    with gzip.open(os.path.join(OUT, "txs.jsonl.gz"), "wt") as f:
        for r in seen.values():
            f.write(json.dumps(r) + "\n")
    graph = json.load(open(os.path.join(RAW_DIR, "graph.json")))
    json.dump({"contract_code": graph.get("contract_code", {})}, open(os.path.join(OUT, "contracts.json"), "w"))
    print(f"corpus {len(corpus)} sources, {len(seen)} transactions -> {OUT}")


if __name__ == "__main__":
    main()
