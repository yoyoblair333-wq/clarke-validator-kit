"""Write docs/LIVE_EVIDENCE.md: every transaction hash this study sent, with what it was for.

    python -m jury.evidence
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def jl(name):
    p = os.path.join(DATA, name)
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def main():
    items = {i["id"]: i for i in jl("items.jsonl")}
    runs = jl("runs.jsonl")
    txs = {t["tx"]: t for t in jl("txs.jsonl")}
    dep = json.load(open(os.path.join(DATA, "deployments.json")))
    failed = jl("pilot_failed_sends.jsonl")
    sp = os.path.join(DATA, "summary.json")
    superseded = set(json.load(open(sp)).get("superseded_txs", [])) if os.path.exists(sp) else set()
    L = ["# Live evidence: every transaction sent for jury-vs-single", "",
         "Network: GenLayer **studionet** (`https://studio.genlayer.com/api`), 4 December 2026 (UTC). "
         "Every hash below can be fetched with `gen_getTransactionByHash` / genlayer-py `get_transaction`; "
         "the trimmed copies this study analysed are in [`../data/tx/`](../data/tx/). "
         "Senders are throw-away accounts (roles `juryvs-0` to `juryvs-5`); no key is in this repository.", "",
         "Columns: *arm* `jury` = normal consensus, `solo` = `leader_only=True` (one model, no validators); "
         "*first* = round-0 leader's answer; *final* = accepted answer; ✓/✗ against the gold label.", "",
         "## Deployments (JuryJudge, one per lane)", "", "| Lane | Contract | Deploy tx | Result | Source SHA-256 |",
         "|---|---|---|---|---|"]
    for role, d in sorted(dep.items()):
        L.append(f"| {role} | `{d['address']}` | `{d['deploy_tx']}` | {d['result']} | `{d['source_sha256'][:16]}…` |")
    L += ["", "## Benchmark and pilot transactions", "",
          "| # | Arm | Item | Type | Gold | First | Final | Rounds | Outcome | Tx |", "|---|---|---|---|---|---|---|---|---|---|"]
    k = 0
    for r in runs:
        if not r.get("tx"):
            continue
        k += 1
        t = txs.get(r["tx"], {})
        it = items.get(r["item"], {})
        g = it.get("gold", "")

        def mark(a):
            return "" if a is None else (f"{a} ✓" if a == g else f"{a} ✗")
        arm = r["arm"] + (" (pilot)" if r["job"].startswith("pilot") else "") + (" (re-sent)" if "-redo|" in r["job"] else "")
        if r["tx"] in superseded:
            arm += " (superseded: input check failed)"
        L.append(f"| {k} | {arm} | {r['item']} | {it.get('type', '')} | {g} | {mark(t.get('first_leader_answer'))} | "
                 f"{mark(t.get('final_answer'))} | {t.get('rounds', '')} | {t.get('outcome', 'not final')} | `{r['tx']}` |")
    unsent = [r for r in runs if not r.get("tx")]
    L += ["", f"Total GenLayer transactions: **{k + len(dep)}** ({len(dep)} deployments + {k} calls), "
          "under the 150 budget. Four calls (the two exclusivity items, both arms) were rejected by the "
          "contract's own input check because the question was 410 characters (limit 400); no model ran. The "
          "question was shortened (scripts/build_corpus.py, `SHORTER`) and those four calls re-sent; the "
          "rejected ones are marked superseded and are not scored.", ""]
    if failed or unsent:
        L += ["## Calls that never became GenLayer transactions", "",
              "The first pilot used genlayer-py 0.19.2 without a fee distribution; the consensus contract "
              "reverted the EVM call (`FeesDistributionMissing`), so no GenLayer transaction was created. The "
              "runner retried each call 8 times before it was changed to stop on a revert (up to 16 reverted EVM calls; "
              "a revert changes no state); only the last reverted EVM hash of each call was logged:", ""]
        for r in failed + unsent:
            hs = sorted(set(re.findall(r"0x[0-9a-f]{64}", r.get("send_error", ""))))
            L.append(f"- {r['job']}: {', '.join('`' + h + '`' for h in hs) or '(no hash in the error)'}")
        L.append("")
    with open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    print("docs/LIVE_EVIDENCE.md:", k, "calls,", len(dep), "deployments")


if __name__ == "__main__":
    main()
