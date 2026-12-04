#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md from data/live_run.json, data/results.csv and data/summary.json."""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")


def main():
    run = json.load(open(os.path.join(D, "live_run.json")))
    S = json.load(open(os.path.join(D, "summary.json")))
    rows = list(csv.DictReader(open(os.path.join(D, "results.csv"))))
    dep = next(s for s in run["steps"] if s["name"] == "deploy")
    L = ["# Live evidence: TokenVerifier on GenLayer studionet", "",
         "Network: studionet (`https://studio.genlayer.com/api`, chain id 61999). Run: %s to %s UTC. "
         "Transactions: %d (1 deploy, %d verify). Senders: three throw-away accounts, created for this run; keys "
         "are kept outside the repository and were never printed." % (
             run.get("started_at"), run.get("finished_at"), run.get("transactions"), run.get("transactions", 1) - 1), "",
         "Contract `TokenVerifier` at `%s`, deployed in `%s` (status %s, %s). Source: "
         "[`contracts/token_verifier.py`](../contracts/token_verifier.py), SHA-256 `%s`." % (
             run.get("contract"), dep["tx"], dep["receipt"]["status"], dep["receipt"]["result_name"], dep.get("source_sha256")),
         "", "Every verdict below was read back from the contract's storage with the `get` view after the run "
         "(the full stored records, page evidence included, are in [`data/live_run.json`](../data/live_run.json) under "
         "`stored`). Votes are the final round's validator votes (idle seats left out). To check one: "
         "`eth_getTransactionByHash` on studionet with the hash, or `get(\"<case>/<mode>\")` on the contract.", "",
         "| Case | Mode | Expected | Recorded | Reason (code) | Status | Consensus | Rounds | Votes agree/voted | Transaction |",
         "|---|---|---|---|---|---|---|---:|---:|---|"]
    for r in rows:
        mark = "" if r["correct"] == "True" else (" **(false verify)**" if r["false_verify"] == "True" else " (differs)")
        L.append("| %s | %s | %s | %s%s | %s | %s | %s | %s | %s/%s | `%s` |" % (
            r["case"], r["mode"], r["expected"], r["verdict"], mark, r["reason"], r["status"], r["consensus"], r["rounds"],
            r["agree"], r["voters"], r["tx"]))
    L += ["", "## Evidence quotes recorded on chain (code mode)", "",
          "The line of the official page the verdict rests on, as the contract stored it (visible text, cut at 220 "
          "characters). Empty when the page published nothing usable.", "",
          "| Case | Verdict | Quote |", "|---|---|---|"]
    for r in rows:
        if r["mode"] == "code":
            q = r["quote"].replace("|", "\\|").replace("`", "'")
            L.append("| %s | %s | %s |" % (r["case"], r["verdict"], q or "(none)"))
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(L) + "\n")
    print("docs/LIVE_EVIDENCE.md written,", len(rows), "rows")


if __name__ == "__main__":
    main()
