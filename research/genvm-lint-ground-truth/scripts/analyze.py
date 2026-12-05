"""Classify runtime outcomes and compute the per-rule confusion matrix (PREREG.md sections 4-6). Stdlib only.

python3 -I scripts/analyze.py            -> writes data/outcomes.json and data/matrix.json
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OK_STATUS = ("ACCEPTED", "FINALIZED")
BAD = ("DEPLOY_REFUSED", "DIVERGED", "CALL_FAILED", "WRONG_ERROR", "EFFECT_MISSING")
GOOD = ("RUNS_OK", "USER_ERROR_OK")
DIVERGENT_VOTES = ("disagree", "deterministic_violation")

# The 35 codes genvm-linter 0.11.1-rc.2 can emit (PREREG.md section 2).
RULES = ["E000", "E001", "E010", "E011", "E012", "E013", "E014", "E015", "E016", "E017", "E018", "E019",
         "E021", "E022", "E023", "E024", "E025", "E026", "E100", "E101", "E102", "E103", "E104", "E105",
         "E106", "E107", "GL-S03", "W000", "W001", "W002", "W004", "W010", "W011", "W020", "W106"]
NOT_TESTABLE = {"E000": "output fallback when a finding has no code; every producer sets one",
                "W000": "output fallback when a finding has no code; every producer sets one",
                "E100": "file not found (property of the command line, not of a contract)",
                "E101": "SDK bundle could not be loaded (property of the linter's environment)"}
# Codes that share a hazard family with another code: the family of E102 is E001's (both = syntax error).
FAMILY_ALIAS = {"E102": "E001"}


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def tx_ok(tx):
    # consensus_data.leader_receipt holds the leader's execution (mode "leader") and the leader node's own
    # validation pass (mode "validator", often "cancelled after quorum"); only the former is the leader.
    leaders = [r for r in tx.get("leader", []) if r.get("mode") == "leader"] if tx else []
    return bool(tx) and not tx.get("rpc_error") and tx.get("status") in OK_STATUS and bool(leaders) and \
        all(r.get("execution_result") == "SUCCESS" for r in leaders) and \
        tx.get("exec") == "FINISHED_WITH_RETURN"


def tx_inconclusive(tx):
    return bool(tx) and (tx.get("timed_out_waiting") or tx.get("status") in ("LEADER_TIMEOUT", "VALIDATORS_TIMEOUT"))


def divergent(tx):
    if not tx or tx.get("rpc_error"):
        return False
    if tx.get("status") == "UNDETERMINED":
        return True
    return any(v in DIVERGENT_VOTES for v in (tx.get("votes") or {}).values())


def text_of(tx):
    parts = []
    for r in tx.get("leader", []) + tx.get("validators", []):
        for k in ("result_text", "stderr", "error_description", "raw_error"):
            if r.get(k):
                parts.append(str(r[k]))
    if tx.get("rpc_error"):
        parts.append(tx["rpc_error"])
    return "\n".join(parts)


def view_matches(exp, view):
    if not view or not view.get("ok"):
        return False
    v = view.get("value")
    if exp == "@any":
        return True
    if exp == "@changed":
        return str(v) != "init"
    if exp == "@nonempty":
        return v not in (None, "", {}, [], "{}")
    return str(v) == str(exp)


def classify(case, rt):
    """Return (class, reason). Order: INCONCLUSIVE, DEPLOY_REFUSED, DIVERGED, call checks, effect."""
    d = rt.get("deploy") or {}
    txs = [d] + rt.get("calls", [])
    if any(tx_inconclusive(t) for t in txs):
        return "INCONCLUSIVE", "a transaction timed out or did not reach a final status"
    if not tx_ok(d):
        return "DEPLOY_REFUSED", ("rpc: " + d["rpc_error"][:200]) if d.get("rpc_error") else \
            f"deploy status={d.get('status')} exec={d.get('exec')}"
    if any(divergent(t) for t in txs):
        return "DIVERGED", "a validator voted disagree/deterministic_violation or the tx was UNDETERMINED"
    if len(rt.get("calls", [])) != len(case["calls"]):
        return "INCONCLUSIVE", "not all calls were sent"
    for t in rt.get("calls", []):
        if case["expect"] == "success" and not tx_ok(t):
            return "CALL_FAILED", f"{t.get('fn')}: status={t.get('status')} exec={t.get('exec')} " + \
                (t.get("rpc_error") or "")[:200]
        if case["expect"] == "user_error":
            if tx_ok(t):
                return "WRONG_ERROR", f"{t.get('fn')} succeeded but an error was expected"
            if case["marker"] not in text_of(t):
                return "WRONG_ERROR", f"{t.get('fn')} failed but the message '{case['marker']}' is not in the receipt"
    if case["view"]["fn"] and not view_matches(case["view"]["expect"], rt.get("view")):
        return "EFFECT_MISSING", f"view {case['view']['fn']}() = {rt.get('view')} expected {case['view']['expect']}"
    return ("USER_ERROR_OK" if case["expect"] == "user_error" else "RUNS_OK"), "as expected"


def load(supplementary=False, lint_name="lint_verdicts.json"):
    cases = json.load(open(os.path.join(ROOT, "corpus", "cases.json")))["cases"]
    lint = json.load(open(os.path.join(ROOT, "data", lint_name)))["cases"]
    rt = {}
    for c in cases:
        src = "W001-requests" if c["id"] == "E103-import-missing" else c["id"]
        p = os.path.join(ROOT, "data", "runtime", src + ".json")
        sp = os.path.join(ROOT, "data", "runtime_supplementary", src + ".json")
        if supplementary and os.path.exists(sp):
            p = sp
        rt[c["id"]] = json.load(open(p)) if os.path.exists(p) else None
    return cases, lint, rt


def compute(supplementary=False, lint_name="lint_verdicts.json"):
    cases, lint, rt = load(supplementary, lint_name)
    outcomes = {}
    for c in cases:
        if rt[c["id"]] is None:
            outcomes[c["id"]] = {"class": "NOT_RUN", "reason": "no runtime record"}
        else:
            k, why = classify(c, rt[c["id"]])
            outcomes[c["id"]] = {"class": k, "reason": why}
        outcomes[c["id"]].update({"family": c["family"], "role": c["role"], "codes": lint[c["id"]]["codes"],
                                  "blocking": lint[c["id"]]["blocking"], "prediction": c["prediction"]})
    scored = {i: o for i, o in outcomes.items() if o["class"] in BAD + GOOD}
    bad = {i for i, o in scored.items() if o["class"] in BAD}
    rules = {}
    for r in RULES:
        fam = FAMILY_ALIAS.get(r, r)
        flagged = {i for i, o in scored.items() if r in o["codes"]}
        famset = {i for i, o in scored.items() if o["family"] == fam}
        tp, fp = sorted(flagged & bad), sorted(flagged - bad)
        fam_bad = famset & bad
        fn = sorted(fam_bad - flagged)
        tpf = sorted(fam_bad & flagged)
        row = {"flagged": len(flagged), "tp": tp, "fp": fp, "fn": fn, "family_cases": len(famset),
               "family_bad": len(fam_bad),
               "precision": round(len(tp) / len(flagged), 4) if flagged else None,
               "precision_ci95": wilson(len(tp), len(flagged)),
               "recall": round(len(tpf) / len(fam_bad), 4) if fam_bad else None,
               "recall_ci95": wilson(len(tpf), len(fam_bad))}
        if r in NOT_TESTABLE:
            row["verdict"] = "NOT_TESTABLE"
            row["why"] = NOT_TESTABLE[r]
        elif not flagged and not fam_bad:
            row["verdict"] = "NOT_EXERCISED"
        elif fp and fn:
            row["verdict"] = "STRICTER_AND_MISSES"
        elif fp:
            row["verdict"] = "STRICTER_THAN_RUNTIME"
        elif fn:
            row["verdict"] = "MISSES"
        else:
            row["verdict"] = "CONFORMS"
        rules[r] = row
    gap_bad = sorted(i for i in bad if outcomes[i]["family"] == "GAP")

    def overall(pred):
        flagged = {i for i, o in scored.items() if pred(o)}
        tp = len(flagged & bad)
        return {"flagged": len(flagged), "tp": tp, "fp": len(flagged - bad), "fn": len(bad - flagged),
                "tn": len(set(scored) - flagged - bad),
                "precision": round(tp / len(flagged), 4) if flagged else None, "precision_ci95": wilson(tp, len(flagged)),
                "recall": round(tp / len(bad), 4) if bad else None, "recall_ci95": wilson(tp, len(bad))}
    summary = {
        "cases": len(cases), "scored": len(scored), "runtime_bad": len(bad),
        "class_counts": {k: sum(1 for o in outcomes.values() if o["class"] == k)
                         for k in BAD + GOOD + ("INCONCLUSIVE", "NOT_RUN")},
        "overall_blocking": overall(lambda o: o["blocking"]),
        "overall_any_finding": overall(lambda o: bool(o["codes"])),
        "gap_runtime_bad": gap_bad,
        "verdict_counts": {v: sum(1 for x in rules.values() if x["verdict"] == v) for v in
                           ("CONFORMS", "STRICTER_THAN_RUNTIME", "MISSES", "STRICTER_AND_MISSES", "NOT_EXERCISED",
                            "NOT_TESTABLE")},
    }
    return outcomes, rules, summary


def main():
    outcomes, rules, summary = compute()
    o2, r2, s2 = compute(supplementary=True)
    summary["sensitivity_S1"] = {
        "what": "supplementary records (data/runtime_supplementary/) replace the pre-registered ones",
        "changed_cases": {i: [outcomes[i]["class"], o2[i]["class"]] for i in outcomes if outcomes[i]["class"] != o2[i]["class"]},
        "changed_verdicts": {r: [rules[r]["verdict"], r2[r]["verdict"]] for r in rules if rules[r]["verdict"] != r2[r]["verdict"]},
        "overall_blocking": s2["overall_blocking"], "overall_any_finding": s2["overall_any_finding"]}
    with open(os.path.join(ROOT, "data", "outcomes.json"), "w") as f:
        json.dump(outcomes, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(os.path.join(ROOT, "data", "matrix.json"), "w") as f:
        json.dump({"summary": summary, "rules": rules}, f, indent=1, sort_keys=True)
        f.write("\n")
    if os.path.exists(os.path.join(ROOT, "data", "lint_verdicts_patched.json")):
        # Post-hoc: the patched linter (patch/) scored against the same runtime records.
        op, rp, sp = compute(lint_name="lint_verdicts_patched.json")
        with open(os.path.join(ROOT, "data", "matrix_patched.json"), "w") as f:
            json.dump({"summary": sp, "rules": rp, "codes_changed": {
                i: [outcomes[i]["codes"], op[i]["codes"]] for i in outcomes if outcomes[i]["codes"] != op[i]["codes"]}},
                f, indent=1, sort_keys=True)
            f.write("\n")
    print(json.dumps(summary, indent=1))
    for r, x in rules.items():
        print(f"{r:7s} {x['verdict']:22s} flagged={x['flagged']:3d} TP={len(x['tp']):3d} FP={len(x['fp']):3d} "
              f"FN={len(x['fn']):2d} P={x['precision']} R={x['recall']}")


if __name__ == "__main__":
    main()
