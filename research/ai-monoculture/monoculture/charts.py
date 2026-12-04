"""Render the README charts (PNG) from data/. Run after experiments."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent.parent
DATA, FIG = HERE / "data", HERE / "charts"
C = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"]  # reference palette slots 1,2,3,7,8
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
                     "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight",
                     "axes.titlesize": 11, "axes.titleweight": "bold"})


def rows(name):
    with open(DATA / name) as f:
        return list(csv.DictReader(f))


def dependency_map():
    s = json.loads((DATA / "summary.json").read_text())["studionet_exposure"]
    n = s["validators"]
    fams = list(s["family_anywhere_in_chain"])
    fams = [f for f in fams if not f.startswith("gemma-4-26b") and f != "minimax-m3.1-flash"]
    prim = [s["primary_family"].get(f, 0) for f in fams]
    anyw = [s["family_anywhere_in_chain"][f] for f in fams]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.6), gridspec_kw={"width_ratios": [2.2, 1]})
    y = np.arange(len(fams))[::-1]
    a.barh(y + 0.2, anyw, 0.38, color=C[1], label="anywhere in its fallback chain")
    a.barh(y - 0.2, prim, 0.38, color=C[0], label="as its first choice")
    for yi, v in zip(y, anyw):
        a.text(v + 0.2, yi + 0.2, str(v), va="center", fontsize=8, color=INK)
    a.set_yticks(y, fams)
    a.set_xlim(0, n + 1.5)
    a.set_xlabel(f"studionet validators (of {n})")
    a.set_title("Model families: first choice vs. fallback")
    a.legend(loc="lower right")
    a.grid(axis="y", visible=False)
    gws = s["gateway"]
    yb = np.arange(len(gws))[::-1]
    b.barh(yb, list(gws.values()), 0.5, color=C[3])
    for yi, v in zip(yb, gws.values()):
        b.text(v + 0.2, yi, str(v), va="center", fontsize=9, color=INK)
    b.set_yticks(yb, [{"llm-router": "LLM router\n(router.ygr.ai)", "openrouter": "OpenRouter"}.get(g, g) for g in gws])
    b.set_xlim(0, n + 1.5)
    b.set_xlabel(f"studionet validators (of {n})")
    b.set_title("Gateway every call goes through")
    b.grid(axis="y", visible=False)
    fig.suptitle("Every studionet validator can end up on gpt-6.1-sol; 16 of 20 reach all their models through one router",
                 fontsize=11, color=INK, y=1.02)
    fig.savefig(FIG / "dependency_map.png")
    plt.close(fig)


def share_curves():
    r = rows("share_sweep.csv")
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
    for i, (mode, col, title) in enumerate((("down", "undetermined", "Provider X goes down (no working fallback)"),
                                           ("changed", "flipped", "Provider X starts giving different answers"))):
        for committee, color, ls in ((5, C[0], "-"), (7, C[1], "--")):
            sel = [x for x in r if x["mode"] == mode and int(x["committee"]) == committee]
            xs = np.array([float(x["share_dependent"]) for x in sel]) * 100
            ys = np.array([float(x[f"{col}_pct"]) for x in sel])
            lo = np.array([float(x[f"{col}_lo"]) for x in sel])
            hi = np.array([float(x[f"{col}_hi"]) for x in sel])
            ax[i].plot(xs, ys, color=color, ls=ls, label=f"committee of {committee}")
            ax[i].fill_between(xs, lo, hi, color=color, alpha=0.15, lw=0)
        ax[i].axhline(1, color=INK2, lw=1, ls=":")
        ax[i].text(1, 3, "1% of transactions", color=INK2, fontsize=8)
        ax[i].set_title(title)
        ax[i].set_xlabel("validators that depend only on provider X (%)")
        ax[i].set_xlim(0, 100)
    ax[0].set_ylabel("transactions stalled (undetermined after 4 rounds), %")
    ax[1].set_ylabel("transactions accepted with X's answer, %")
    ax[1].yaxis.set_tick_params(labelleft=True)
    ax[0].legend(loc="upper left")
    fig.text(0.5, -0.04, "Simulated: Bradbury's 48 validators, committees drawn by sqrt(stake), up to 3 rotations with fresh committees; "
             "shaded band = 95% range over 20 random choices of which validators depend on X.", ha="center",
             fontsize=8, color=INK2)
    fig.savefig(FIG / "share_curves.png")
    plt.close(fig)


def studionet_incidents():
    r = [x for x in rows("studionet_incidents.csv") if x["studio_secondary"] == "True"]
    pick = [
        ("LLM router down, calls fail fast", "llm-router down (fail_fast)"),
        ("LLM router down, calls hang", "llm-router down (hang)"),
        ("OpenRouter down, calls hang", "openrouter down (hang)"),
        ("gpt-6.1-sol down, calls fail fast", "gpt-6.1-sol down (fail_fast)"),
        ("gpt-6.1-sol down, calls hang", "gpt-6.1-sol down (hang)"),
        ("OpenAI down (2 families), calls hang", "OpenAI down, all its models (hang)"),
        ("gpt-6.1-sol changes its answers", "gpt-6.1-sol changes answers"),
        ("OpenAI changes answers (2 families)", "OpenAI changes answers, all its models"),
        ("claude-sonnet-5.5 changes its answers", "claude-sonnet-5.5 changes answers"),
    ]
    by = {x["incident"]: x for x in r}
    labels, und, flp = [], [], []
    for lab, key in pick:
        if key in by:
            labels.append(lab)
            und.append(float(by[key]["undetermined_pct"]))
            flp.append(float(by[key]["flipped_pct"]))
    y = np.arange(len(labels))[::-1]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.barh(y + 0.2, und, 0.38, color=C[4], label="stalled (undetermined)")
    ax.barh(y - 0.2, flp, 0.38, color=C[3], label="accepted with the changed answer")
    for yi, u, f_ in zip(y, und, flp):
        ax.text(u + 0.8, yi + 0.2, f"{u:.1f}%", va="center", fontsize=8, color=INK)
        ax.text(f_ + 0.8, yi - 0.2, f"{f_:.1f}%", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, labels)
    ax.set_xlabel("share of transactions, %")
    ax.set_xlim(0, 105)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    ax.set_title("Studionet as configured today: what one incident would do (simulated, 200,000 transactions each)")
    fig.savefig(FIG / "studionet_incidents.png")
    plt.close(fig)


def main():
    FIG.mkdir(exist_ok=True)
    dependency_map()
    share_curves()
    studionet_incidents()


if __name__ == "__main__":
    main()
