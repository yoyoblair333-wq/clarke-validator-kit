#!/usr/bin/env python3
"""Regenerate the README's demo transcripts and data/headline.json from the kit's own
saved studionet receipts (research/prediction-market-resolution/data/tx, 66 receipts,
4 December 2026). Read-only on the receipts; writes only inside tools/glv-llmcost/.

    python3 tools/glv-llmcost/docs/make_demo.py
"""
import glob
import hashlib
import io
import json
import os
import sys

DOCS = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(DOCS)
KIT = os.path.dirname(os.path.dirname(TOOL))
RECEIPTS = os.path.join(KIT, "research", "prediction-market-resolution", "data", "tx")
sys.path.insert(0, TOOL)
import glv_llmcost as L  # noqa: E402

REL = "research/prediction-market-resolution/data/tx"


def run(argv, name):
    out = io.StringIO()
    code = L.main(argv, out)
    shown_args, hide = [], False
    for a in argv:
        shown_args.append("<%s>" % hide if hide else a.replace(RECEIPTS, REL))
        hide = {"--max-daily": "your-daily-limit", "--balance": "your-credit"}.get(a, False)
    shown = "$ python3 tools/glv-llmcost/glv_llmcost.py " + " ".join(shown_args)
    if any(x.startswith("<your") for x in shown_args):
        shown += "\n# the limit and credit used for this demo are set in docs/make_demo.py (deliberately low)"
    text = shown + "\n" + out.getvalue() + "(exit %d)\n" % code
    with open(os.path.join(DOCS, name), "w") as fh:
        fh.write(text)
    return out.getvalue()


def main():
    files = sorted(glob.glob(os.path.join(RECEIPTS, "*.json")))
    inputs = {"source": REL, "count": len(files),
              "files": {os.path.basename(f): hashlib.sha256(open(f, "rb").read()).hexdigest() for f in files}}
    with open(os.path.join(TOOL, "data", "demo_inputs.json"), "w") as fh:
        json.dump(inputs, fh, indent=1)

    run(["report", "--receipts", RECEIPTS, "--pseudonymize", "--public"], "demo-network.txt")
    run(["report", "--receipts", RECEIPTS, "--pseudonymize", "--public", "--validator", "V01"], "demo-one-validator.txt")
    run(["what-if", "--receipts", RECEIPTS], "demo-what-if.txt")
    run(["watch", "--receipts", RECEIPTS, "--pseudonymize", "--validator", "V01", "--window-hours", "1",
         "--now", "2026-12-04T19:40:00Z", "--max-daily", "0.05", "--balance", "0.3", "--min-days", "3",
         "--dry-run", "--public", "--node-name", "clarke"], "demo-watch.txt")

    prices = L.Prices()
    seats, txs, _ = L.load_seats([RECEIPTS])
    rep = L.build_report(seats, txs, prices, pseudo=True)
    bm = rep["by_model"]
    cheapest = min(bm, key=lambda k: bm[k]["per_vote"])
    dearest = max(bm, key=lambda k: bm[k]["per_vote"])
    top2 = sorted(bm, key=lambda k: -bm[k]["share"])[:2]
    p = L.seats_profile(seats, txs)
    v1 = L.build_report(L.load_seats([RECEIPTS])[0], txs, prices, validator="V01", pseudo=True)
    head = {
        "transactions": rep["inputs"]["transactions"], "seats": rep["inputs"]["seats"],
        "billed_seats": rep["inputs"]["billed_seats"], "validators": rep["inputs"]["validators"],
        "contracts": rep["inputs"]["contracts"], "fallback_seats": rep["fallback"]["seats"],
        "blended_rate_per_1m": round(rep["per_vote"]["blended_rate_per_1m"], 3),
        "tokens_in_per_vote": round(rep["per_vote"]["tokens_in"]), "tokens_out_per_vote": round(rep["per_vote"]["tokens_out"]),
        "dearest_model": dearest, "cheapest_model": cheapest,
        "dearest_vs_cheapest_per_vote": round(bm[dearest]["per_vote"] / bm[cheapest]["per_vote"], 1),
        "top2_models": top2, "top2_spend_share": round(sum(bm[k]["share"] for k in top2), 3),
        "top2_vote_share": round(sum(bm[k]["votes"] for k in top2) / rep["priced_votes"], 3),
        "qwen_vs_gptoss_per_vote": round(bm["qwen3.8-27b"]["per_vote"] / bm["gpt-oss-120b"]["per_vote"], 1),
        "qwen_out_per_vote": round(bm["qwen3.8-27b"]["out_per_vote"]), "gptoss_out_per_vote": round(bm["gpt-oss-120b"]["out_per_vote"]),
        "leader_vs_validator_billed_seat": round(rep["per_vote"]["leader_mean"] / rep["per_vote"]["validator_mean"], 2),
        "rounds_per_tx": round(p["rounds_per_tx"], 3),
        "whatif_appeal_10": round(L.what_if(p, appeal=0.10) - 1, 3),
        "whatif_appeal_25": round(L.what_if(p, appeal=0.25) - 1, 3),
        "whatif_committee_7": round(L.what_if(p, committee=7) - 1, 3),
        "v01_vs_network_median": round(v1["per_vote"]["vs_network_median"], 2),
        "price_table": prices.version,
    }
    with open(os.path.join(TOOL, "data", "headline.json"), "w") as fh:
        json.dump(head, fh, indent=1)
    print(json.dumps(head, indent=1))


if __name__ == "__main__":
    main()
