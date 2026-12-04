"""Charts, drawn from data/*.csv only (python3 -m jury.charts).

Palette: the dataviz reference categorical slots 1-3 (blue, orange, aqua), validated for
colour-vision deficiency on white; orange and aqua sit below 3:1 contrast, so every series
is also direct-labelled or carries a marker/line style, and every chart has its CSV."""
from __future__ import annotations

import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.stats import norm  # noqa: E402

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


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return np.nan


def funnel():
    s = rows("seat_fit_by_validator.csv")
    l = rows("leader_fit_by_validator.csv")
    summ = json.load(open(DATA / "summary.json"))
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    for ax, data, xkey, title, m in (
        (axes[0], s, "expected_seats", "Committee seats, epochs 4–10", summ["seats"]["validators_tested"]),
        (axes[1], l, "seats", "Leading, given a seat (stable window)", summ["leaders"]["validators"]),
    ):
        x = np.array([f(r[xkey]) for r in data])
        z = np.array([f(r["z"] if "z" in r else r["z_vs_uniform"]) for r in data])
        holm = norm.isf(0.025 / m)
        lo, hi = x.min() * 0.85, x.max() * 1.15
        ax.axhspan(-1.96, 1.96, color=BLUE, alpha=0.08, lw=0)
        for y in (holm, -holm):
            ax.axhline(y, color=MUTED, lw=1, ls=(0, (4, 3)))
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.scatter(x, z, s=34, color=BLUE, edgecolor="white", linewidth=1.2, zorder=3)
        ax.set_xscale("log")
        ax.set_xlim(lo, hi)
        ax.set_title(title, loc="left")
        ax.text(lo * 1.03, holm + 0.12, f"flag line after Holm correction (|z| = {holm:.2f})", ha="left",
                va="bottom", color=MUTED, fontsize=8)
        ax.text(lo * 1.03, -1.96 - 0.12, "shaded: 95% band for one validator", ha="left", va="top", color=MUTED,
                fontsize=8)
        ticks = [t for t in (50, 100, 200, 400, 700) if lo <= t <= hi]
        ax.set_xticks(ticks)
        ax.set_xticklabels([str(t) for t in ticks])
        ax.minorticks_off()
        ax.set_xlabel("expected seats (log scale)" if xkey == "expected_seats" else "seats held (log scale)")
    axes[0].set_ylabel("observed − expected, in standard deviations (z)")
    axes[0].set_ylim(-4.2, 4.2)
    fig.suptitle("Every dot is one Bradbury validator (anonymised). None crosses the flag line.",
                 x=0.01, ha="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "funnel.png", bbox_inches="tight")
    plt.close(fig)


def beta_profile():
    r = rows("beta_profile.csv")
    summ = json.load(open(DATA / "summary.json"))["beta_profile"]
    b = np.array([f(x["beta"]) for x in r])
    d = np.array([f(x["delta_from_max"]) for x in r])
    fig, ax = plt.subplots(figsize=(7, 3.8))
    lo, hi = summ["lr95"]
    ax.axvspan(lo, hi, color=BLUE, alpha=0.10, lw=0)
    ax.plot(b, d, color=BLUE, lw=2)
    ax.axvline(0.5, color=INK, lw=1, ls=(0, (4, 3)))
    ax.text(0.5, -55, "  on-chain β = 0.5", color=INK, fontsize=9, va="bottom")
    ax.text(lo, 2.5, f"95% interval {lo:.2f}–{hi:.2f}  ", color=MUTED, fontsize=9, va="bottom", ha="right")
    ax.set_ylim(-60, 4)
    ax.set_xlim(b.min(), b.max())
    ax.set_xlabel("exponent β in weight = stake^β")
    ax.set_ylabel("log-likelihood, relative to best")
    lin = summ["loglik_linear_stake"] - summ["loglik_at_0.5"]
    eq = summ["loglik_equal_weights"] - summ["loglik_at_0.5"]
    ax.set_title(f"Seats point to β̂ = {summ['beta_hat']:.2f}; linear stake is {-lin:,.0f} log-likelihood "
                 f"units worse, equal weights {-eq:,.0f}", loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "beta_profile.png", bbox_inches="tight")
    plt.close(fig)


def leader_rate():
    l = rows("leader_fit_by_validator.csv")
    # stake: recover ordering only; the CSV is ordered by stake (largest first). Use rank on x.
    S = np.array([f(r["seats"]) for r in l])
    L = np.array([f(r["first_leads"]) for r in l])
    rate = L / S
    rs = np.array([f(r["leads_per_seat_if_sqrt_weighted_leader"]) for r in l])
    x = np.arange(1, len(l) + 1)
    q = L.sum() / S.sum()
    se = np.sqrt(q * (1 - q) / S)
    fig, ax = plt.subplots(figsize=(8, 3.9))
    ax.errorbar(x, rate, yerr=1.96 * se, fmt="o", color=BLUE, ms=5, mec="white", mew=1, elinewidth=1,
                ecolor="#9cc2ee", zorder=3)
    ax.axhline(q, color=BLUE, lw=1.5)
    ax.plot(x, rs, color=ORANGE, lw=2, ls=(0, (5, 2)))
    ax.text(len(l) + 0.5, q, " observed rule:\n uniform, 1 in 5", color=INK, va="center", fontsize=9)
    ax.text(len(l) + 0.5, rs[-1], " docs' wording:\n stake-weighted", color=INK, va="center", fontsize=9)
    ax.set_xlim(0, len(l) + 9)
    ax.set_xlabel("validators, largest stake (left) to smallest (right)")
    ax.set_ylabel("leads per seat held")
    ax.set_title("Once seated, a small validator leads as often as a large one", loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "leader_rate.png", bbox_inches="tight")
    plt.close(fig)


def budget_curves():
    r = rows("budget_curves.csv")
    fig, ax = plt.subplots(figsize=(8, 4.4))
    series = [("5", "normal", BLUE, "-", "5 seats (first round)"),
              ("11", "normal", ORANGE, "-", "11 seats"),
              ("23", "appeal", AQUA, "-", "23 seats"),
              ("5", "counterfactual_linear_weight", MUTED, (0, (4, 3)), "5 seats if weight were linear in stake")]
    for n, kind, col, ls, lab in series:
        pts = [(f(x["share_of_total_stake"]), f(x["p_majority"])) for x in r if x["committee"] == n and x["kind"] == kind]
        xs, ys = zip(*pts)
        ys = np.maximum(np.array(ys), 1e-6)
        ax.plot(np.array(xs) * 100, ys, color=col, lw=2, ls=ls, label=lab)
    for p in (0.01, 0.10, 0.50):
        ax.axhline(p, color=MUTED, lw=0.8, ls=(0, (1, 2)))
        ax.text(0.3, p * 1.12, f"{p:.0%}", color=MUTED, fontsize=8)
    ax.set_yscale("log")
    ax.set_ylim(1e-4, 1.2)
    ax.set_xlim(0, 50)
    ax.set_xlabel("group's share of total stake (%), split into identities at the 42,000 GEN minimum")
    ax.set_ylabel("chance of a seat majority (log scale)")
    ax.legend(loc="lower right", fontsize=9)
    ax.set_title("Bigger juries need a bigger coordinated group to reach the same low risk", loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "budget_curves.png", bbox_inches="tight")
    plt.close(fig)


def budget_dots():
    r = [x for x in rows("budget_ladder.csv") if x["leader_too"] == "False"]
    sizes = sorted({int(x["committee"]) for x in r})
    fig, ax = plt.subplots(figsize=(8, 3.9))
    marks = {"0.01": (BLUE, "o", "1% chance"), "0.1": (ORANGE, "s", "10% chance"), "0.5": (AQUA, "D", "50% chance")}
    for t, (col, mk, lab) in marks.items():
        xs = [f(next(x for x in r if int(x["committee"]) == n and x["target_p"] == t)["share_of_total_stake"]) * 100
              for n in sizes]
        ys = list(range(len(sizes)))
        ax.plot(xs, ys, color=col, lw=1.2, alpha=0.5)
        ax.scatter(xs, ys, color=col, marker=mk, s=52, edgecolor="white", linewidth=1.2, zorder=3)
        ax.text(xs[-1], len(sizes) - 0.45, lab, color=INK, fontsize=9, ha="center")
    ax.set_yticks(range(len(sizes)))
    ax.set_yticklabels([f"{n} seats" + (" (appeal)" if n in (7, 13, 23) else "") for n in sizes])
    ax.set_ylim(-0.6, len(sizes) - 0.1)
    ax.set_xlim(0, 35)
    ax.set_xlabel("share of total stake a single coordinated group needs (%)")
    ax.set_title("Security budget per committee size, Bradbury's stake table", loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "budget_ladder.png", bbox_inches="tight")
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    funnel()
    beta_profile()
    leader_rate()
    budget_curves()
    budget_dots()
    print("charts written to", OUT)


if __name__ == "__main__":
    main()
