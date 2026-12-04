#!/usr/bin/env python3
"""Draw the README charts from data/metrics.jsonl and data/summary.json (PNG, light surface).

    python scripts/charts.py

charts/time_by_cell.png      time to acceptance per cell: every transaction + median with 95% CI
charts/fee_by_cell.png       fee per transaction relative to noop(), per cell
charts/dose_response.png     two dose-response panels: web blocks per call, loop iterations
"""
import json
import os
import random
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

OUT = os.path.join(ROOT, "charts")
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
GROUP_OF = {"base": "baseline", "deploy_base": "deploy", "deploy_pad64k": "deploy"}


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def time_by_cell(rows, summ):
    cells = [c for c in A.ORDER if c in summ["cells"]][::-1]
    fig, ax = plt.subplots(figsize=(9, 7.2), dpi=150)
    rnd = random.Random(1)
    base_med = summ["cells"]["base"]["t_decided_median"]
    ax.axvline(base_med, color=INK2, linewidth=1, linestyle=(0, (3, 3)))
    for i, c in enumerate(cells):
        ys = [r["t_decided_s"] for r in rows if r["cell"] == c and r["t_decided_s"] is not None]
        ax.scatter(ys, [i + rnd.uniform(-0.18, 0.18) for _ in ys], s=14, color=BLUE, alpha=0.45,
                   linewidths=0, zorder=2)
        s = summ["cells"][c]
        lo, hi = s["t_decided_median_ci"]
        if lo is not None:
            ax.plot([lo, hi], [i, i], color=INK, linewidth=2, zorder=3, solid_capstyle="round")
        ax.scatter([s["t_decided_median"]], [i], s=46, color=INK, zorder=4, edgecolors="white", linewidths=1.5)
    ax.set_yticks(range(len(cells)))
    ax.set_yticklabels([f"{A.LABEL[c]}  (n={summ['cells'][c]['n']})" for c in cells], fontsize=9, color=INK)
    ax.set_xlabel("PENDING → ACCEPTED, node timestamps (s)", color=INK2, fontsize=9)
    ax.set_title("Time to acceptance by workload (dots = transactions; black = median, 95% CI)\n"
                 f"dashed = noop() median, {base_med:.1f} s; studionet, 4 Dec 2026",
                 fontsize=10, color=INK, loc="left")
    style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "time_by_cell.png"))
    plt.close(fig)


def fee_by_cell(summ):
    cells = [c for c in A.ORDER if c in summ["cells"]][::-1]
    fig, ax = plt.subplots(figsize=(9, 7.2), dpi=150)
    vals = [(summ["cells"][c]["primary_ratio_vs_base"] - 1) * 100 for c in cells]
    colors = [ORANGE if v > 1 else BLUE for v in vals]
    ax.barh(range(len(cells)), vals, color=colors, height=0.6)
    for i, (c, v) in enumerate(zip(cells, vals)):
        s = summ["cells"][c]
        txt = f"+{v:.2f}%" if v > 0.001 else "+0 (identical)"
        if c == "emit_1":
            txt += f"  + a child tx of {s['children_charged_median'] / 1e9:,.0f}×10⁹"
        ax.text(max(v, 0) + 1, i, txt, va="center", fontsize=8.5, color=INK)
    ax.set_yticks(range(len(cells)))
    ax.set_yticklabels([A.LABEL[c] for c in cells], fontsize=9, color=INK)
    ax.set_xlim(0, max(vals) * 1.55)
    ax.set_xlabel("Fee of the transaction (primary_fee_spent) above noop() = 78,628×10⁹ base units, %", color=INK2, fontsize=9)
    ax.set_title("What changed the fee: only agreed non-deterministic output bytes and messages\n"
                 "(every cell is exact: all transactions in a cell paid the same execution fee)",
                 fontsize=10, color=INK, loc="left")
    style(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fee_by_cell.png"))
    plt.close(fig)


def dose(rows, summ):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), dpi=150)
    rnd = random.Random(2)
    ax = axes[0]
    groups = {0: "base", 1: "web_1", 2: "web_2", 3: "web_3"}
    for k, c in groups.items():
        ys = [r["t_decided_s"] for r in rows if r["cell"] == c]
        ax.scatter([k + rnd.uniform(-0.1, 0.1) for _ in ys], ys, s=14, color=BLUE, alpha=0.5, linewidths=0)
        ax.scatter([k], [A.median(ys)], s=46, color=INK, edgecolors="white", linewidths=1.5, zorder=3)
    sl = summ["slopes"]["web_blocks:t_decided_s"]
    ax.set_xticks([0, 1, 2, 3])
    ax.set_xlabel("strict_eq web blocks per call", color=INK2, fontsize=9)
    ax.set_ylabel("time to acceptance (s)", color=INK2, fontsize=9)
    ax.set_title(f"+{sl['slope']:.2f} s per block [95% CI {sl['ci'][0]:.2f}–{sl['ci'][1]:.2f}]",
                 fontsize=10, color=INK, loc="left")
    style(ax)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax = axes[1]
    groups = {0: "base", 0.1: "burn_100k", 1.0: "burn_1m"}
    for x, c in groups.items():
        ys = [r["t_leader_run_s"] for r in rows if r["cell"] == c and r["t_leader_run_s"] is not None]
        ax.scatter([x + rnd.uniform(-0.02, 0.02) for _ in ys], ys, s=14, color=BLUE, alpha=0.5, linewidths=0)
        ax.scatter([x], [A.median(ys)], s=46, color=INK, edgecolors="white", linewidths=1.5, zorder=3)
    sl = summ["slopes"]["burn_per_1m:t_leader_run_s"]
    ax.set_xlabel("pure-Python loop iterations (millions)", color=INK2, fontsize=9)
    ax.set_ylabel("leader execution, RUN_START → RUN_END (s)", color=INK2, fontsize=9)
    ax.set_title(f"+{sl['slope']:.2f} s of leader time per million [{sl['ci'][0]:.2f}–{sl['ci'][1]:.2f}]; fee +0",
                 fontsize=10, color=INK, loc="left")
    style(ax)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "dose_response.png"))
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = A.load()
    summ = json.load(open(os.path.join(A.DATA, "summary.json")))
    time_by_cell(rows, summ)
    fee_by_cell(summ)
    dose(rows, summ)
    print("charts written to", OUT)


if __name__ == "__main__":
    main()
