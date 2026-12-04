#!/usr/bin/env python3
"""Check the receipts against the money that actually left each lane account.

    python scripts/verify_balances.py      # writes data/balance_check.json

Each lane account was funded by the studionet faucet twice (pilot start + main run start,
10^21 base units each) and used for nothing else. If the receipts are complete, then

    balance = 2 x 10^21 - sum(charged of its transactions) + sum(refunds of the child
              transactions its messages created)

must hold to the base unit. Point-in-time: valid only while the throw-away accounts are unused
after the run (they are). Read-only: no key needed.
"""
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import receipts as R  # noqa: E402

DATA = os.path.join(ROOT, "data")
FUNDED = 2 * 10 ** 21


def main():
    dep = json.load(open(os.path.join(DATA, "deployments.json")))
    met = [json.loads(x) for x in open(os.path.join(DATA, "metrics.jsonl"))]
    store = {}
    import gzip
    with gzip.open(os.path.join(DATA, "transactions.jsonl.gz"), "rt") as f:
        for line in f:
            t = json.loads(line)
            store[t["hash"].lower()] = t
    out = {"checked_at": datetime.now(timezone.utc).isoformat(), "funded_per_lane": FUNDED, "lanes": {}}
    for role, d in sorted(dep.items()):
        lane = role.split("-", 1)[1]
        rows = [m for m in met if m["lane"] == lane]
        charged = sum(m["charged"] for m in rows)
        child_refunds = 0
        for m in rows:
            for k in m.get("children") or []:
                fa = store[k["tx"].lower()]["fee_accounting"]
                child_refunds += int(fa["total_refunded"])
        bal = int(R.rpc("eth_getBalance", [d["sender"], "latest"]), 16)
        out["lanes"][lane] = {
            "account": d["sender"], "transactions": len(rows),
            "messages": sum(len(m.get("children") or []) for m in rows),
            "balance": str(bal), "sum_charged": str(charged), "child_refunds": str(child_refunds),
            "residual_receipts_only": str(FUNDED - charged - bal),
            "residual_with_child_refunds": str(FUNDED - charged + child_refunds - bal),
        }
    json.dump(out, open(os.path.join(DATA, "balance_check.json"), "w"), indent=1)
    for lane, v in out["lanes"].items():
        print(lane, v["transactions"], "msgs", v["messages"], "residual", v["residual_with_child_refunds"],
              "(receipts only:", v["residual_receipts_only"] + ")")


if __name__ == "__main__":
    main()
