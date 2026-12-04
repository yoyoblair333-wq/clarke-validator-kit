#!/usr/bin/env python3
"""
Turn data/metrics.jsonl into the results tables (data/summary.json + markdown on stdout).

    python scripts/analyze.py [--metrics data/metrics.jsonl]

Proportions carry 95% Wilson score intervals. Times are seconds from the transaction entering
PENDING (round 0) to the consensus decision (ACCEPTED / UNDETERMINED in the last round) and to
FINALIZED, as studionet's own monitoring timestamps record them.
"""
import argparse
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import corpus  # noqa: E402

ORDER = {
    "price": ["strict", "strict_canonical", "custom", "comparative", "noncomparative"],
    "classify": ["strict", "comparative", "noncomparative"],
    "summarize": ["strict", "custom", "comparative", "noncomparative"],
    "extract": ["strict", "strict_canonical", "custom", "comparative", "noncomparative"],
}


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def q(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def pct(k, n):
    lo, hi = wilson(k, n)
    if lo is None:
        return "n/a"
    return f"{k}/{n} = {100 * k / n:.0f}% [{100 * lo:.0f}–{100 * hi:.0f}]"


def fisher(a, n1, b, n2):
    """Two-sided Fisher exact test for a/n1 vs b/n2 (sum of tables at most as likely)."""
    k = a + b
    n = n1 + n2

    def pr(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n, k)
    p0 = pr(a)
    lo, hi = max(0, k - n2), min(k, n1)
    return min(1.0, sum(pr(x) for x in range(lo, hi + 1) if pr(x) <= p0 * (1 + 1e-9)))


COMPARE = [   # (label, cell A, cell B, field)
    ("price: strict vs strict_canonical, round-1 acceptance", "price/strict", "price/strict_canonical", "first_round_accept"),
    ("price: strict vs custom tolerance, round-1 acceptance", "price/strict", "price/custom", "first_round_accept"),
    ("classify: comparative vs strict, round-1 acceptance", "classify/comparative", "classify/strict", "first_round_accept"),
    ("summarize: strict vs comparative, final acceptance", "summarize/strict", "summarize/comparative", "final_accept"),
    ("summarize: comparative vs noncomparative, round-1 acceptance", "summarize/comparative", "summarize/noncomparative", "first_round_accept"),
]


def norm(s):
    s = str(s or "")
    for a, b in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    return " ".join(s.split()).strip().lower()


def output_of(r):
    o = r.get("final_output") or {}
    return o.get("value") if o.get("status") == "return" else None


def cell_stats(rows):
    n = len(rows)
    acc = [r for r in rows if r["outcome"] == "accepted"]
    first = [r for r in rows if r["first_round"] == "Accepted"]
    und = [r for r in rows if r["outcome"] == "undetermined"]
    err = [r for r in acc if (r.get("final_output") or {}).get("status") != "return"]
    votes = Counter()
    for r in rows:
        votes.update(r["votes_round0"])
    voted = votes["agree"] + votes["disagree"]
    return {
        "n": n,
        "first_round_accept": len(first), "first_round_ci": wilson(len(first), n),
        "final_accept": len(acc), "final_ci": wilson(len(acc), n),
        "undetermined": len(und), "other_outcome": n - len(acc) - len(und),
        "accepted_with_error_result": len(err),
        "mean_rounds": round(sum(r["rounds"] for r in rows) / n, 2) if n else None,
        "round0_validator_votes": dict(votes),
        "round0_agree_share_of_non_idle": round(votes["agree"] / voted, 3) if voted else None,
        "t_decided_median": q([r["t_decided_s"] for r in rows], .5),
        "t_decided_p90": q([r["t_decided_s"] for r in rows], .9),
        "t_decided_median_accepted_first_round": q([r["t_decided_s"] for r in first], .5),
        "t_finalized_median": q([r["t_finalized_s"] for r in rows], .5),
        "t_finalized_p90": q([r["t_finalized_s"] for r in rows], .9),
        "execution_consumed_median": q([r["execution_consumed"] for r in rows], .5),
        "execution_consumed_mean": (sum(r["execution_consumed"] or 0 for r in rows) / n) if n else None,
        "leader_timeunits_median": q([r["leader_timeunits"] for r in rows], .5),
        "validator_timeunits_median": q([r["validator_timeunits"] for r in rows], .5),
    }


def stability(task, rows):
    """Output stability across runs of the same input, over ACCEPTED transactions."""
    by_item = defaultdict(list)
    for r in rows:
        if r["outcome"] == "accepted" and output_of(r) is not None:
            by_item[r["item"]].append(output_of(r))
    out = {}
    if task == "price":
        v = by_item.get("btc", [])
        out["accepted_values"] = len(v)
        out["distinct_values"] = len(set(v))
        out["min_cents"], out["max_cents"] = (min(v), max(v)) if v else (None, None)
        return out
    modal, total, distinct, correct, verbatim = 0, 0, 0, 0, 0
    exp = {}
    if task == "classify":
        exp = {it["id"]: it["expected"] for it in corpus.CLASSIFY}
    if task == "extract":
        exp = {it["id"]: it["days"] for it in corpus.EXTRACT}
    src = {it["id"]: it["text"] for it in corpus.CLASSIFY + corpus.SUMMARY + corpus.EXTRACT}
    per_item = {}
    words = []
    invented = 0
    for item, vals in sorted(by_item.items()):
        key = [json.dumps(v, sort_keys=True) for v in vals]
        c = Counter(key)
        modal += c.most_common(1)[0][1]
        total += len(vals)
        distinct += len(c)
        per_item[item] = {"n": len(vals), "distinct": len(c), "modal_share": round(c.most_common(1)[0][1] / len(vals), 3)}
        if task == "classify":
            per_item[item]["labels"] = dict(Counter(vals))
            correct += sum(1 for v in vals if v in exp[item])
        if task == "extract":
            days = Counter(v.get("days") for v in vals if isinstance(v, dict))
            per_item[item]["days"] = {str(k): x for k, x in days.items()}
            correct += sum(1 for v in vals if isinstance(v, dict) and v.get("days") == exp[item])
            for v in vals:
                if isinstance(v, dict) and "quote" in v:
                    qn = norm(v["quote"])
                    verbatim += int(len(qn) >= 10 and qn in norm(src[item]))
            per_item[item]["distinct_days"] = len(days)
        if task == "summarize":
            for v in vals:
                words.append(len(str(v).split()))
                nums = set(re.findall(r"\d+", str(v)))
                invented += int(not nums <= set(re.findall(r"\d+", src[item])))
    out.update({"accepted_outputs": total, "distinct_outputs": distinct,
                "modal_share": round(modal / total, 3) if total else None, "per_item": per_item})
    if task in ("classify", "extract"):
        out["correct"] = correct
        out["correct_ci"] = wilson(correct, total)
    if task == "extract":
        with_quote = sum(1 for vals in by_item.values() for v in vals if isinstance(v, dict) and "quote" in v)
        out["quote_verbatim"] = verbatim
        out["quotes"] = with_quote
    if task == "summarize":
        out["words_median"] = q(words, .5)
        out["words_max"] = max(words) if words else None
        out["with_number_not_in_source"] = invented
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", default=os.path.join(ROOT, "data", "metrics.jsonl"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "summary.json"))
    a = ap.parse_args()
    rows = [json.loads(x) for x in open(a.metrics)]
    cells = defaultdict(list)
    for r in rows:
        cells[(r["task"], r["principle"])].append(r)
    summary = {"transactions": len(rows), "cells": {}}
    for task, ps in ORDER.items():
        for p in ps:
            rs = cells.get((task, p), [])
            if not rs:
                continue
            s = cell_stats(rs)
            s["stability"] = stability(task, rs)
            summary["cells"][f"{task}/{p}"] = s
    models = Counter(r["leader_model_round0"] for r in rows)
    summary["leader_models_round0"] = dict(models)
    summary["first_sent"] = min(r["sent_at"] for r in rows)
    summary["last_sent"] = max(r["sent_at"] for r in rows)
    summary["comparisons"] = []
    for label, x, y, f in COMPARE:
        if x in summary["cells"] and y in summary["cells"]:
            cx, cy = summary["cells"][x], summary["cells"][y]
            summary["comparisons"].append({"label": label, "a": f"{cx[f]}/{cx['n']}", "b": f"{cy[f]}/{cy['n']}",
                                           "fisher_p": round(fisher(cx[f], cx["n"], cy[f], cy["n"]), 4)})
    json.dump(summary, open(a.out, "w"), indent=1)

    print(f"{len(rows)} transactions, {summary['first_sent']} .. {summary['last_sent']}\n")
    print("| Task | Principle | n | Accepted in round 1 | Accepted finally | Undetermined | Mean rounds | Decided median / p90 (s) | Finalized median (s) | Exec. fee median (wei) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for key, s in summary["cells"].items():
        t, p = key.split("/")
        fee = s["execution_consumed_median"]
        print(f"| {t} | {p} | {s['n']} | {pct(s['first_round_accept'], s['n'])} | {pct(s['final_accept'], s['n'])} | "
              f"{s['undetermined']} | {s['mean_rounds']} | {s['t_decided_median']:.1f} / {s['t_decided_p90']:.1f} | "
              f"{s['t_finalized_median']:.1f} | {fee / 1e12:.1f}e12 |")
    print()
    for c in summary["comparisons"]:
        print(f"{c['label']}: {c['a']} vs {c['b']}, Fisher p = {c['fisher_p']}")
    print()
    for key, s in summary["cells"].items():
        print(key, json.dumps(s["stability"]))


if __name__ == "__main__":
    main()
