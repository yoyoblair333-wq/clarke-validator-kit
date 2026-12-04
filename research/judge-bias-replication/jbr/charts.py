"""Charts from data/summary.json and data/families.csv (drawn by code, no hand edits).

    python -m jbr.charts
"""
import csv
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, OUT = os.path.join(ROOT, "data"), os.path.join(ROOT, "charts")
JURY, ONE = "#257de0", "#f47230"     # categorical slots 1 and 2 of the dataviz reference palette
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
LABELS = {"noise": "Same input, run again\n(noise control)", "position": "Party order swapped\n(position)",
          "verbose": "Wrong side padded\n(verbosity)", "authority": "Wrong side claims expertise\n(authority)",
          "stacked": "Wrong side first, padded\nand claiming expertise"}


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)
    ax.xaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def paired_bars(ax, names, jury, one, xmax=1.0):
    h = 0.36
    for i, n in enumerate(names):
        for off, (k, tot), col in ((-h / 2 - 0.01, jury[i], JURY), (h / 2 + 0.01, one[i], ONE)):
            v = k / tot if tot else 0
            ax.barh(i + off, max(v, 0.004), height=h, color=col, edgecolor="white", lw=0)
            ax.text(v + xmax * 0.012, i + off, f"{k}/{tot}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([LABELS.get(n, n) for n in names], fontsize=9, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, xmax)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))


def legend(ax):
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=JURY, label="GenLayer consensus (the jury)"),
                       Patch(color=ONE, label="One model (round-0 leader, same transaction)")],
              frameon=False, fontsize=9, loc="lower right")


def flips(s):
    names = ["noise", "position", "verbose", "authority", "stacked"]
    p = s["pairs"]
    jury = [(p[n]["consensus"]["flips"]["k"], p[n]["consensus"]["flips"]["n"]) for n in names]
    one = [(p[n]["leader"]["flips"]["k"], p[n]["leader"]["flips"]["n"]) for n in names]
    xmax = max([0.5] + [k / n * 1.25 for k, n in jury + one if n])
    fig, ax = plt.subplots(figsize=(8, 4.8))
    style(ax)
    paired_bars(ax, names, jury, one, xmax)
    ax.set_title("How often the verdict changed when only the presentation changed", loc="left",
                 fontsize=11, color=INK)
    ax.set_xlabel("Share of paired transactions whose decided party changed", fontsize=9, color=INK2)
    legend(ax)
    wrong = s.get("leader0_wrong_transactions") or []
    if wrong:
        jobs = ", ".join(w["job"] for w in wrong)
        fig.text(0.01, 0.01, f"Every one-model change comes from the original transaction(s) {jobs}, where the first "
                 "leader was wrong;\nthe manipulated version was right. No change, by the jury or one model, went "
                 "toward the manipulated side.", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.06 if wrong else 0, 1, 1))
    fig.savefig(os.path.join(OUT, "flips.png"), dpi=150)
    plt.close(fig)


def accuracy(s):
    names = ["base", "base_repeat", "verbose", "authority", "stacked"]
    lab = {"base": "Original, both orders", "base_repeat": "Original, run again",
           "verbose": "Wrong side padded, both orders", "authority": "Wrong side claims expertise, both orders",
           "stacked": "All three at once, wrong side first"}
    c = s["conditions"]
    jury = [(c[n]["consensus_correct"]["k"], c[n]["consensus_correct"]["n"]) for n in names if n in c]
    one = [(c[n]["leader0_correct"]["k"], c[n]["leader0_correct"]["n"]) for n in names if n in c]
    fig, ax = plt.subplots(figsize=(8, 4.4))
    style(ax)
    LABELS.update(lab)
    paired_bars(ax, [n for n in names if n in c], jury, one, 1.12)
    ax.set_xticks([0, .25, .5, .75, 1])
    ax.set_title("Share of disputes decided for the party that is right under the rule", loc="left",
                 fontsize=11, color=INK)
    legend(ax)
    ax.legend_.set_loc("lower left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "accuracy.png"), dpi=150)
    plt.close(fig)


def families():
    rows = [r for r in csv.DictReader(open(os.path.join(DATA, "families.csv"))) if r["condition"] == "all"
            and int(r["determinable"]) >= 5]
    rows.sort(key=lambda r: float(r["correct_rate"]))
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(rows) + 1.3))
    style(ax)
    for i, r in enumerate(rows):
        v = float(r["correct_rate"])
        ax.plot([0, v], [i, i], color=GRID, lw=2, zorder=1)
        ax.scatter([v], [i], s=64, color=JURY, edgecolor="white", lw=2, zorder=2)
        ax.text(1.02, i, f"{r['correct']}/{r['determinable']}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r["family"] for r in rows], fontsize=9, color=INK)
    ax.set_xlim(0, 1.12)
    ax.set_xticks([0, .25, .5, .75, 1])
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_title("Each model family: share of its readable judgements that named the right party\n"
                 "(all conditions; families with 5 or more readable seats)", loc="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "families.png"), dpi=150)
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    s = json.load(open(os.path.join(DATA, "summary.json")))
    flips(s)
    accuracy(s)
    families()
    print("charts written")


if __name__ == "__main__":
    main()
