"""Run the whole study from saved files: python -m settlement.run [--rebuild-inputs] [--no-charts]."""
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict

from . import collected, inputs, policy, risk

OUT = inputs.HERE / "results"
CHARTS = inputs.HERE / "charts"
POLICY = inputs.HERE / "policy" / "settlement-policy.v1.json"
COLLECTED = inputs.HERE / "data" / "collected"


def pct(x: float) -> str:
    if x == 0:
        return "0"
    if x < 0.0001:
        return f"{100 * x:.4f}%"
    return f"{100 * x:.3f}%" if x < 0.01 else f"{100 * x:.2f}%"


def one_in(x: float) -> str:
    return "never observed" if x == 0 else f"1 in {round(1 / x):,}"


def cohort_block(inp, cohort):
    return {"cohort": cohort, "overturn": risk.overturn_rates(inp, cohort),
            "timing": risk.appeal_timing_summary(cohort),
            "residual": [asdict(r) for r in risk.residual_table(inp, cohort)],
            "curves": risk.curves(cohort)}


def risk_table_md(rows) -> str:
    lines = ["| Wait after acceptance (no appeal seen) | Appeals filed later | P(appeal later), 95% upper | P(change), planning bound | P(change) if every late appeal won |",
             "|---|---:|---:|---:|---:|"]
    for r in rows:
        w = "0 (act on Accepted)" if r["wait_s"] == 0 else (f"{r['wait_s']} s" if r["wait_s"] < 60 else
                                                             ("window closes" if r["wait_s"] == 1799 else f"{r['wait_s'] // 60} min"))
        lines.append(f"| {w} | {r['appeals_later']} of {r['at_risk']:,} | {pct(r['p_appeal_later_u95'])} | "
                     f"{pct(r['p_change_planning'])} ({one_in(r['p_change_planning'])}) | {pct(r['p_change_worst'])} |")
    lines.append("| **Finalized** | none possible | 0 | 0 | 0 |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild-inputs", action="store_true")
    ap.add_argument("--no-charts", action="store_true")
    a = ap.parse_args(argv)
    inp = inputs.load(rebuild=a.rebuild_inputs)
    acc, neg = risk.accepted_cohort(inp), risk.no_result_cohort(inp)
    pol = policy.build(inp)
    summary = {
        "accepted": {**cohort_block(inp, acc), "n": acc["n"]},
        "no_result": {**cohort_block(inp, neg), "n": neg["n"]},
        "worst_cases": risk.worst_cases(inp),
        "studionet_window_check": risk.studionet_check(inp),
        "formal_model_safety": inp["formal_model_safety"],
        "jury_capture_7_seat_appeal": inp["jury_capture_7_seat_appeal"],
        "policy_tiers": pol["tiers"],
        "collected": [],
    }
    if COLLECTED.exists():
        for c in collected.load_all(COLLECTED):
            summary["collected"].append({
                "deployment": c["deployment"], "coverage": c["coverage"],
                "accepted": cohort_block(inp, c["accepted"]) if c["accepted"]["n"] else None,
                "no_result": cohort_block(inp, c["no_result"]) if c["no_result"]["n"] else None})
    OUT.mkdir(exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=list))
    rows = summary["accepted"]["residual"]
    (OUT / "risk_table.md").write_text(risk_table_md(rows) + "\n")
    with open(OUT / "risk_table.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    POLICY.write_text(json.dumps(pol, indent=1) + "\n")
    if not a.no_charts:
        from . import charts
        CHARTS.mkdir(exist_ok=True)
        charts.draw_all(summary, CHARTS)
    return summary


if __name__ == "__main__":
    s = main()
    print(json.dumps({"accepted_n": s["accepted"]["n"], "timing": s["accepted"]["timing"],
                      "overturn": s["accepted"]["overturn"], "no_result": s["no_result"]["timing"],
                      "collected": [c["deployment"] for c in s["collected"]]}, indent=1, default=list))
