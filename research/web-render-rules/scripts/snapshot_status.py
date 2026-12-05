#!/usr/bin/env python3
"""Reads the current status of every transaction in data/studionet/run.json (one eth_getTransactionByHash
each, 2 s apart) and writes data/studionet/tx_status.json. Read-only; sends nothing."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

out_dir = sys.argv[1]
d = json.load(open(os.path.join(out_dir, "run.json")))
rows = []
for s in d["steps"]:
    h = s.get("tx")
    if not h:
        continue
    h = h if h.startswith("0x") else "0x" + h
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash", "params": [h]})
    raw = subprocess.run(["curl", "-s", "-m", "30", "-X", "POST", "https://studio.genlayer.com/api", "-H",
                          "content-type: application/json", "--data-binary", body], capture_output=True, text=True).stdout
    t = (json.loads(raw).get("result") or {}) if raw else {}
    rows.append({"name": s["name"], "tx": h, "status": t.get("status"), "result_name": t.get("result_name"),
                 "to": t.get("to_address"), "created_at": t.get("created_at")})
    time.sleep(2)
json.dump({"read_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "rows": rows},
          open(os.path.join(out_dir, "tx_status.json"), "w"), indent=1)
for r in rows:
    print(r["name"], r["status"], r["result_name"])
