#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md from docs/live/run.json (no network)."""
import hashlib, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = json.load(open(os.path.join(ROOT, "docs", "live", "run.json")))
EX = "https://explorer-studio.genlayer.com"
GEN = 10 ** 18


def gen(v):
    return f"{int(v) / GEN:.6f}".rstrip("0").rstrip(".") + " GEN"


def outcome(s):
    if s.get("execution") != "SUCCESS":
        try:
            return "rolled back: `" + json.loads(s["error"])["payload"][:110] + "`"
        except Exception:
            return "rolled back"
    r = s.get("returned", "")
    try:
        v = json.loads(r)
    except Exception:
        return f"returned `{r[:60]}`"
    if isinstance(v, dict) and "status" in v:
        out = f"**{v['status']}**"
        if "paid_to_payee" in v:
            out += f": {gen(v['paid_to_payee'])} to payee, {gen(v['returned_to_payer'])} back to payer"
        ev = v.get("evidence") or {}
        if "value_e6" in ev:
            out += f"; value {ev['value_e6'] / 1e6:g}"
        if "base_e6" in ev:
            out += f"; index {ev['base_e6'] / 1e6:g} -> {ev['target_e6'] / 1e6:g}"
        return out
    return f"returned `{json.dumps(v)[:60]}`"


steps = d["steps"]
src = open(os.path.join(ROOT, "contracts", "indexed_clauses.py")).read()
addr = steps[0]["address"]
rows = []
for i, s in enumerate(steps, 1):
    votes = s.get("votes") or []
    vs = f"{votes.count('agree')} agree, {votes.count('disagree')} disagree, {votes.count('idle')} idle" if votes else ""
    call = "deploy" if i == 1 else f"`{s['method']}({', '.join(json.dumps(a) for a in s['args'])})`"
    if s.get("value"):
        call += f" with value {s['value']} ({gen(s['value'])})"
    rows.append(f"| {i} | {s['name']} | {call} | {s['result']} ({vs}) | {outcome(s)} | [`{s['tx'][:10]}…`]({EX}/tx/{s['tx']}) |")
ok = sum(1 for s in steps if s.get("execution") == "SUCCESS")
agree = sum(1 for s in steps if s["result"] == "MAJORITY_AGREE")
bal = d.get("balances", [])
lines = [
    "# glgov live evidence: IndexedClauses on GenLayer studionet", "",
    f"Network: GenLayer studionet. Contract (IndexedClauses): [`{addr}`]({EX}/address/{addr}).",
    f"Payer: `{d.get('glgov_payer')}`. Payee: `{d.get('glgov_payee')}` (two throw-away accounts; the payee sends nothing).",
    f"Run with `scripts/live_run.py`, first step at {steps[0]['at']}, last at {steps[-1]['at']}. Raw record: [live/run.json](live/run.json).",
    f"SHA-256 of the deployed source: `{steps[0].get('source_sha256')}`; `contracts/indexed_clauses.py` in this folder: "
    f"`{hashlib.sha256(src.encode()).hexdigest()}`.", "",
    f"**{len(steps)} transactions, {agree} decided `MAJORITY_AGREE`.** {ok} executed successfully and "
    f"{len(steps) - ok} rolled back with the contract's own `[EXPECTED]` error.",
    "The validators fetched BLS, the ECB Data Portal, the World Bank and Statistics Canada themselves; nothing was mocked.", "",
    "## Transactions", "",
    "| # | Step | Method and arguments | Consensus | Outcome | Transaction |", "|---|---|---|---|---|---|", *rows, "",
    "## Reads after the run", "",
]
for r in d.get("reads", []):
    lines.append(f"* `{r['method']}({', '.join(json.dumps(a) for a in r['args'])})` at {r['at']}: `{json.dumps(r['value'])[:700]}`")
lines += ["", "## Balances (studionet RPC `get_balance`)", ""]
for b in bal:
    lines.append(f"* {b['label']} ({b['at']}): payer {gen(b['glgov_payer'])}, payee {gen(b['glgov_payee'])}")
open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(lines) + "\n")
print("wrote docs/LIVE_EVIDENCE.md", len(steps), "steps")
