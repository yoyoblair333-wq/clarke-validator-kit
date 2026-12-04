#!/usr/bin/env python3
"""Fetch every transaction in data/raw/runs.jsonl once it is FINALIZED; keep a trimmed copy and
write one metrics row per transaction.

    python scripts/collect.py [--wait]

Writes data/raw/transactions.jsonl.gz (trimmed raw records, see receipts.trim) and
data/metrics.jsonl. Already-collected transactions are not fetched again. Read-only: no key.
Adapted from ../execution-benchmark/scripts/collect.py (one thread, no child transactions,
requests paced to <= 20 per minute).
"""
import argparse
import gzip
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import receipts as R  # noqa: E402

DATA = os.path.join(ROOT, "data")
STORE = os.path.join(DATA, "raw", "transactions.jsonl.gz")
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
    with gzip.GzipFile(tmp, "wb", mtime=0) as f:
        for h in sorted(store):
            f.write((json.dumps(store[h], separators=(",", ":"), sort_keys=True) + "\n").encode())
    os.replace(tmp, STORE)


def runs():
    return [r for r in (json.loads(x) for x in open(os.path.join(DATA, "raw", "runs.jsonl"))) if r.get("tx")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="re-fetch and re-trim every transaction")
    a = ap.parse_args()
    store = {} if a.refresh else load_store()
    rs = runs()
    pending = [r["tx"].lower() for r in rs if r["tx"].lower() not in store]
    while pending:
        left = []
        for h in pending:
            time.sleep(3)                     # <= 20 requests per minute
            t = R.rpc("eth_getTransactionByHash", [h])
            if t and t.get("status") in FINAL:
                store[h] = R.trim(t)
            else:
                left.append(h)
        save_store(store)
        pending = left
        print(len(store), "collected,", len(pending), "not final yet", flush=True)
        if not a.wait:
            break
        if pending:
            time.sleep(30)
    rows = [R.metrics(r, store[r["tx"].lower()]) for r in rs if r["tx"].lower() in store]
    for row, r in zip(rows, [r for r in rs if r["tx"].lower() in store]):
        for k in ("payload", "reps", "tampered", "arg_bytes", "method", "decided_wall_s"):
            if k in r:
                row[k] = r[k]
    with open(os.path.join(DATA, "metrics.jsonl"), "w") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True) + "\n")
    print(len(rows), "metrics rows")


if __name__ == "__main__":
    main()
