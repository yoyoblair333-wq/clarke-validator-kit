#!/usr/bin/env python3
"""Read-only check (no transaction): what does genlayer-py's simulation-based fee estimate give for the
two message-emitting writes that were cancelled (B10 create_market, B13 bump_untyped), compared with the
plain estimate that was sent? Output: data/fee_probe.json.

    <venv with genlayer-py 0.19.2>/bin/python -I scripts/fee_probe.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_studionet as rs  # noqa: E402  (installs the throttled, User-Agent'd transport)
from genlayer_py import create_account, create_client  # noqa: E402
from genlayer_py.chains import studionet  # noqa: E402

import common  # noqa: E402

CALLS = [("B10", "data/studionet.jsonl", "create_market", ["Will it rain in Lisbon tomorrow?"]),
         ("B13r", "data/studionet_rerun.jsonl", "bump_untyped", [3]),
         ("B14", "data/studionet.jsonl", "update_storage", ["Hello, GenLayer!"])]  # control: emits nothing


def main():
    client = create_client(chain=studionet, account=create_account(rs.sender_key()))
    plain = rs.retry(lambda: client.estimate_transaction_fees())
    out = {"plain": {"totalMessageFees": str(plain["distribution"]["totalMessageFees"]),
                     "message_allocations": len(plain.get("messageAllocations") or [])}, "for_write": {}}
    for job, log, method, args in CALLS:
        addr = next(json.loads(x)["contract"] for x in open(os.path.join(common.ROOT, log))
                    if json.loads(x)["event"] == "deployed" and json.loads(x)["job"] == job)
        try:
            e = rs.retry(lambda: client.estimate_transaction_fees_for_write(address=addr, function_name=method, args=args), tries=2)
            out["for_write"][job] = {"contract": addr, "method": method,
                                     "totalMessageFees": str(e["distribution"]["totalMessageFees"]),
                                     "message_allocations": json.loads(json.dumps(e.get("messageAllocations") or [], default=str)),
                                     "feeValue": str(e.get("feeValue"))}
        except Exception as ex:  # noqa: BLE001
            out["for_write"][job] = {"contract": addr, "method": method, "error": str(ex)[:400]}
        print(job, out["for_write"][job], flush=True)
        time.sleep(5)
    out["at"] = rs.now()
    out["requests"] = dict(rs.REQS)
    json.dump(out, open(os.path.join(common.ROOT, "data/fee_probe.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
