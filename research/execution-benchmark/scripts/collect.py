#!/usr/bin/env python3
"""
Fetch every benchmark transaction from studionet once it is FINALIZED (plus any child
transaction a message triggered), keep a trimmed copy and write one metrics row per transaction.

    python scripts/collect.py [--wait]

Writes data/transactions.jsonl.gz (trimmed raw records, see receipts.trim) and
data/metrics.jsonl. Already-collected finalized transactions are not fetched again. Read-only:
no key needed.
"""
import argparse
import gzip
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import receipts as R  # noqa: E402

DATA = os.path.join(ROOT, "data")
STORE = os.path.join(DATA, "transactions.jsonl.gz")
FINAL = ("FINALIZED", "CANCELED")


def load_store():
    out = {}
    if os.path.exists(STORE):
        with gzip.open(STORE, "rt") as f:
            for line in f:
                t = json.loads(line)
                out[t["hash"].lower()] = t
    return out


def save_store(store):
    tmp = STORE + ".tmp"
    with gzip.open(tmp, "wt") as f:
        for h in sorted(store):
            f.write(json.dumps(store[h], separators=(",", ":")) + "\n")
    os.replace(tmp, STORE)


def runs():
    out = []
    for line in open(os.path.join(DATA, "runs.jsonl")):
        r = json.loads(line)
        if r.get("tx"):
            out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--threads", type=int, default=4)        # shared 300 req/min: stay polite
    a = ap.parse_args()
    store = load_store()
    rs = runs()

    def fetch(h):
        h = h.lower()
        if h in store:
            return store[h]
        while True:
            t = R.rpc("eth_getTransactionByHash", [h])
            if t and t.get("status") in FINAL:
                return R.trim(t)
            if not a.wait:
                return None
            time.sleep(20)

    with ThreadPoolExecutor(max_workers=a.threads) as ex:
        got = list(ex.map(lambda r: fetch(r["tx"]), rs))
    for t in got:
        if t:
            store[t["hash"].lower()] = t
    kids = sorted({c.lower() for t in got if t for c in (t.get("triggered_transactions") or [])} - set(store))
    with ThreadPoolExecutor(max_workers=a.threads) as ex:
        for t in ex.map(fetch, kids):
            if t:
                store[t["hash"].lower()] = t
    save_store(store)

    rows = []
    for r, t in zip(rs, got):
        if not t:
            continue
        row = R.metrics(r, t)
        kid_rows = []
        for c in t.get("triggered_transactions") or []:
            k = store.get(c.lower())
            if k:
                kid_rows.append(R.metrics({"job": r["job"] + "#child", "cell": r["cell"] + "#child"}, k))
        row["children"] = [{k: kr[k] for k in ("tx", "status", "result_name", "charged", "primary_fee",
                                               "t_decided_s", "rounds", "seats", "idle_seats")} for kr in kid_rows]
        rows.append(row)
    with open(os.path.join(DATA, "metrics.jsonl"), "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    print(f"{len(rows)} finalized rows; {sum(1 for t in got if not t)} not final yet; {len(kids)} child txs")


if __name__ == "__main__":
    main()
