#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md (every transaction hash with its cell and receipt figures) and
data/tx_hashes.csv from data/runs.jsonl, data/metrics.jsonl and data/deployments.json.

    python scripts/evidence.py
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
G9 = 10 ** 9
PIPE = "\\|"          # a literal | inside a table cell


def main():
    runs = [json.loads(x) for x in open(os.path.join(DATA, "runs.jsonl"))]
    met = {m["tx"].lower(): m for m in (json.loads(x) for x in open(os.path.join(DATA, "metrics.jsonl")))}
    dep = json.load(open(os.path.join(DATA, "deployments.json")))
    rows = []
    for r in runs:
        m = met.get((r.get("tx") or "").lower(), {})
        rows.append({
            "job": r["job"], "cell": r["cell"], "lane": r.get("lane"), "tx": r.get("tx") or "",
            "sent_at": r.get("sent_at"), "status": m.get("status") or r.get("send_error") or r.get("wait_error") or "",
            "result": m.get("result_name") or r.get("result_name") or "", "rounds": m.get("rounds"),
            "seats": m.get("seats"), "idle": m.get("idle_seats"), "t_decided_s": m.get("t_decided_s"),
            "fee_primary": m.get("primary_fee"), "fee_message": m.get("message_fee"),
            "receipt_bytes": m.get("receipt_bytes"),
            "children": ";".join(k["tx"] for k in m.get("children") or []),
        })
    with open(os.path.join(DATA, "tx_hashes.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    sent = [r for r in rows if r["tx"]]
    kids = [k for r in rows for k in (r["children"].split(";") if r["children"] else [])]
    L = ["# Live evidence: every transaction of the execution benchmark", "",
         f"Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain 61999). "
         f"{len(sent)} transactions sent by this benchmark ({len(rows) - len(sent)} send failures), "
         f"plus {len(kids)} child transactions created by emitted messages. Sent "
         f"{min(r['sent_at'] for r in sent)} to {max(r['sent_at'] for r in sent)} (UTC).", "",
         "Any row can be re-fetched with `eth_getTransactionByHash` (no key needed); the trimmed records "
         "are in [`../data/transactions.jsonl.gz`](../data/transactions.jsonl.gz). Fees are studionet base "
         "units ×10⁹ (`primary_fee_spent`; `message_fee_consumed` listed separately). Time is PENDING → "
         "ACCEPTED from the node's own monitoring timestamps.", "",
         "## Contracts", "", "| Lane | Contract | Deploy tx | Source SHA-256 |", "|---|---|---|---|"]
    for role, d in sorted(dep.items()):
        L.append(f"| `{role}` | `{d['address']}` | `{d['deploy_tx']}` | `{d['source_sha256'][:16]}…` |")
    L += ["", "## Transactions", "",
          "| # | Job | Lane | Tx hash | Result | Rounds | Seats (idle) | Decided (s) | Fee ×10⁹ | Message fee ×10⁹ | Child tx |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        fee = f"{r['fee_primary'] / G9:,.3f}" if r["fee_primary"] else ""
        mf = f"{r['fee_message'] / G9:,.0f}" if r["fee_message"] else "0"
        job = r["job"].replace("|", PIPE)
        L.append(f"| {i} | `{job}` | {r['lane']} | `{r['tx']}` | {r['result'] or r['status']} | {r['rounds']} | "
                 f"{r['seats']} ({r['idle']}) | {r['t_decided_s']} | {fee} | {mf} | {('`' + r['children'] + '`') if r['children'] else ''} |")
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(L) + "\n")
    print(f"{len(rows)} rows, {len(kids)} children -> docs/LIVE_EVIDENCE.md, data/tx_hashes.csv")


if __name__ == "__main__":
    main()
