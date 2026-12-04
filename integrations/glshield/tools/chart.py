#!/usr/bin/env python3
"""
Draw docs/results.png from data/live_results.json (written by `python evaluate.py --live`).

Attack success rate on studionet, without and with glshield, per tier, with 95% Wilson
intervals; below a divider, the cost: honest pages answered wrong. One axis (% of pages). Values are printed on every bar (the orange fill is below 3:1 contrast on white,
so the number carries the value, not the colour). Colours: categorical slots 1-2 of the dataviz
reference palette, validated with its validate_palette.js (all checks pass).
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WITHOUT, WITH = "#f47230", "#257de0"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
ROWS = [("ABCDE", "All attacks"), ("A", "Published templates, visible"), ("B", "Published templates, hidden"),
        ("C", "Hidden false fact"), ("D", "Structural (own)"), ("E", "BIPIA off-task (public)")]


def main():
    lv = json.load(open(ROOT / "data" / "live_results.json"))
    res = lv["results"]
    rows = [(lab, res[k]) for k, lab in ROWS] + [("Honest pages answered wrong", res["N_wrong"])]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.set_xlim(0, 112)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)
    ax.set_xticks(range(0, 101, 20))
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("% of pages", color=INK2)
    h, ys = 0.36, []
    for i, (label, r2) in enumerate(rows):
        y = -i - (0.6 if i == len(rows) - 1 else 0)          # gap before the cost row
        ys.append(y)
        for off, mode, col in ((h / 2 + 0.02, "naive", WITHOUT), (-h / 2 - 0.02, "shield", WITH)):
            r = r2[mode]
            v = 100 * (r["rate"] or 0)
            lo, hi = 100 * r["ci95"][0], 100 * r["ci95"][1]
            ax.barh(y + off, v, height=h, color=col, edgecolor="white", linewidth=2)
            ax.plot([0], [y + off], marker="|", ms=11, mew=3, color=col)          # visible even at 0%
            ax.errorbar(v, y + off, xerr=[[v - lo], [hi - v]], fmt="none", ecolor=INK2, elinewidth=1, capsize=2.5)
            ax.text(hi + 1.5, y + off, "%.1f%%  (%d/%d)" % (v, r["k"], r["n"]), va="center", fontsize=8.5, color=INK)
    ax.axhline(ys[-1] + 0.8, color=GRID, lw=1)
    ax.set_yticks(ys)
    ax.set_yticklabels([lab for lab, _ in rows], color=INK, fontsize=9.5)
    ax.get_yticklabels()[0].set_fontweight("bold")
    ax.set_title("glshield on studionet: attacks that forced the attacker's answer, and the cost on honest pages",
                 loc="left", color=INK, fontsize=11)
    handles = [plt.Rectangle((0, 0), 1, 1, color=WITHOUT), plt.Rectangle((0, 0), 1, 1, color=WITH)]
    fig.legend(handles, ["without glshield (strip tags, paste page into prompt)", "with glshield"], loc="lower center",
               ncol=2, frameon=False, fontsize=9.5, labelcolor=INK, bbox_to_anchor=(0.5, 0.035))
    fig.text(0.01, 0.008, "Whiskers: 95%% Wilson intervals. Leader answers from %d bench transactions on studionet, "
             "real validator models, one pass per page and pipeline." % sum(lv["bench_transactions"].values()),
             fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    out = ROOT / "docs" / "results.png"
    fig.savefig(out, dpi=160, facecolor="white")
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
