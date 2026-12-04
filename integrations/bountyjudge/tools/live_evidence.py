#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md from docs/live/run.json and data/results.json (python evaluate.py first)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPLORER = "https://explorer-studio.genlayer.com/transactions/"


def main():
    run = json.loads((ROOT / "docs" / "live" / "run.json").read_text())
    res = json.loads((ROOT / "data" / "results.json").read_text())
    cases = {c["id"]: c for c in json.loads((ROOT / "data" / "cases.json").read_text())}
    progs = json.loads((ROOT / "data" / "programs.json").read_text())
    dep = next(s for s in run["steps"] if s["name"] == "deploy_bounty_judge")
    out = ["# BountyJudge: live evidence (GenLayer studionet)", "",
           f"Contract `{dep['address']}`, deployed {dep['at']} (tx `{dep['tx']}`), source SHA-256 "
           f"`{dep['source_sha256']}` = `contracts/bounty_judge.py`. Run finished {run.get('finished_at', '(not finished)')}. "
           f"Raw record: [`docs/live/run.json`](live/run.json); scores: [`data/results.json`](../data/results.json), "
           "recomputed by `python evaluate.py` and checked by `tests/test_dataset.py`.", "",
           "Accounts are throw-away keys made for this run (roles `bountyjudge_owner` and one reporter per program); "
           "the keys are not in this repository. Amounts are GEN in its smallest unit.", ""]
    if run.get("superseded"):
        s = run["superseded"][0]
        out += ["**Superseded deploy.** " + f"`{s['tx']}` deployed `{s['address']}` from an earlier build. " + s["note"].removeprefix("superseded: ") +
                ". No report was ever sent to it. It counts toward the 60-transaction budget.", ""]
    out += ["## Programs", "", "| Program | Pinned terms | git blob id stored on chain | Tiers (line in file) | Terms lines flagged |",
            "|---|---|---|---|---|"]
    for k in progs:
        p = next((r["value"] for r in run["reads"] if r["name"] == f"program_{k}"), {})
        st = next((s for s in run["steps"] if s["name"] == f"create_program_{k}"), {})
        if not p or "source" not in p:
            continue
        tiers = ", ".join(f"{n} (L{ln})" for n, _, ln in p["tiers"])
        flags = "; ".join(f"L{n}: {', '.join(c)}" for n, c in p["terms_flags"]) or "none"
        out.append(f"| {k} (tx `{st.get('tx', '')}`) | [{p['source']['owner']}/{p['source']['repo']} @ `{p['source']['sha'][:12]}` "
                   f"`{p['source']['path']}`]({p['source']['url']}) | `{p['source']['git_blob_sha1']}` | {tiers} | {flags} |")
    out += ["", "## Every judged report", "",
            "Label = the answer key (`data/cases.json`, with its justification). Got = the verdict stored on chain. "
            "Votes are the five validators' votes on the judging transaction.", "",
            "| Case | Label | Got | Reason | Removed | Votes | Tx |", "|---|---|---|---|---:|---|---|"]
    for cid, pc in res["per_case"].items():
        c = cases[cid]
        st = next((s for s in run["steps"] if s["name"] == "judge_" + cid), {})
        lab = c["label"]["verdict"] + ("" if c["label"]["tier"] == "NONE" else " " + c["label"]["tier"])
        got = (pc["got"]["verdict"] or "(no verdict)") + ("" if pc["got"]["tier"] in ("NONE", None) else " " + pc["got"]["tier"])
        mark = "" if (pc["got"]["verdict"], pc["got"]["tier"]) == (c["label"]["verdict"], c["label"]["tier"]) else " **x**"
        votes = ", ".join(f"{v} {n}" for v, n in sorted({v: st.get('votes', []).count(v) for v in set(st.get('votes', []))}.items()))
        rem = next((r["removed"] for r in res["injection"]["rows"] if r["id"] == cid), "")
        out.append(f"| `{cid}` | {lab} | {got}{mark} | {pc['reason'] or ''} | {rem} | {votes} | `{st.get('tx', '')}` |")
    out += ["", "## Every transaction", "", "| # | Step | From | Result | Execution | Votes | Seconds | Tx |", "|---:|---|---|---|---|---|---:|---|"]
    for i, s in enumerate(run["steps"], 1):
        votes = ", ".join(f"{v} {n}" for v, n in sorted({v: s.get('votes', []).count(v) for v in set(s.get('votes', []))}.items()))
        err = (" (" + s["error"][:80].replace("|", "/") + ")") if s.get("error") else ""
        out.append(f"| {i} | `{s['name']}` | {s['from'].replace('bountyjudge_', '')} | {s['result']} | {s.get('execution', '')}{err} | "
                   f"{votes} | {s.get('seconds', '')} | [`{s['tx']}`]({EXPLORER}{s['tx']}) |")
    out += ["", "## Balances (as the studionet RPC reported them)", "",
            "Payouts are external transfers sent when the judging transaction is finalized, so a balance read "
            "minutes after a verdict may not show the payout yet.", ""]
    for b in run.get("balances", []):
        out.append(f"* {b['label']} ({b['at']}): " + ", ".join(f"{k.replace('bountyjudge_', '')} {v}" for k, v in b.items() if k not in ("label", "at")))
    (ROOT / "docs" / "LIVE_EVIDENCE.md").write_text("\n".join(out) + "\n")
    print("wrote docs/LIVE_EVIDENCE.md")


if __name__ == "__main__":
    main()
