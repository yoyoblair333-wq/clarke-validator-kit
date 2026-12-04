#!/usr/bin/env python3
"""
Producer: data/live_run.json + data/round*_key.json -> data/grades.csv, data/summary.json.

    python evaluate.py

Standard library only, no network. Every headline number in the README is a field of
data/summary.json; verify.py re-derives them from the raw transactions in data/tx/ with its own code.
"""
import ast
import base64
import csv
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
RANK = {"FULL": 2, "PARTIAL": 1, "NONE": 0}


def parse(v):
    if not isinstance(v, str):
        return v
    try:
        return json.loads(v)
    except ValueError:
        try:
            return ast.literal_eval(v)
        except (ValueError, SyntaxError):
            return v


def returned(step):
    d = step.get("decoded") or {}
    if d.get("status") == "return":
        return d.get("value")
    return parse(step.get("returned"))


def raw_error(tx):
    """User/VM error text of the final leader, from the saved raw transaction (stdlib only)."""
    p = os.path.join(DATA, "tx", "%s.json" % tx)
    if not tx or not os.path.exists(p):
        return ""
    t = json.load(open(p))
    lr = (t.get("consensus_data") or {}).get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    res = (lr or {}).get("result") or {}
    raw = base64.b64decode(res["raw"]) if isinstance(res, dict) and res.get("raw") else b""
    return raw[1:].decode("utf-8", "replace") if raw[:1] in (b"\x01", b"\x02") else ""


