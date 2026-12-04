"""Charts, drawn from data/*.csv and data/summary.json only (python3 -m reveal.charts).

Palette: the dataviz reference categorical slots 1-3 (blue, orange, aqua) as used across this
kit; every series is direct-labelled or named in the title, and every chart has its CSV/JSON."""
from __future__ import annotations

import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .inputs import HERE  # noqa: E402

DATA = HERE / "data"
OUT = HERE / "charts"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlecolor": INK, "figure.dpi": 150,
    "legend.frameon": False,
})


def rows(name):
    with open(DATA / name) as f:
        return list(csv.DictReader(f))


def summary():
    return json.load(open(DATA / "summary.json"))


def pivotality():
    r = rows("pivotality.csv")
    label = {"bradbury": "Bradbury\n(4,945 rounds)", "d3": "Retired deployment\n(21,627 rounds)"}
    fig, ax = plt.subplots(figsize=(8, 3.0))
    for i, x in enumerate(r):
        lo, hi = float(x["pivotal_share_lower_pct"]), float(x["pivotal_share_upper_pct"])
        ax.plot([lo, hi], [i, i], color=BLUE, lw=6, solid_capstyle="round")
        ax.plot([lo], [i], "o", color=INK, ms=8)
        ax.annotate(f"{lo:.1f}% (lower)", (lo, i), xytext=(0, 12), textcoords="offset points", ha="center", color=INK, fontsize=9)
        ax.annotate(f"at most {hi:.1f}%", (hi, i), xytext=(8, 0), textcoords="offset points", va="center", color=INK, fontsize=9)
    ax.set_yticks(range(len(r)), [label[x["network"]] for x in r])
    ax.set_ylim(-0.7, len(r) - 0.3)
    ax.set_xlim(0, 10)
    ax.set_xlabel("Rounds whose outcome the other seats had not already fixed before the final reveal (%)")
    ax.set_title("The last revealer almost never holds the deciding vote")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "pivotality.png")
    plt.close(fig)


def commit_lastness():
    r = rows("commit_lastness_ranked.csv")
    even = float(r[0]["even_share_pct"])
    fig, ax = plt.subplots(figsize=(8, 5.2))
    y = np.arange(len(r))[::-1]
    lastv = [float(x["alone_last_pct"]) for x in r]
    ax.axvline(even, color=MUTED, lw=1.2, ls="--")
    ax.annotate(f"even share {even:.1f}%", (even, len(r) - 0.4), xytext=(4, 0), textcoords="offset points", color=MUTED, fontsize=9)
    for yi, v, x in zip(y, lastv, r):
        ax.plot([even, v], [yi, yi], color=GRID, lw=2, zorder=1)
        ax.plot([v], [yi], "o", color=BLUE if v > even else ORANGE, ms=8, zorder=2)
    ax.set_yticks(y, [x["rank"] for x in r])
    ax.set_xlabel("Rounds in which the validator alone committed last (%)")
    ax.set_title("Commit order is habitual: the 10 most and 10 least often last of 46")
    ax.text(0.99, 0.02, "Source: consensus-timing study, 4,829 ordinary Bradbury rounds.\nRanks only; C01 = most often last.",
            transform=ax.transAxes, ha="right", va="bottom", color=MUTED, fontsize=8)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "commit_lastness.png")
    plt.close(fig)


def studionet_control():
    p = DATA / "studionet_last_finisher.csv"
    if not p.exists():
        return
    r = [x for x in rows("studionet_last_finisher.csv") if int(x["seats"]) >= 15]
    if not r:
        return
    r.sort(key=lambda x: -float(x["finished_last_pct"]))
    fig, ax = plt.subplots(figsize=(8, 4.2))
    xs = np.arange(len(r))
    vals = [float(x["finished_last_pct"]) for x in r]
    n = np.array([int(x["seats"]) for x in r])
    expv = np.array([100 * float(x["expected_if_random"]) / int(x["seats"]) for x in r])
    se = 100 * np.sqrt((expv / 100) * (1 - expv / 100) / n)
    ax.bar(xs, vals, color=AQUA, width=0.6, label="observed")
    ax.errorbar(xs, expv, yerr=1.96 * se, fmt="o", color=INK, ms=4, capsize=2, label="expected if random, 95% range")
    ax.legend(loc="upper right", fontsize=8)
    ax.set_xticks(xs, [x["rank"] for x in r], rotation=90, fontsize=8)
    ax.set_ylabel("Timed rounds in which it finished last (%)")
    ax.set_title("Control (studionet): who finished executing last, per validator")
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "studionet_control.png")
    plt.close(fig)


def knowledge_timeline():
    """Who can know what, when (reference contracts; see README section 4)."""
    steps = ["Submitted", "Activator's\nproof computed", "Activated", "Proposed", "Commits", "Reveals", "Decided"]
    items = [
        ("Activator for the transaction", 0, 6, "public from submission", AQUA),
        ("Committee and first leader", 1, 2, "activator only", ORANGE),
        ("Committee and first leader", 2, 6, "public", AQUA),
        ("Successor if the leader is rotated", 2, 6, "computable from public data (reference code)", AQUA),
        ("Leader's proposed result", 3, 6, "public", AQUA),
        ("Each validator's vote", 4, 5, "sealed", ORANGE),
        ("Each validator's vote", 5, 6, "public", AQUA),
    ]
    labels = list(dict.fromkeys(i[0] for i in items))
    fig, ax = plt.subplots(figsize=(9, 4.0))
    for name, a, b, txt, col in items:
        yi = len(labels) - 1 - labels.index(name)
        ax.barh(yi, b - a, left=a, height=0.5, color=col, alpha=0.85)
        ax.text(a + 0.08, yi, txt, va="center", fontsize=8, color=INK)
    ax.set_yticks(range(len(labels)), labels[::-1], fontsize=9)
    ax.set_xticks(range(len(steps)), steps, fontsize=8)
    ax.set_xlim(0, 6)
    ax.set_title("What is knowable at each step (orange: private to one party; aqua: public)")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "knowledge_timeline.png")
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    pivotality()
    commit_lastness()
    studionet_control()
    knowledge_timeline()


if __name__ == "__main__":
    main()
