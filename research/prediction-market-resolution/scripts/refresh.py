#!/usr/bin/env python3
"""Re-read every logged transaction from studionet (after the appeal window) and store a trimmed copy.

Records the final status (FINALIZED or not), all consensus rounds with each leader's model name, and
the per-round timing that studionet's monitoring keeps. Paced through pmr.chain.rpc; read-only.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pmr.chain import rpc  # noqa: E402

DROP = ("contract_state", "pending_transactions", "genvm_result", "calldata", "contract_snapshot", "data")


def slim(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in DROP:
                continue
            if k == "node_config" and isinstance(v, dict):
                pm = v.get("primary_model") or {}
                out[k] = {"address": v.get("address"), "model": pm.get("model"), "provider": pm.get("provider"),
                          "stake": v.get("stake")}
                continue
            out[k] = slim(v)
        return out
    if isinstance(obj, list):
        return [slim(x) for x in obj]
    return obj


def main():
    log = json.load(open(os.path.join(ROOT, "data", "run_log.json")))
    n = 0
    for s in log["steps"]:
        t = rpc("eth_getTransactionByHash", [s["tx"]])
        with open(os.path.join(ROOT, "data", "tx", s["tx"] + ".json"), "w") as f:
            json.dump(slim(t), f, indent=1, default=str)
        n += 1
    print("refreshed", n)


if __name__ == "__main__":
    main()