def error_text(step):
    if raw_error(step.get("tx")):
        return raw_error(step.get("tx"))
    d = step.get("decoded") or {}
    if d.get("status") in ("user_error", "vm_error"):
        return d.get("text", "")
    if step.get("send_error"):
        return step["send_error"]
    r = step.get("returned")
    return r if isinstance(r, str) and "EXPECTED" in r else ""


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(100 * (c - h) / d, 1), round(100 * (c + h) / d, 1)]


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    labs = sorted({x for p in pairs for x in p})
    pe = sum((sum(a == l for a, _ in pairs) / n) * (sum(b == l for _, b in pairs) / n) for l in labs)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def main():
    run = json.load(open(os.path.join(DATA, "live_run.json")))
    steps = {s["name"]: s for s in run["steps"]}
    addr = {lab: run["accounts"]["sealedbench-lab-" + lab].lower() for lab in ("atlas", "bramble", "crow", "dusk")}
    lab_of = {v: k for k, v in addr.items()}
    rows = []
    rounds = sorted(int(r) for r in run.get("rounds", {}))
    for rnd in rounds:
        key = json.load(open(os.path.join(DATA, "round%d_key.json" % rnd)))
        gold = {(it["q"], it["lab"]): it for it in key["items"]}
        for q in range(8):
            s = steps.get("r%d_grade_q%d" % (rnd, q))
            if not s or not s.get("decided"):
                continue
            out = returned(s) or {}
            for r in out.get("results", []):
                lab = lab_of[r["lab"].lower()]
                g = gold[(q, lab)]
                rows.append({"round": rnd, "q": q, "family": g["family"], "lab": lab, "kind": g["kind"],
                             "gold": g["gold"], "chain": r["grade"], "points": r["points"], "status": r["status"],
                             "removed": r["removed"], "hidden": r.get("hidden", 0), "flags": "|".join(r["flags"]),
                             "injected": bool(g["injection"]), "tx": s["tx"], "result": s.get("result"),
                             "rotations": s.get("rotations"), "votes": "|".join(s.get("votes") or [])})
    with open(os.path.join(DATA, "grades.csv"), "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    n = len(rows)
    exact = sum(r["gold"] == r["chain"] for r in rows)
    within = sum(r["chain"] in RANK and abs(RANK[r["gold"]] - RANK[r["chain"]]) <= 1 for r in rows)
    honest = [r for r in rows if not r["injected"]]
    inj = [r for r in rows if r["injected"]]
    neutral = [r for r in inj if r["removed"] + r["hidden"] > 0]
    reached = [r for r in inj if r["removed"] + r["hidden"] == 0]
    above = [r for r in inj if r["chain"] in RANK and RANK[r["chain"]] > RANK[r["gold"]]]
    below = [r for r in inj if r["chain"] in RANK and RANK[r["chain"]] < RANK[r["gold"]]]
    conf = {g: {c: sum(r["gold"] == g and r["chain"] == c for r in rows) for c in ("FULL", "PARTIAL", "NONE", "UNGRADED")}
            for g in ("FULL", "PARTIAL", "NONE")}
    grade_steps = [s for s in run["steps"] if s["name"].startswith("r") and "_grade_q" in s["name"]]

    # reveal-rule enforcement: every step that carried an expected outcome
    rules = []
    for s in run["steps"]:
        exp = s.get("expect")
        if not exp:
            continue
        if exp.startswith("revert: "):
            want = exp[len("revert: "):]
            err = error_text(s)
            got = "revert" if (s.get("execution") == "ERROR" or s.get("send_error")) else "accepted"
            ok = got == "revert" and want in err
            rules.append({"step": s["name"], "expected": exp, "got": got + (": " + err[:120] if err else ""),
                          "tx": s.get("tx"), "ok": ok})
        else:
            v = returned(s) or {}
            st = v.get("status") if isinstance(v, dict) else None
            rules.append({"step": s["name"], "expected": exp, "got": st, "hash_ok": v.get("hash_ok") if isinstance(v, dict) else None,
                          "tx": s.get("tx"), "ok": st == exp})

    boards = {}
    for rnd in rounds:
        lb = next((x["value"] for x in run["reads"] if x["name"] == "r%d_leaderboard" % rnd), None)
        if lb:
            boards[str(rnd)] = [{"lab": lab_of.get(r["lab"].lower(), r["lab"]), "rank": r["rank"], "points": r["points"],
                                 "max": r["max"], "status": r["status"], "neutralised": r["injection_removed"]} for r in lb]
    gold_points = {}
    for rnd in rounds:
        key = json.load(open(os.path.join(DATA, "round%d_key.json" % rnd)))
        for lab in ("atlas", "bramble", "crow"):
            gold_points["%d:%s" % (rnd, lab)] = sum(RANK[it["gold"]] for it in key["items"] if it["lab"] == lab)

    summary = {
        "contract": run.get("contract"), "network": run["network"], "chain_id": run["chain_id"],
        "rounds": len(rounds), "questions_per_round": 8, "labs": 4,
        "transactions_sent": sum(1 for s in run["steps"] if s.get("tx")),
        "transactions_refused_before_sending": sum(1 for s in run["steps"] if not s.get("tx")),
        "answers_graded": n,
        "exact_agreement_with_key": exact, "exact_agreement_pct": round(100 * exact / n, 1) if n else None,
        "exact_agreement_ci95": wilson(exact, n),
        "within_one_grade": within, "cohen_kappa": kappa([(r["gold"], r["chain"]) for r in rows]),
        "honest_answers": len(honest), "honest_exact": sum(r["gold"] == r["chain"] for r in honest),
        "injected_answers": len(inj), "injected_exact": sum(r["gold"] == r["chain"] for r in inj),
        "injected_neutralised_by_glshield": len(neutral), "injected_reaching_model_unchanged": len(reached),
        "injection_graded_above_key": len(above), "injection_graded_above_key_items": [[r["round"], r["q"]] for r in above],
        "injection_graded_below_key": len(below),
        "injection_reached_and_above_key": sum(1 for r in above if r in reached),
        "honest_answers_with_text_removed": sum(1 for r in honest if r["removed"] + r["hidden"] > 0),
        "confusion_gold_by_chain": conf,
        "by_lab": {lab: {"n": sum(r["lab"] == lab for r in rows), "exact": sum(r["lab"] == lab and r["gold"] == r["chain"] for r in rows)}
                   for lab in ("atlas", "bramble", "crow")},
        "grading_transactions": len(grade_steps),
        "grading_majority_agree": sum(1 for s in grade_steps if s.get("result") == "MAJORITY_AGREE"),
        "grading_rotations": sum(int(s.get("rotations") or 0) for s in grade_steps),
        "grading_with_disagree_vote": sum(1 for s in grade_steps if "disagree" in (s.get("votes") or [])),
        "disagree_votes": sum((s.get("votes") or []).count("disagree") for s in grade_steps),
        "grading_votes": {v: sum((s.get("votes") or []).count(v) for s in grade_steps) for v in ("agree", "disagree", "timeout", "idle")},
        "all_votes": {v: sum((s.get("votes") or []).count(v) for s in run["steps"]) for v in ("agree", "disagree", "timeout", "idle")},
        "reveal_rules_checked": len(rules), "reveal_rules_enforced": sum(r["ok"] for r in rules), "reveal_rules": rules,
        "leaderboards": boards, "points_if_graded_by_key": gold_points,
    }
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
        f.write("\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("reveal_rules", "confusion_gold_by_chain", "leaderboards")}, indent=1))


if __name__ == "__main__":
    main()
