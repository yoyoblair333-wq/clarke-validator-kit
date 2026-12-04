#!/usr/bin/env python3
"""Turn docs/live/run.json into docs/live/summary.json and docs/LIVE_EVIDENCE.md (deterministic)."""
import json
import os
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
EXPLORER = "https://explorer-studio.genlayer.com"
POLICIES = ("raw", "canonical", "canonical+digits")


def votes(step):
    c = Counter(step.get("votes") or [])
    return c


def vote_text(step):
    c = votes(step)
    return ", ".join(f"{c[k]} {k}" for k in ("agree", "disagree", "timeout", "idle") if c[k]) or "none"


def agreed(step):
    return step.get("result") == "MAJORITY_AGREE"


def unanimous(step):
    c = votes(step)
    return agreed(step) and c["disagree"] == 0 and c["timeout"] == 0


def tx_link(h):
    return f"[`{h[:10]}…`]({EXPLORER}/tx/{h})"


def summarise(d):
    caps = [s for s in d["steps"] if s.get("method") == "capture"]
    hosts = []
    for s in caps:
        if s["host"] not in [h for h, _ in hosts]:
            hosts.append((s["host"], s["kind"]))
    grid = {}
    for s in caps:
        ev = (s.get("returned") or {}).get("evidence") or {}
        grid[(s["host"], s["policy"])] = {"result": s.get("result"), "votes": dict(votes(s)), "agreed": agreed(s),
                                         "unanimous": unanimous(s), "status": ev.get("status"), "fmt": ev.get("fmt"),
                                         "size": ev.get("size"), "truncated": ev.get("truncated"),
                                         "sha256": ev.get("sha256"), "tx": s["tx"]}
    per = {}
    for kind in ("static", "volatile"):
        for p in POLICIES:
            cells = [grid[(h, p)] for h, k in hosts if k == kind and (h, p) in grid]
            per[f"{kind}:{p}"] = {"n": len(cells), "agreed": sum(c["agreed"] for c in cells),
                                  "unanimous": sum(c["unanimous"] for c in cells),
                                  "disagree_votes": sum(c["votes"].get("disagree", 0) for c in cells),
                                  "agree_votes": sum(c["votes"].get("agree", 0) for c in cells)}
    return hosts, grid, per


def demo(d):
    names = ("judge:open-meteo", "recheck:open-meteo", "appeal:archived", "appeal:tampered")
    return {n: next((s for s in d["steps"] if s["name"] == n), None) for n in names}


def main():
    d = json.load(open(RUN))
    hosts, grid, per = summarise(d)
    dm = demo(d)
    n_tx = sum(1 for s in d["steps"] if s.get("tx"))
    results = Counter(s.get("result") for s in d["steps"])
    summary = {"contract": d.get("contract"), "transactions": n_tx, "results": dict(results),
               "per_kind_policy": per,
               "grid": {f"{h}|{p}": v for (h, p), v in grid.items()},
               "demo": {k: (v and {"tx": v["tx"], "result": v.get("result"), "returned": v.get("returned")}) for k, v in dm.items()},
               "archive": d.get("archive"), "reads": d.get("reads")}
    json.dump(summary, open(os.path.join(ROOT, "docs", "live", "summary.json"), "w"), indent=1, sort_keys=True)

    dep = next(s for s in d["steps"] if s["name"] == "deploy")
    times = sorted(s["at"] for s in d["steps"])
    L = ["# glevidence live evidence: EvidenceCourt on GenLayer studionet", "",
         f"Network: GenLayer studionet. Contract (EvidenceCourt, `contracts/evidence_court.py`): "
         f"[`{d['contract']}`]({EXPLORER}/address/{d['contract']}). Run with `scripts/live_run.py` between "
         f"{times[0]} and {times[-1]} (UTC, decision times).",
         f"SHA-256 of the deployed source, equal to `contracts/evidence_court.py` in this folder: `{dep['source_sha256']}`. "
         "Raw record with every returned evidence record and vote: [live/run.json](live/run.json); "
         "derived numbers: [live/summary.json](live/summary.json).", "",
         f"**{n_tx} transactions** (budget 50). Consensus results: " +
         ", ".join(f"{v} {k}" for k, v in sorted(results.items())) + ".", "",
         "Votes are the final round's, as the receipt lists them (`idle` validators were not selected or did not run). "
         "`capture` transactions were sent with at most one leader rotation.", "",
         "## 1. Do validators agree on the evidence hash?", "",
         "One `capture` transaction per endpoint and policy. The leader fetched, canonicalised and hashed; every "
         "validator fetched the URL itself and voted on whether its own view matched the leader's.", "",
         "* **raw**: sha256 of the bytes as received.",
         "* **canonical**: the `auto` profile: JSON parsed and re-serialised with sorted keys and verbatim numbers; "
         "HTML reduced to visible text by glshield; text with Unicode, line ends and spaces normalised.",
         "* **canonical+digits**: the same snapshot (and the same sha256 recorded), but validators compare it with "
         "every run of digits masked.", "",
         "| Endpoint | Kind | Policy | Consensus | Votes | Format | Snapshot bytes | sha256 (first 16) | Transaction |",
         "|---|---|---|---|---|---|---:|---|---|"]
    for h, k in hosts:
        for p in POLICIES:
            c = grid.get((h, p))
            if not c:
                continue
            step = next(s for s in d["steps"] if s.get("tx") == c["tx"])
            L.append(f"| {h} | {k} | {p} | {c['result']} | {vote_text(step)} | {c['fmt']} | {c['size']}"
                     f"{' (cut)' if c['truncated'] else ''} | `{(c['sha256'] or '')[:16]}` | {tx_link(c['tx'])} |")
    L += ["", "## 2. Appeal replay: the page changed, the evidence did not", "",
          "`judge` captured Open-Meteo's current weather for London with the profile "
          "`{\"profile\": \"json\", \"drop\": [\"generationtime_ms\"]}` and exact comparison, then answered on the agreed "
          "snapshot. `tools/archive.py` took the snapshot out of that transaction and checked it against contract storage. "
          "`recheck` fetched the page again after Open-Meteo's next observation; `appeal` presented the archived file, and "
          "then a copy with one digit of the temperature changed. Steps marked `note` in run.json were logged from the "
          "decided transaction after the run (a concurrent writer had overwritten the first log).", ""]
    for n, s in dm.items():
        if not s:
            continue
        r = s.get("returned") or {}
        L.append(f"**{n}** ({s.get('result')}, {vote_text(s)}): {tx_link(s['tx'])}")
        L.append("")
        L.append("```json")
        L.append(json.dumps(r, sort_keys=True, indent=1)[:2500])
        L.append("```")
        L.append("")
    if d.get("archive"):
        a = d["archive"]
        L += ["**Archive** (made by `tools/archive.py` from the judge transaction's record, checked against "
              "`get(id)` in contract storage):", "",
              f"* file: [`evidence/{a['file']}`](../evidence/{a['file']}), {a['size']} bytes",
              f"* sha256: `{a['sha256']}`", f"* IPFS CIDv1: `{a['cid']}`", f"* git blob id: `{a['git_blob']}`",
              f"* address once this folder is pushed: {a['addresses']['github_raw']}", ""]
    if d.get("reads"):
        L += ["## 3. Contract storage after the run (`get(id)`)", "", "```json",
              json.dumps(d["reads"], sort_keys=True, indent=1)[:6000], "```", ""]
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(L) + "\n")
    print(json.dumps(per, indent=1))


if __name__ == "__main__":
    main()
