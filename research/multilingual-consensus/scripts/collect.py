#!/usr/bin/env python3
"""Re-fetch, once each, every transaction in data/runs.jsonl whose saved copy is missing, has no
consensus rounds, or is not finalized yet. Read-only (no key); requests go through the same
limiter and User-Agent as scripts/run.py.

    python scripts/collect.py [--rpm 30]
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
    ap.add_argument("--rpm", type=int, default=30)
    ap.add_argument("--all", action="store_true", help="re-fetch every transaction")
    a = ap.parse_args()
    R.LIMIT.per_min = a.rpm
    R.install_limiter()
    from genlayer_py import create_client
    from genlayer_py.chains import studionet
    c = create_client(chain=studionet)
    runs = [json.loads(x) for x in open(R.RUNS)]
    n = 0
    for r in runs:
        if not r.get("tx"):
            continue
        p = os.path.join(R.TXDIR, r["tx"] + ".json")
        if os.path.exists(p) and not a.all:
            t = json.load(open(p))
            raw_kept = all(x.get("result_b64") for rd in t.get("rounds") or [] for x in rd.get("leader") or [])
            if t.get("rounds") and raw_kept and (t.get("lifecycle") or {}).get("state") == "finalized":
                continue
        d = dict(R.retry(lambda: c.get_transaction(transaction_hash=r["tx"])))
        R.save_tx(r["tx"], d)
        n += 1
    print("re-fetched", n, "requests", R.LIMIT.count)


if __name__ == "__main__":
    main()
