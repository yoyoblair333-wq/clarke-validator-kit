#!/usr/bin/env python3
"""
Fetch every benchmark transaction back from studionet once it is final, keep a trimmed copy
(data/tx/<hash>.json) and write one row per seat per round (data/seats.jsonl) plus one row per
transaction (data/txs.jsonl).

    python scripts/collect.py [--wait]

Read-only: no key needed. Polls are paced (a few threads, sleeps between retries, exponential
back-off on JSON-RPC -32029) to stay well under studionet's shared 300 requests a minute.

Receipt parsing follows research/equivalence-benchmark/scripts/collect.py (result decoding) and
research/ai-monoculture (model attribution from the LLM token bill). For every seat the model
that actually answered is read from execution_stats.llm.tokens, whose keys are
"node-<address>/<model>". That matters on studionet because a validator whose own provider fails
borrows another validator's (ai-monoculture, section 1); the configured primary model is kept
next to it.
"""
import argparse
import base64
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from jury.receipts import slim, seats_of, tx_row  # noqa: E402

DATA = os.path.join(ROOT, "data")
TXDIR = os.path.join(DATA, "tx")


def main():
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(TXDIR, exist_ok=True)
    c = create_client(chain=studionet)
    runs = [r for r in (json.loads(x) for x in open(os.path.join(DATA, "runs.jsonl"))) if r.get("tx")]
    items = {i["id"]: i for i in (json.loads(x) for x in open(os.path.join(DATA, "items.jsonl")))}

    def fetch(run):
        path = os.path.join(TXDIR, run["tx"] + ".json")
        if os.path.exists(path):
            return json.load(open(path))
        back = 5
        while True:
            try:
                d = dict(c.get_transaction(transaction_hash=run["tx"]))
                back = 5
            except Exception as e:
                print("fetch", run["tx"][:12], str(e)[:80], file=sys.stderr)
                time.sleep(back)
                back = min(back * 2, 120) if "-32029" in str(e) else 5
                continue
            if (d.get("lifecycle") or {}).get("state") == "finalized":
                t = slim(d)
                with open(path, "w") as f:
                    json.dump(t, f, indent=1)
                return t
            if not a.wait:
                return None
            time.sleep(20)

    with ThreadPoolExecutor(max_workers=a.threads) as ex:
        got = list(ex.map(fetch, runs))
    seats, txs, pending = [], [], 0
    for run, t in zip(runs, got):
        if t is None:
            pending += 1
            continue
        it = items.get(run["item"])
        txs.append(tx_row(run, t, it))
        seats += seats_of(run, t, it)
    with open(os.path.join(DATA, "txs.jsonl"), "w") as f:
        for r in txs:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(DATA, "seats.jsonl"), "w") as f:
        for r in seats:
            f.write(json.dumps(r) + "\n")
    print(f"{len(txs)} finalized transactions, {len(seats)} seat rows; {pending} not final yet")


if __name__ == "__main__":
    main()
