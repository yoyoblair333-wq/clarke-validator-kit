"""Charts from data/*.csv and data/summary.json.  python -m verdictcost.charts"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA, CH = ROOT / "data", ROOT / "charts"
C = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"]   # the kit's validated palette (slots 1,2,3,7,8)
INK, INK2, GRID, MUTED = "#191919", "#666666", "#e6e6e6", "#9c9c9c"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True})
PR_COLOR = {"strict": C[0], "comparative": C[1], "noncomparative": C[2], "code": C[3]}
PR_LABEL = {"strict": "strict_eq (validators re-run)", "comparative": "prompt_comparative",
            "noncomparative": "prompt_non_comparative", "code": "code validator (run_nondet)"}


def rows(name):
    return list(csv.DictReader(open(DATA / name)))


def money(x):
    if x >= 1:
        return f"${x:,.0f}"
    if x >= 0.01:
        return f"${x:.3f}"
    return f"${x:.4f}"


def ladder():
    s = json.loads((DATA / "summary.json").read_text())
    hl = s["headline"]
    tiers = {(r["price_tier"], r["principle"]): float(r["usd_per_verdict"]) for r in rows("sensitivity_price_tiers.csv")}
    ap = {(r["rotation_regime"], r["principle"], r["appeal_rate"], r["revote_committee"]): float(r["usd_per_verdict"])
          for r in rows("sensitivity_appeals.csv") if r["usd_per_verdict"] != "inf"}
    fees = {r["id"]: float(r["usd"]) for r in rows("human_breakeven.csv")}
    items = [
        ("One API call, same prompt (studionet model mix)", hl["reference_comparative_bradbury"]["single_call"], C[0]),
        ("GenLayer verdict, code validator", tiers[("studionet seat mix", "code")], C[1]),
        ("GenLayer verdict, strict_eq on a canonical value", tiers[("studionet seat mix", "strict")], C[1]),
        ("GenLayer verdict, prompt_comparative", tiers[("studionet seat mix", "comparative")], C[1]),
        ("...with 25% of verdicts appealed", ap[("bradbury", "comparative", "0.25", "11")], C[1]),
        ("...worst case: free-text rotations, 25% appeals,\n45-seat re-votes, 1,500 thinking tokens per call", hl["worst_case_comparative"]["per_verdict"], C[1]),
        ("California small claims filing fee (claim up to $1,500)", fees["ca_small_claims_1500"], C[3]),
        ("AAA consumer arbitration, consumer filing fee", fees["aaa_consumer_filing"], C[3]),
        ("JAMS consumer arbitration, consumer's share", fees["jams_consumer"], C[3]),
        ("AAA consumer arbitration, all forum fees, 2 arbitrator hours", fees["aaa_consumer_total_desk_2h"], C[3]),
    ]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    y = list(range(len(items)))[::-1]
    for yi, (lab, v, col) in zip(y, items):
        ax.barh(yi, v, 0.62, color=col)
        ax.text(v * 1.25, yi, money(v), va="center", fontsize=9, color=INK)
    ax.set_yticks(y, [i[0] for i in items], fontsize=9)
    ax.set_xscale("log")
    ax.set_xlim(5e-4, 3e4)
    ax.set_xlabel("US dollars per decision (log scale). Compute rows: LLM tokens only, list prices read 4 Dec 2026")
    ax.grid(axis="y", visible=False)
    ref = tiers[("studionet seat mix", "comparative")]
    ax.set_title(f"A GenLayer verdict on a 2,000-token dispute: about {ref*100:.1f} cents of LLM compute,\n"
                 f"{ref / items[0][1]:.0f}x one API call and 1/{fees['ca_small_claims_1500'] / ref:,.0f} of the cheapest small-claims filing fee",
                 loc="left", fontsize=11, color=INK)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=C[0], label="single LLM call"), Patch(color=C[1], label="GenLayer verdict (5 seats, modelled)"),
                       Patch(color=C[3], label="people (published fee schedules)")], loc="upper right", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(CH / "cost_ladder.png", dpi=150)
    plt.close(fig)


def measured_cells():
    r = [x for x in rows("cells.csv") if x["task"] != "price" or float(x["usd_per_tx"]) > 0]
    fig, ax = plt.subplots(figsize=(10, 5.4))
    labels, vals, cols = [], [], []
    pmap = {"strict": "strict", "strict_canonical": "strict", "custom": "code", "comparative": "comparative", "noncomparative": "noncomparative"}
    for x in r:
        labels.append(f"{x['task']} / {x['principle']}")
        v = x["usd_per_verdict"]
        vals.append(float(x["usd_per_tx"]) if v == "inf" else float(v))
        cols.append(PR_COLOR[pmap[x["principle"]]])
    y = list(range(len(r)))[::-1]
    for yi, v, col, x in zip(y, vals, cols, r):
        inf = x["usd_per_verdict"] == "inf"
        ax.barh(yi, v * 1000, 0.62, color="white" if inf else col, edgecolor=col, hatch="//" if inf else None, linewidth=1.2)
        note = f"{v*1000:.2f}"
        if inf:
            note += " per transaction, and no verdict (0 of 24 accepted)"
        elif x["multiple_of_single_call"] not in ("", "inf"):
            note += f"   ({x['multiple_of_single_call']}x one call, {x['llm_calls_per_tx']} calls)"
        ax.text(v * 1000 + 0.08, yi, note, va="center", fontsize=8, color=INK)
    ax.set_yticks(y, labels, fontsize=8.5)
    ax.set_xlabel("US dollars per 1,000 finalized verdicts (LLM tokens at each seat's own model price)")
    ax.set_xlim(0, 11)
    ax.grid(axis="y", visible=False)
    ax.set_title("Measured: 408 studionet transactions, every LLM call rebuilt and priced\n"
                 "(price reads with a code or strict check made no LLM call and cost $0; not shown)", loc="left", fontsize=11, color=INK)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=PR_COLOR[k], label=PR_LABEL[k]) for k in PR_COLOR], loc="upper right", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(CH / "measured_cells.png", dpi=150)
    plt.close(fig)


def sensitivity():
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.4))
    ap = [r for r in rows("sensitivity_appeals.csv") if r["rotation_regime"] == "bradbury" and r["revote_committee"] == "11"]
    for pr in PR_COLOR:
        xs = [float(r["appeal_rate"]) * 100 for r in ap if r["principle"] == pr]
        ys = [float(r["usd_per_verdict"]) * 1000 for r in ap if r["principle"] == pr]
        axs[0].plot(xs, ys, color=PR_COLOR[pr], lw=2, marker="o", ms=6, label=PR_LABEL[pr])
        axs[0].text(xs[-1] + 0.6, ys[-1], f"${ys[-1]:.1f}", va="center", fontsize=8, color=INK)
    axs[0].set_xlabel("share of verdicts appealed (%)")
    axs[0].set_ylabel("US dollars per 1,000 verdicts")
    axs[0].set_xlim(-1, 30)
    axs[0].set_title("Appeals: 7-seat appeal + 11-seat re-vote\nwhen half succeed", loc="left", fontsize=10, color=INK)
    ev = rows("sensitivity_evidence.csv")
    for pr in PR_COLOR:
        xs = [int(r["evidence_tokens"]) for r in ev if r["principle"] == pr]
        ys = [float(r["usd_per_verdict"]) for r in ev if r["principle"] == pr]
        axs[1].plot(xs, ys, color=PR_COLOR[pr], lw=2, marker="o", ms=6, label=PR_LABEL[pr])
    sc = [float(r["usd_single_call"]) for r in ev if r["principle"] == "strict"]
    axs[1].plot([int(r["evidence_tokens"]) for r in ev if r["principle"] == "strict"], sc, color=INK2, lw=1.5, ls="--", label="one API call")
    axs[1].set_xscale("log"); axs[1].set_yscale("log")
    axs[1].set_xlabel("evidence tokens per verdict (log)")
    axs[1].set_ylabel("US dollars per verdict (log)")
    axs[1].set_title("Evidence size: cost scales with the\nevidence times the seats that read it", loc="left", fontsize=10, color=INK)
    axs[1].legend(fontsize=7.5, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(CH / "sensitivity.png", dpi=150)
    plt.close(fig)


def explode():
    r = rows("explode.csv")
    fin = [x for x in r if x["usd_per_verdict"] != "inf"]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    y = list(range(len(fin)))[::-1]
    for yi, x in zip(y, fin):
        m = float(x["x_reference"])
        ax.barh(yi, m, 0.6, color=C[0] if m == 1 else C[4] if m > 20 else C[1])
        ax.text(m * 1.08, yi, f"{m:g}x  (${float(x['usd_per_verdict']):.3f})", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(y, [x["case"] for x in fin], fontsize=8.5)
    ax.set_xscale("log")
    ax.set_xlim(0.8, 200)
    ax.set_xlabel("multiple of the reference verdict's LLM cost (log)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Where the cost explodes\n(not shown: strict_eq on free text, which never produced a verdict)", loc="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(CH / "explode.png", dpi=150)
    plt.close(fig)


def self_host():
    s = json.loads((DATA / "summary.json").read_text())["self_host"]
    import numpy as np
    load = np.logspace(0, 5, 200)
    cap = s["assumed_capacity_seats_per_hour"]
    gpu = s["gpu_usd_per_hour"] / np.minimum(load, cap)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.plot(load, gpu, color=C[3], lw=2, label=f"own H100 (${s['gpu_usd_per_hour']}/h), serving only its own seats")
    ax.axhline(s["api_usd_per_validator_seat"], color=C[0], lw=2, label="pay-per-token API, studionet model mix")
    ax.axvline(s["bradbury_seats_per_validator_hour"], color=INK2, lw=1, ls="--")
    ax.text(s["bradbury_seats_per_validator_hour"] * 1.15, 0.02, f"Bradbury today:\n{s['bradbury_seats_per_validator_hour']:.1f} seats/h per validator\nGPU = {s['gpu_vs_api_at_bradbury_load']:.0f}x the API", fontsize=8, color=INK)
    ax.axvline(s["breakeven_seats_per_hour"], color=INK2, lw=1, ls=":")
    ax.text(s["breakeven_seats_per_hour"] * 1.15, 0.3, f"break-even:\n{s['breakeven_seats_per_hour']:,.0f} seats/h\n({100*s['breakeven_utilisation']:.0f}% of assumed capacity)", fontsize=8, color=INK)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("verdict seats one validator serves per hour (log)")
    ax.set_ylabel("US dollars of LLM compute per seat (log)")
    ax.set_title("Self-hosting only pays at about 1,000 seats an hour per validator\n(assumed H100 throughput for a ~30B open model; see Limits)", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=8, frameon=False, loc="lower left")
    fig.tight_layout()
    fig.savefig(CH / "self_host.png", dpi=150)
    plt.close(fig)


def main():
    CH.mkdir(exist_ok=True)
    ladder(); measured_cells(); sensitivity(); explode(); self_host()
    print("charts:", sorted(p.name for p in CH.glob("*.png")))


if __name__ == "__main__":
    main()
