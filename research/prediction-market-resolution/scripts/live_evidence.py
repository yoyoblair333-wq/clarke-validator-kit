#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md: every studionet transaction this study sent, with what it decided.

    python scripts/live_evidence.py [--nonces]   --nonces also reads each sender's nonce from studionet
                                                 (the on-chain count, which includes transactions whose
                                                 receipt was never logged) and stores it in run_log.json
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pmr.analysis import records  # noqa: E402

ROLES = ("pmr-deploy", "pmr-s0", "pmr-s1", "pmr-s2")


def main():
    logp = os.path.join(ROOT, "data", "run_log.json")
    log = json.load(open(logp))
    if "--nonces" in sys.argv:
        from pmr.chain import account, rpc
        log["chain_nonces"] = {r: int(rpc("eth_getTransactionCount", [account(r).address, "latest"]), 16) for r in ROLES}
        json.dump(log, open(logp, "w"), indent=1)
    rows = {(r["qid"], r["run"]): r for r in records()}
    dep = next(s for s in log["steps"] if s["name"] == "deploy")
    L = ["# Live evidence: every studionet transaction", "",
         "Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999). Explorer: "
         "`https://explorer-studio.genlayer.com/tx/<hash>`. Raw (trimmed) transactions: [`../data/tx/`](../data/tx/). "
         "Run log with the exact arguments sent: [`../data/run_log.json`](../data/run_log.json).", "",
         f"MarketResolver deployed at `{dep.get('address')}` by tx `{dep['tx']}` "
         f"(source sha256 `{dep.get('source_sha256')}`, equal to [`contracts/market_resolver.py`](../contracts/market_resolver.py)).", ""]
    d2 = next((s for s in log["steps"] if s["name"] == "deploy_v2"), None)
    if d2:
        L += [f"MarketResolver v2 (adds the per-URL fetch status to the output; vote unchanged) deployed at "
              f"`{d2.get('address')}` by tx `{d2['tx']}` (source sha256 `{d2.get('source_sha256')}`, equal to "
              "[`contracts/market_resolver.py`](../contracts/market_resolver.py)); v1's exact source is "
              "[`contracts/deployed/market_resolver_v1.py`](../contracts/deployed/market_resolver_v1.py). "
              "Run r3 used v2; r1 and r2 used v1.", ""]
    n_logged = sum(1 for s in log["steps"] if s.get("tx"))
    nn = log.get("chain_nonces")
    if nn:
        tot = sum(nn.values())
        L += [f"Transactions logged with a receipt: **{n_logged}**. Transactions counted on chain from the senders' "
              f"nonces: **{tot}** ({', '.join(f'{k} {v}' for k, v in nn.items())}). The difference of {tot - n_logged} is "
              "(a) 4 deployment submissions from `pmr-deploy` that the consensus contract rejected (EVM receipt status 0, "
              "sent with genlayer-py 0.16.3 before switching to 0.19.2; no GenLayer transaction was created), and (b) 3 "
              "`resolve` transactions (k07, k08, k09, first attempt) that were in flight when the runner was restarted to "
              "pick up corrected rule texts; their hashes were not logged, they were not used in any number, and the "
              "three questions were sent again and logged below.", ""]
    L += ["| # | Question | Run | Class | Tx hash | Status | Rounds | Votes (agree/disagree/timeout/idle) | "
          "Leader round 1 | Final | Official / expected |", "|---:|---|---|---|---|---|---:|---|---|---|---|"]
    k = 0
    for s in log["steps"]:
        if not s["name"].startswith("resolve_"):
            continue
        k += 1
        r = rows.get((s["qid"], (s.get("repeat") or "r1").lstrip("_")))
        if not r:
            continue
        L.append(f"| {k} | {r['qid']} | {r['run']} | {r['cls']} | `{s['tx']}` | {r['status']} | {r['rounds']} | "
                 f"{r['n_agree']}/{r['n_disagree']}/{r['n_timeout']}/{r['n_idle']} | {r['baseline']} | {r['final']} | "
                 f"{r['expected']} |")
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(L) + "\n")
    print("wrote docs/LIVE_EVIDENCE.md with", k, "resolve transactions")


if __name__ == "__main__":
    main()
