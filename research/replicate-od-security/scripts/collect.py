#!/usr/bin/env python3
"""Re-fetch every live transaction once it is FINALIZED and rewrite its trimmed copy in
data/live/tx/ with the current odsec.receipts.slim (read-only, no key, paced like the runner:
<= 25 requests a minute, custom User-Agent).

    /tmp/glv/bin/python scripts/collect.py
"""
import json
import os
import sys
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from odsec.receipts import slim  # noqa: E402

RPC = "https://studio.genlayer.com/api"
UA = "glkit-odsec-replication/1.0 (research; contact via repository issues)"
LIVE = os.path.join(ROOT, "data", "live")


def main():
    runs = [json.loads(x) for x in open(os.path.join(LIVE, "runs.jsonl")) if x.strip()]
    hashes = [r["tx"] for r in runs if r.get("event") == "sent" and r.get("job") != "deploy"]
    os.makedirs(os.path.join(LIVE, "tx"), exist_ok=True)
    for h in hashes:
        for i in range(6):
            time.sleep(2.6)                                   # <= 25 requests per minute
            try:
                r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash",
                                             "params": [h]}, headers={"User-Agent": UA}, timeout=60).json()
                tx = r["result"]
                break
            except Exception as e:
                print("retry", h[:12], str(e)[:80], flush=True)
                time.sleep(10 * (i + 1))
        else:
            continue
        if tx.get("status") != "FINALIZED":
            print("not final yet", h[:12], tx.get("status"), flush=True)
            continue
        with open(os.path.join(LIVE, "tx", h + ".json"), "w") as f:
            json.dump(slim(tx), f, indent=1)
        print("saved", h[:12], flush=True)


if __name__ == "__main__":
    main()
