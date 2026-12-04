"""Draw a random sample of finalized studionet transactions, independent of the address graph.

Studio's eth_getBlockByNumber(n) returns the transactions whose accepted timestamp
(timestamp_awaiting_finalization) is exactly second n (backend/database_handler/transactions_processor.py,
get_transactions_for_block). Picking seconds uniformly at random and keeping every transaction found
therefore gives each accepted transaction the same chance of selection. Each call takes ~1-5 s on the
public endpoint, so the sampler runs few workers and stops at a time budget.

Usage: python sample_blocks.py --days 60 --calls 1800 --workers 6 --seed 7
Writes RAW_DIR/block_hits.json: [[second, [tx hashes]], ...] and RAW_DIR/block_txs.jsonl.gz (trimmed records).
"""
import argparse
import gzip
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor

from collect import RAW_DIR, rpc, trim


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--calls", type=int, default=1800)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--end", type=int, default=None, help="unix second the window ends at (default: now)")
    a = ap.parse_args()
    end = a.end or int(time.time())
    rng = random.Random(a.seed)
    secs = [rng.randint(end - a.days * 86400, end) for _ in range(a.calls)]
    os.makedirs(RAW_DIR, exist_ok=True)

    def probe(s):
        res, err = rpc("eth_getBlockByNumber", [hex(s), False], tries=3, timeout=120)
        return s, (res or {}).get("transactions") if res else None

    with ThreadPoolExecutor(a.workers) as ex:
        probes = list(ex.map(probe, secs))
    hits = [(s, t) for s, t in probes if t]
    failed = sum(1 for _, t in probes if t is None)
    meta = {"window_end": end, "days": a.days, "calls": a.calls, "failed_calls": failed, "seed": a.seed,
            "seconds_with_tx": len(hits), "hits": hits}
    json.dump(meta, open(os.path.join(RAW_DIR, "block_hits.json"), "w"))

    hashes = [h for _, t in hits for h in t]

    def fetch(h):
        # eth_getTransactionByHash omits the contract snapshot; gen_getStudioTransactionByHash(full=True)
        # includes it but drops created_at (the datetime GenVM saw). Merge the two.
        res, err = rpc("eth_getTransactionByHash", [h])
        full, err2 = rpc("gen_getStudioTransactionByHash", [h, True])
        if res and full:
            res["contract_snapshot"] = full.get("contract_snapshot")
        return res

    with ThreadPoolExecutor(a.workers) as ex, gzip.open(os.path.join(RAW_DIR, "block_txs.jsonl.gz"), "wt") as f:
        for tx in ex.map(fetch, hashes):
            if tx:
                t = trim(tx)
                t["code_b64"] = (tx.get("data") or {}).get("contract_code")
                f.write(json.dumps(t) + "\n")
    print(f"calls {a.calls} failed {failed} seconds-with-tx {len(hits)} txs {len(hashes)}")


if __name__ == "__main__":
    main()
