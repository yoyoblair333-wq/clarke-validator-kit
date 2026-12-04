#!/usr/bin/env python3
"""Independent re-derivation of glv-llmcost's headline numbers.

Shares no code with glv_llmcost.py: it re-reads the 66 saved studionet receipts and the
price excerpts, rebuilds every number in data/headline.json its own way, and compares.

    python3 tools/glv-llmcost/verify.py          # exit 0 = every number reproduced
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

TOOL = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(TOOL))


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    problems = []
    head = json.load(open(os.path.join(TOOL, "data", "headline.json")))
    table = json.load(open(os.path.join(TOOL, "data", "prices.json")))
    inputs = json.load(open(os.path.join(TOOL, "data", "demo_inputs.json")))

    # 1. every price is quoted in its dated excerpt, and the excerpt is the one hashed
    for name, m in table["models"].items():
        src = os.path.join(TOOL, "data", m["source"])
        if sha(src) != m["source_sha256"]:
            problems.append("excerpt hash differs: " + m["source"])
        text = open(src).read()
        if "fetched_utc: 2026-12-04" not in text:
            problems.append("no fetch date in " + m["source"])
        for v in (m["in"], m["out"]):
            if not any(("$" + f % v) in text for f in ("%g", "%.2f", "%.3f", "%.4f")):
                problems.append("%s price %s not found in %s" % (name, v, m["source"]))

    # 2. the receipts are the ones the headline was computed from
    folder = os.path.join(KIT, inputs["source"])
    for f, h in inputs["files"].items():
        if sha(os.path.join(folder, f)) != h:
            problems.append("receipt changed: " + f)

    # 3. own price lookup: strip router/org prefixes, exact id match
    ids = {}
    for name, m in table["models"].items():
        for i in m["ids"]:
            ids[i] = name

    def key_of(label):
        s = label.lower()
        s = re.sub(r"^policy:(prd-)?", "", s)
        return ids.get(s.split("/")[-1])

    def unit_price(name, when):
        m = table["models"][name]
        f = 1.0
        if "peak" in m:
            hours = m["peak"]["utc_hours"]
            is_peak = when.weekday() <= 4 and any(lo <= when.hour < hi for lo, hi in hours)
            f = 1.0 if is_peak else m["peak"]["offpeak_factor"]
        return m["in"] * f, m["out"] * f

    seats = []          # (tx, mode, validator, contract, model, tin, tout, cost, fallback)
    slots = []          # (mode, cost incl. zero for idle)
    txinfo = {}
    validators, contracts, nseats = set(), set(), 0
    for f in sorted(inputs["files"]):
        tx = json.load(open(os.path.join(folder, f)))
        when = datetime.fromisoformat(tx["created_at"]).astimezone(timezone.utc)
        res = tx["consensus_history"]["consensus_results"]
        txinfo[tx["hash"]] = {"rounds": len(res), "appealed": bool(tx.get("appealed"))}
        contracts.add(tx["to_address"].lower())
        for rnd in res:
            leaders = rnd.get("leader_result") or []
            if isinstance(leaders, dict):
                leaders = [leaders]
            for r in leaders + (rnd.get("validator_results") or []):
                nseats += 1
                nc = r.get("node_config") or {}
                validators.add(nc.get("address", "").lower())
                primary = (nc.get("primary_model") or {}).get("model") or nc.get("model")
                toks = (((r.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
                c, tin, tout, models, fb = 0.0, 0, 0, set(), False
                for k, v in toks.items():
                    label = k.partition("/")[2]
                    name = key_of(label)
                    pin, pout = unit_price(name, when)
                    c += (v["input"] * pin + v["output"] * pout) / 1e6
                    tin += v["input"]
                    tout += v["output"]
                    models.add(name)
                    fb = fb or label != primary
                slots.append((r["mode"], c))
                if toks:
                    seats.append((tx["hash"], r["mode"], nc.get("address", "").lower(), tx["to_address"].lower(),
                                  "|".join(sorted(models)), tin, tout, c, fb))

    total = sum(s[7] for s in seats)
    per_model = {}
    for s in seats:
        e = per_model.setdefault(s[4], [0, 0.0, 0])
        e[0] += 1
        e[1] += s[7]
        e[2] += s[6]
    pv = {k: e[1] / e[0] for k, e in per_model.items()}
    dear, cheap = max(pv, key=pv.get), min(pv, key=pv.get)
    top2 = sorted(per_model, key=lambda k: -per_model[k][1])[:2]
    lead = [s[7] for s in seats if s[1] == "leader"]
    val = [s[7] for s in seats if s[1] == "validator"]

    # what-if, own arithmetic: cost of one tx = R(cL + N cV) + a(N+2)cV + a*0.5*(cL + (2N+1)cV)
    cL = sum(c for m, c in slots if m == "leader") / sum(1 for m, _ in slots if m == "leader")
    cV = sum(c for m, c in slots if m == "validator") / sum(1 for m, _ in slots if m == "validator")
    R = sum(t["rounds"] for t in txinfo.values()) / len(txinfo)
    N = 5

    def cost(a, n):
        return R * (cL + n * cV) + a * (n + 2) * cV + a * 0.5 * (cL + (2 * n + 1) * cV)

    # V01 = first validator address in sorted order; its mean vote against the network median
    first = sorted(validators)[0]
    mine = [s[7] for s in seats if s[2] == first]
    allc = sorted(s[7] for s in seats)
    mid = len(allc) // 2
    median = allc[mid] if len(allc) % 2 else (allc[mid - 1] + allc[mid]) / 2

    mine_v = {
        "transactions": len(txinfo), "seats": nseats, "billed_seats": len(seats),
        "validators": len(validators), "contracts": len(contracts),
        "fallback_seats": sum(1 for s in seats if s[8]),
        "blended_rate_per_1m": round(total / sum(s[5] + s[6] for s in seats) * 1e6, 3),
        "tokens_in_per_vote": round(sum(s[5] for s in seats) / len(seats)),
        "tokens_out_per_vote": round(sum(s[6] for s in seats) / len(seats)),
        "dearest_model": dear, "cheapest_model": cheap,
        "dearest_vs_cheapest_per_vote": round(pv[dear] / pv[cheap], 1),
        "top2_models": top2, "top2_spend_share": round(sum(per_model[k][1] for k in top2) / total, 3),
        "top2_vote_share": round(sum(per_model[k][0] for k in top2) / len(seats), 3),
        "qwen_vs_gptoss_per_vote": round(pv["qwen3.8-27b"] / pv["gpt-oss-120b"], 1),
        "qwen_out_per_vote": round(per_model["qwen3.8-27b"][2] / per_model["qwen3.8-27b"][0]),
        "gptoss_out_per_vote": round(per_model["gpt-oss-120b"][2] / per_model["gpt-oss-120b"][0]),
        "leader_vs_validator_billed_seat": round((sum(lead) / len(lead)) / (sum(val) / len(val)), 2),
        "rounds_per_tx": round(R, 3),
        "whatif_appeal_10": round(cost(0.10, N) / cost(0, N) - 1, 3),
        "whatif_appeal_25": round(cost(0.25, N) / cost(0, N) - 1, 3),
        "whatif_committee_7": round(cost(0, 7) / cost(0, N) - 1, 3),
        "v01_vs_network_median": round((sum(mine) / len(mine)) / median, 2),
        "price_table": table["version"],
    }
    for k, v in head.items():
        if mine_v.get(k) != v:
            problems.append("%s: headline %r, re-derived %r" % (k, v, mine_v.get(k)))
    for k in sorted(mine_v):
        print("%-34s %s" % (k, mine_v[k]))
    if problems:
        print("\nNOT VERIFIED:\n  " + "\n  ".join(problems))
        return 1
    print("\nVERIFIED: %d headline numbers re-derived independently; %d price excerpts and %d receipts hash-checked."
          % (len(head), len(table["models"]), len(inputs["files"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
