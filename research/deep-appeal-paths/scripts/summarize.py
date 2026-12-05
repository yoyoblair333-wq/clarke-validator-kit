#!/usr/bin/env python3
"""results/summary.json: the scenario table and the H1-H3 verdicts, by the rules frozen in PREREG.md.

    SIM=<simulator checkout at 101c31e> python3 scripts/summarize.py [--write]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, import_to_sim, write_json  # noqa: E402
import compare_deep  # noqa: E402

PLAN = json.load(open(os.path.join(ROOT, "prereg", "plan.json")))
JURY = {"APPEAL_VALIDATOR_SUCCESSFUL", "APPEAL_VALIDATOR_UNSUCCESSFUL"}
VPR = (5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193, 383, 385, 767, 769)


def summarize():
    to_sim = import_to_sim()
    runs = json.load(open(os.path.join(ROOT, "data", "runs.json"))) if os.path.exists(os.path.join(ROOT, "data", "runs.json")) else {}
    role_of = {v.lower(): k for k, v in (runs.get("accounts") or {}).items()}
    rows = {}
    for spec in PLAN["scenarios"]:
        name = spec["name"]
        p = os.path.join(ROOT, "data", "scenarios", f"{name}.json")
        if not os.path.exists(p):
            rows[name] = {"produced": None, "status": "not run"}
            continue
        m = json.load(open(p))
        tries = sorted(f[:-5] for f in os.listdir(os.path.join(ROOT, "data", "scenarios")) if f.startswith(name + "_try"))
        row = {"tries": tries, "qualifying_try": m.get("qualifying_try"), "produced": bool(m.get("qualifying_try")),
               "note": m.get("note")}
        if row["produced"]:
            tx = json.load(open(os.path.join(ROOT, "data", "raw", m["qualifying_try"] + ".json")))
            c = compare_deep.compare_record(tx, to_sim)
            row.update({"tx": tx["hash"], "attempts": c["attempts"], "match": c["match"],
                        "rounds_compared": c.get("rounds_compared"), "rounds_matching": c.get("rounds_matching"),
                        "appeals": [{"network_bond": (a["network"] or {}).get("bond"), "sim_bond": a["sim_bond"],
                                     "network_payout": (a["network"] or {}).get("payout"), "sim_payout": a["sim_payout"],
                                     "sim_label": a["sim_label"], "appealer_role": role_of.get((a["network"] or {}).get("appealer", ""))}
                                    for a in c.get("appeals", [])],
                        "sequence_match": c.get("sequence_match"), "sequence": c.get("sequence"),
                        "rounds": [{k: x[k] for k in ("round", "network", "network_rule", "sim", "sim_label", "match")} for x in c.get("rounds", [])],
                        "labels": c.get("labels")})
            if name == "D5":
                f = compare_deep.funders(tx, to_sim)
                row["funders"] = None if f is None else {"rows": f.get("rows"), "match": f.get("match"), "error": f.get("error")}
            if name == "D3":
                row["h2"] = h2(tx, c)
        rows[name] = row
    v = {}
    h1 = [rows[n] for n in ("D1", "D2", "D4") if rows.get(n, {}).get("produced")]
    v["H1"] = "not testable (no H1 scenario produced)" if not h1 else ("supported" if all(r["match"] for r in h1) else "not supported")
    d3 = rows.get("D3", {})
    v["H2"] = "not testable (D3 not produced)" if not d3.get("produced") else ("supported" if d3["h2"]["all"] else "not supported")
    d5 = rows.get("D5", {})
    v["H3"] = "not testable (D5 not produced)" if not d5.get("produced") else (
        "not testable (" + str(d5["funders"].get("error")) + ")" if d5.get("funders") and d5["funders"].get("error") else
        ("supported" if d5.get("funders") and d5["funders"]["match"] else "not supported"))
    ctrl = {n: rows.get(n, {}).get("match") for n in ("S06r", "S07r")}
    return {"scenarios": rows, "verdicts": v, "live_controls_match": ctrl}


def h2(tx, c):
    last = c["appeals"][-1] if c["appeals"] else None
    out = {"jury_label_is_validator_jury": bool(last and last["sim_label"] in JURY)}
    if last and last["network"]:
        bonds = tx["data"]["fee_accounting"].get("appeal_bonds") or []
        b = bonds[-1] if bonds else {}
        V = int(tx["data"]["fee_accounting"]["fees_distribution"]["validatorTimeunitsAllocation"])
        ar = int(b.get("appealRound", 0))
        sched = VPR[min(ar, len(VPR) - 1)] if ar else None
        out["network_bond"] = last["network"]["bond"]
        out["sim_bond"] = last["sim_bond"]
        out["scheduled_jury_bond"] = sched * V if sched else None
        out["bond_rule"] = last["network"]["bond"] == last["sim_bond"] == out["scheduled_jury_bond"]
        ok = last["network"]["status"] == "successful"
        out["payout_rule"] = last["network"]["payout"] == last["sim_payout"] == (last["network"]["bond"] * 5 // 2 if ok else 0)
    out["rounds_rule"] = all(r["match"] for r in c.get("rounds", []))
    out["all"] = all(out.get(k) for k in ("jury_label_is_validator_jury", "bond_rule", "payout_rule", "rounds_rule"))
    return out


def main():
    s = summarize()
    print(json.dumps(s["verdicts"]), json.dumps({k: v.get("produced") for k, v in s["scenarios"].items()}))
    if "--write" in sys.argv:
        write_json(os.path.join(ROOT, "results", "summary.json"), s)
    return s


if __name__ == "__main__":
    main()
