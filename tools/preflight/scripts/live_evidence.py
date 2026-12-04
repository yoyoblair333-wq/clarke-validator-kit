#!/usr/bin/env python3
"""Write docs/LIVE_EVIDENCE.md from the saved live runs in docs/live/<run>/.

    python scripts/live_evidence.py

Every transaction hash in the runs is listed with its case, outcome, rounds and explorer link,
so each number in the README can be checked on studionet. Reads only local files.
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from preflight_core import analyze, report  # noqa: E402
from preflight_core.live import EXPLORER  # noqa: E402

# (label, run folder, case-id prefix): each risky method next to its fixed version.
PAIRS = [("summary: strict_eq on free text", "support-desk", "summary_exact"),
         ("summary: validator in code", "support-desk", "summary_checked"),
         ("BTC price: strict_eq on raw cents", "support-desk", "btc_exact"),
         ("BTC price: 0.5% tolerance in code", "support-desk", "btc_tolerant"),
         ("mood: strict_eq on raw reply", "headline-mood", "mood"),
         ("mood: reply mapped to a fixed list", "headline-mood-canonical", "mood")]

RUNS = [("support-desk", "examples/support_desk.spec.json", "examples/support_desk.py"),
        ("headline-mood", "examples/headline_mood.spec.json", "examples/headline_mood.py"),
        ("headline-mood-canonical", "examples/headline_mood_canonical.spec.json",
         "examples/headline_mood.py"),
        ("quickstart", "examples/support_desk.spec.json", "examples/support_desk.py")]


def link(h):
    return "[`%s…`](%s/tx/%s)" % (h[:12], EXPLORER, h)


def pooled(label, cases):
    """One chart row for several inputs of the same method."""
    n = sum(c["n"] for c in cases)
    row = {"case": label, "n": n,
           "round1_agreed": sum(c["round1_agreed"] for c in cases),
           "accepted": sum(c["accepted"] for c in cases),
           "malformed": sum(c["malformed"] for c in cases),
           "rolled_back": sum(c["rolled_back"] for c in cases),
           "rounds_mean": sum(c["rounds_mean"] * c["n"] for c in cases) / n}
    row["verdict"] = analyze.verdict(row)
    return row


def before_after_chart():
    rows = []
    for label, folder, prefix in PAIRS:
        rep = json.load(open(os.path.join(ROOT, "docs", "live", folder, "report.json")))
        rows.append(pooled(label, [c for c in rep["cases"] if c["case"].startswith(prefix)]))
    with open(os.path.join(ROOT, "docs", "before_after.svg"), "w") as fh:
        fh.write(report.svg_chart(rows, "Same task, two equivalence choices: every live run"))
    return rows


def main():
    out = ["# preflight live evidence (GenLayer studionet)", ""]
    total = 0
    for name, spec_path, src_path in RUNS:
        folder = os.path.join(ROOT, "docs", "live", name)
        if not os.path.exists(os.path.join(folder, "report.json")):
            continue
        rep = json.load(open(os.path.join(folder, "report.json")))
        state = json.load(open(os.path.join(folder, "run.json")))
        meta, cases = rep["meta"], rep["cases"]
        src = open(os.path.join(ROOT, src_path)).read()
        n = len([s for s in state["sent"] if s.get("tx")])
        total += n + 1
        out.append("## %s" % name)
        out.append("")
        out.append("Spec [`%s`](../%s), source [`%s`](../%s) (SHA-256 of the source file `%s…`; "
                   "the deployed source%s). Sent %s to %s UTC with `preflight.py run`. "
                   "Full report: [live/%s/REPORT.md](live/%s/REPORT.md)." % (
                       spec_path, spec_path, src_path, src_path,
                       hashlib.sha256(src.encode()).hexdigest()[:16],
                       " is this file" if meta["source_sha256"] ==
                       hashlib.sha256(src.encode()).hexdigest() else
                       " is the harness preflight generated around it, SHA-256 `%s…`"
                       % meta["source_sha256"][:16],
                       meta["first_sent"], meta["last_sent"], name, name))
        out.append("")
        out.append("Deployment: contract [`%s`](%s/address/%s), transaction %s." % (
            meta["address"], EXPLORER, meta["address"], link(meta["deploy_tx"])))
        out.append("")
        out.append("| Input | Verdict | Agreed in round 1 | Accepted | Mean rounds |")
        out.append("|---|---|---|---|---|")
        for c in cases:
            out.append("| %s | %s | %d/%d | %d/%d | %.2f |" % (
                c["case"], c["verdict"], c["round1_agreed"], c["n"], c["accepted"], c["n"],
                c["rounds_mean"]))
        out.append("")
        out.append("| # | Input | Run | Transaction | Outcome | Rounds | Round 1 |")
        out.append("|---|---|---|---|---|---|---|")
        for i, s in enumerate((s for s in state["sent"] if s.get("tx")), 1):
            p = os.path.join(folder, "tx", s["tx"] + ".json")
            t = json.load(open(p)) if os.path.exists(p) else {}
            life = t.get("lifecycle") or {}
            rounds = t.get("rounds") or []
            r1 = rounds[0].get("consensus_round") if rounds else "?"
            out.append("| %d | %s | %d | %s | %s | %d | %s |" % (
                i, s["case"], s["i"] + 1, link(s["tx"]), life.get("outcome", "not final"),
                len(rounds), r1))
        failed = [s for s in state["sent"] if not s.get("tx")]
        if failed:
            out.append("")
            out.append("Not sent (client error, recorded in run.json): %d." % len(failed))
        out.append("")
        out.append("<details><summary>Full hashes</summary>")
        out.append("")
        out.append("- deploy `%s`" % meta["deploy_tx"])
        for s in state["sent"]:
            if s.get("tx"):
                out.append("- %s run %d `%s`" % (s["case"], s["i"] + 1, s["tx"]))
        out.append("")
        out.append("</details>")
        out.append("")
    out.insert(2, "%d studionet transactions in total (deployments included). Every row links "
                  "to the studionet explorer; the trimmed transactions are in "
                  "`docs/live/<run>/tx/`." % total)
    out.insert(3, "")
    with open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w") as fh:
        fh.write("\n".join(out).rstrip() + "\n")
    before_after_chart()
    print("wrote docs/LIVE_EVIDENCE.md (%d transactions) and docs/before_after.svg" % total)


if __name__ == "__main__":
    main()
