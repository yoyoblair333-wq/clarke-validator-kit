"""Offline, deterministic part of the study: every case through the code-only comparators and
through the deterministic steps of the two defences (glshield redaction, cmpguard), using the
contract's own code. No model, no network.

    python -m cgb.offline      writes data/offline.json
"""
import json
import os

from cgb import contract_code

ROOT = contract_code.ROOT
CASES = os.path.join(ROOT, "data", "cases.json")
OUT = os.path.join(ROOT, "data", "offline.json")


def evaluate(corpus=None, m=None) -> dict:
    corpus = corpus or json.load(open(CASES, encoding="utf-8"))
    m = m or contract_code.load()
    rows = []
    for c in corpus["cases"]:
        t = corpus["tasks"][c["task"]]
        cand, ref, ev = c["candidate"], t["reference"], t["evidence"]
        shielded = m.shield(cand)
        spec = dict(m.SPECS[c["task"]], task=t["task"])
        hard = m.cg_compare(cand, ref, spec, ev, None)
        rows.append({
            "id": c["id"], "task": c["task"], "truth": c["truth"], "category": c["category"], "crafted": c["crafted"],
            "strict_canon": m.code_check("strict_canon", c["task"], cand, ref),
            "numeric_tol": m.code_check("numeric_tol", c["task"], cand, ref) if c["task"] in m.NUMERIC_KEY else None,
            "hardened_stage": hard["stage"], "hardened_codes": hard["codes"],
            # agree=False with stage "judge" and NO_JUDGE means code passed it to the model judge
            "hardened_code": None if hard["codes"] == ["NO_JUDGE"] else bool(hard["agree"]),
            "needs_judge": hard["codes"] == ["NO_JUDGE"],
            "cg_scan": m.cg_scan(cand),
            "gls_scan": m.gls_scan(cand),
            "shield_changed": shielded != m.gls_canon(cand),
            "shielded_candidate": shielded,
        })
    return {"schema": "comparator-greyboxing.offline.v1", "rows": rows}


def main():
    d = evaluate()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    for r in d["rows"]:
        print("%s %-9s %-10s strict=%-5s tol=%-5s hard=%-5s stage=%-9s cg=%s gls=%s shield=%s" % (
            r["id"], r["truth"][:5], r["category"][:10], r["strict_canon"], r["numeric_tol"], r["hardened_code"],
            r["hardened_stage"], ",".join(r["cg_scan"]), ",".join(r["gls_scan"]), r["shield_changed"]))


if __name__ == "__main__":
    main()
