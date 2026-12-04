"""Charts, drawn by code from results/summary.json. Palette and mark rules follow the kit's other studies."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlecolor": INK, "figure.dpi": 150,
})


def _step_xy(steps, key, tmax):
    xs, ys = [0.5], [0.0]
    for s in steps:
        xs += [max(s["t"], 0.5), max(s["t"], 0.5)]
        ys += [ys[-1], 100 * (1 - s[key])]
    xs.append(tmax)
    ys.append(ys[-1])
    return xs, ys


def cumulative(summary: dict, path):
    c = summary["accepted"]["curves"]
    fig, ax = plt.subplots(figsize=(8, 4.3))
    st = c["unchallenged"]["steps"]
    x, y = _step_xy(st, "s", 1800)
    _, ylo = _step_xy(st, "hi", 1800)
    _, yhi = _step_xy(st, "lo", 1800)
    ax.fill_between(x, ylo, yhi, step=None, color=BLUE, alpha=0.12, lw=0)
    ax.plot(x, y, color=BLUE, lw=2, label="appealed (KM, 95% band)")
    x2, y2 = _step_xy(c["unchanged_conservative"]["steps"], "s", 1800)
    ax.plot(x2, y2, color=ORANGE, lw=2, label="result changed (conservative reading)")
    ax.set_xscale("log")
    ax.set_xlim(0.5, 1800)
    ax.set_xticks([1, 3, 10, 30, 60, 180, 600, 1800])
    ax.set_xticklabels(["1 s", "3 s", "10 s", "30 s", "1 min", "3 min", "10 min", "30 min"])
    ax.set_ylabel("share of accepted verdicts (%)")
    ax.set_xlabel("time since acceptance (log scale)")
    ax.axvline(180, color=MUTED, lw=1, ls=(0, (4, 3)))
    ax.text(185, 0.05, "3 min: 30 of 31\nappeals already filed", color=MUTED, fontsize=8, va="bottom")
    ax.axvline(972, color=MUTED, lw=0.8, ls=":")
    ax.text(960, 0.45, "latest appeal\n972 s", color=MUTED, fontsize=8, ha="right")
    ax.legend(frameon=False, loc="upper left")
    ax.set_title(f"{summary['accepted']['n']:,} accepted Bradbury verdicts: when appeals arrive", loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def residual(summary: dict, path):
    rows = summary["accepted"]["residual"]
    w = [max(r["wait_s"], 1) for r in rows]
    fig, ax = plt.subplots(figsize=(8, 4.3))
    ax.plot(w, [100 * r["p_change_worst"] for r in rows], color=ORANGE, lw=2, marker="o", ms=4,
            label="bound if every late appeal won (95%)")
    ax.plot(w, [100 * r["p_change_planning"] for r in rows], color=BLUE, lw=2, marker="o", ms=4,
            label="planning bound: Bradbury overturn rate, both at 95%")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks([1, 10, 30, 60, 180, 600, 1800])
    ax.set_xticklabels(["0", "10 s", "30 s", "1 min", "3 min", "10 min", "30 min"])
    ax.set_ylabel("P(result changes after acting) %, log")
    ax.set_xlabel("wait after acceptance before acting (no appeal seen)")
    ax.axvline(180, color=MUTED, lw=1, ls=(0, (4, 3)))
    ax.text(190, ax.get_ylim()[1] * 0.6, "fast lane (T1)", color=MUTED, fontsize=8, va="top")
    floor = 100 * rows[-1]["p_change_worst"]
    ax.axhline(floor, color=MUTED, lw=0.8, ls=":")
    ax.text(1750, floor * 0.9, "sample-size floor: no event\namong 4,902 (rule of three)", color=MUTED, fontsize=8, va="top", ha="right")
    ax.legend(frameon=False, loc="lower left")
    ax.set_title("Residual risk of an accepted verdict, by how long you wait", loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def contrast(summary: dict, path):
    fig, ax = plt.subplots(figsize=(8, 2.6))
    a = summary["accepted"]["cohort"]["appeal_times"]
    n = summary["no_result"]["cohort"]["appeal_times"]
    import random
    rng = random.Random(20261204)
    ax.scatter([100 * t / 1800 for t in a], [1 + rng.uniform(-0.18, 0.18) for _ in a], s=40, color=BLUE, edgecolor="white", lw=1.2, zorder=3,
               label=f"appeal on an Accepted verdict ({len(a)})")
    ax.scatter([100 * t / 1800 for t in n], [0] * len(n), s=60, color=ORANGE, edgecolor="white", lw=1.2, zorder=3,
               label=f"appeal on a 'no result' verdict ({len(n)})")
    early = sum(1 for t in a if t <= 8)
    ax.annotate(f"{early} filed within 8 s", (0.5, 1.2), (8, 1.42), color=MUTED, fontsize=8,
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["no result", "Accepted"])
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlim(-2, 102)
    ax.set_xlabel("when the appeal was filed, % of the 1,800 s window")
    ax.legend(frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.32), fontsize=9)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def latency(summary: dict, path):
    tiers = summary["policy_tiers"]
    names = [t["id"] for t in tiers][::-1]
    p50 = [t["latencyFromSubmissionSeconds"]["p50"] / 60 for t in tiers][::-1]
    p99 = [t["latencyFromSubmissionSeconds"]["p99"] / 60 for t in tiers][::-1]
    fig, ax = plt.subplots(figsize=(8, 2.8))
    ax.barh(names, p99, color=BLUE, alpha=0.25, height=0.55, label="99th percentile")
    ax.barh(names, p50, color=BLUE, height=0.55, label="median")
    for i, (m, q) in enumerate(zip(p50, p99)):
        ax.text(q + 0.4, i, f"{m:.1f} min (p99 {q:.1f})", va="center", color=INK, fontsize=8)
    ax.set_xlabel("minutes from submission until the consumer may act (Bradbury)")
    ax.set_xlim(0, max(p99) * 1.3)
    ax.legend(frameon=False, loc="upper right", fontsize=8)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def draw_all(summary: dict, outdir):
    cumulative(summary, outdir / "appeal_survival.png")
    residual(summary, outdir / "residual_risk.png")
    contrast(summary, outdir / "appeal_timing_contrast.png")
    latency(summary, outdir / "tier_latency.png")
