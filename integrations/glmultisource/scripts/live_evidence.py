"""docs/LIVE_EVIDENCE.md: every studionet transaction of this integration, from data/run_log.json and data/results.csv."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = "https://explorer-studio.genlayer.com/tx/"


def main():
    run = json.load(open(os.path.join(ROOT, "data", "run_log.json")))
    res = {(r["arm"], r["qid"]): r for r in csv.DictReader(open(os.path.join(ROOT, "data", "results.csv")))}
    out = ["# Live evidence (GenLayer studionet, chain 61999)", "",
           "Sender (throw-away): `%s`. Every transaction below is in [`data/tx/`](../data/tx/) as read from the node." % run["sender"],
           "", "| # | Step | Contract | Status | Final | Official | Source | Rounds | Tx |", "|---|---|---|---|---|---|---|---|---|"]
    for i, s in enumerate([s for s in run["steps"] if s.get("tx")], 1):
        r = res.get((s.get("arm"), s.get("qid")), {})
        out.append("| %d | %s | `%s` | %s / %s | %s | %s | %s | %s | [`%s…`](%s%s) |" % (
            i, s["name"], (s.get("contract") or "")[:10], s.get("status"), s.get("result"), r.get("final", ""),
            r.get("official", ""), r.get("source", ""), r.get("rounds", ""), s["tx"][:12], EXP, s["tx"]))
    open(os.path.join(ROOT, "docs", "LIVE_EVIDENCE.md"), "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
