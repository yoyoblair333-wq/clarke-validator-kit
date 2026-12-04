#!/usr/bin/env python3
"""Look up, by hash, every transaction in data/runs.jsonl whose saved copy is missing, has no
consensus rounds, or is not final yet, and save it trimmed to data/tx/<hash>.json. Read-only (no
key); requests go through the same limiter and User-Agent as scripts/run.py. Run this, not
run.py, when a wait timed out: the transaction already exists and must not be sent twice.

    python scripts/collect.py [--rpm 20] [--all]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as R  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rpm", type=int, default=20)
    ap.add_argument("--all", action="store_true", help="re-fetch every transaction")
    a = ap.parse_args()
    R.LIMIT.per_min = min(a.rpm, 29)
    R.install_limiter()
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    c = create_client(chain=studionet)
    hashes = sorted({json.loads(x)["tx"] for x in open(R.RUNS) if json.loads(x).get("tx")})
    n = 0
    for h in hashes:
        p = os.path.join(R.TXDIR, h + ".json")
        if os.path.exists(p) and not a.all:
            try:
                t = json.load(open(p))
            except ValueError:          # empty or cut-off file (e.g. a restart mid-write)
                t = {}
            if t.get("rounds") and (t.get("lifecycle") or {}).get("state") in ("decided", "finalized") \
                    and t.get("result_name"):
                continue
        d = dict(R.retry(lambda: c.get_transaction(transaction_hash=h)))
        R.save_tx(h, d)
        n += 1
    print("fetched", n, "of", len(hashes), "requests", R.LIMIT.count)


if __name__ == "__main__":
    main()
