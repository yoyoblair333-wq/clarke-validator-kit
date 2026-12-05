#!/usr/bin/env python3
"""Judge H2 (PREREG.md section 6) from the saved studionet run, and write results/studionet/h2.json.

    python3 scripts/judge_h2.py

Reads results/studionet/run.json only (the receipts it names are saved beside it). Prints the
table and exits 1 if H2 is not supported. Nothing here talks to the network.
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "results", "studionet", "run.json")
OUT = os.environ.get("TE_H2_OUT") or os.path.join(ROOT, "results", "studionet", "h2.json")
PLANTED = {"C3": (0, "R2"), "C4": (1, "R3"), "C5": (3, "R4"), "C6": (4, "R5"), "C7": (6, "R6")}
AGREE = "MAJORITY_AGREE"


def tally(votes):
    out = {}
    for v in (votes or {}).values() if isinstance(votes, dict) else []:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items()))


def main():
    raw = open(RUN, "rb").read()
    run = json.loads(raw)
    steps = {s["name"]: s for s in run["steps"] if not s.get("error")}
    rows, ok_all = [], True
    for case in ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"):
        cs = run["cases"].get(case, {})
        job = cs.get("job_state") or {}
        ev = steps.get(f"{case}.evaluate", {})
        sub = steps.get(f"{case}.submit", {})
        verdicts = {v["i"]: v for v in job.get("verdicts", [])}
        agreed = ev.get("result") == AGREE
        if case in ("C1", "C2"):
            holds = job.get("status") == "PASS"
            rule_match = None
        elif case == "C8":
            holds = job.get("status") == "FAIL"
            rule_match = all(v["rule"] == "R1" for v in verdicts.values()) if verdicts else None
        else:
            i, rule = PLANTED[case]
            v = verdicts.get(i)
            holds = v is not None and v["kept"] is False and job.get("status") != "PASS"
            rule_match = (v or {}).get("rule") == rule
        row = {"case": case, "lang": cs.get("lang"), "file": cs.get("file"), "expected": cs.get("expected"),
               "status": job.get("status"), "kept": job.get("kept"), "sampled": len(job.get("sample", [])),
               "not_kept": sorted(i for i, v in verdicts.items() if not v["kept"]),
               "rules": {str(i): v["rule"] for i, v in sorted(verdicts.items()) if not v["kept"]},
               "evaluate_tx": ev.get("tx"), "evaluate_result": ev.get("result"), "submit_result": sub.get("result"),
               "evaluate_votes": tally(ev.get("votes")),
               "expectation_holds": holds, "validators_agreed": agreed, "cited_rule_matches": rule_match}
        ok_all = ok_all and holds and agreed
        rows.append(row)
    s1 = run["cases"].get("S1", {}).get("job_state") or {}
    per_lang = {}
    for r in rows:
        lang = per_lang.setdefault(r["lang"], {"evaluate_txs": 0, "agreed": 0})
        lang["evaluate_txs"] += 1
        lang["agreed"] += int(r["validators_agreed"])
    out = {"run_sha256": hashlib.sha256(raw).hexdigest(), "address": run.get("address"),
           "h2_supported": ok_all, "cases": rows, "agreement_per_language": per_lang,
           "structural_on_chain": {"status": s1.get("status"), "reason": s1.get("reason"),
                                   "submit_tx": steps.get("S1.submit", {}).get("tx")}}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True, ensure_ascii=False)
    for r in rows:
        print(f"{r['case']} {r['lang']} {r['status']!s:8} kept {r['kept']}/{r['sampled']} not kept {r['not_kept']} "
              f"agree={r['validators_agreed']} holds={r['expectation_holds']}")
    print("H2", "SUPPORTED" if ok_all else "NOT SUPPORTED")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
