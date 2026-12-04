"""Render the README charts (PNG) from data/summary.json. House style as research/ai-monoculture.

    python -m jury.charts
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, FIG = os.path.join(ROOT, "data"), os.path.join(ROOT, "charts")
BLUE, ORANGE, AQUA, VIOLET, RED = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"   # palette slots 1,2,3,7,8
INK, INK2, GRID, MUTED = "#191919", "#666666", "#e6e6e6", "#b3b3b3"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
                     "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight",
                     "axes.titlesize": 11, "axes.titleweight": "bold"})


def accuracy(S):
    a = S["accuracy"]
    bars = [("GenLayer consensus (jury)", a["consensus"], BLUE),
            ("Majority of the models seen", a["model_majority"], AQUA),
            ("One model: round-0 leader", a["first_leader"], ORANGE),
            ("One model: leader-only tx", a["solo"], ORANGE)]
    for m in S["models"]:
        if m["items"] >= 10:
            bars.append((f"{m['family']} (n={m['items']})",
                         {"rate": m["accuracy"], "ci95": m["ci95"], "k": m["right"], "n": m["items"]}, MUTED))
    fig, ax = plt.subplots(figsize=(8.6, 0.38 * len(bars) + 1.2))
    ys = list(range(len(bars)))[::-1]
    for y, (lab, p, col) in zip(ys, bars):
        r = p["rate"] or 0
        ax.barh(y, r * 100, 0.62, color=col)
        lo, hi = p["ci95"]
        ax.plot([lo * 100, hi * 100], [y, y], color=INK, lw=1.2)
        ax.text(101, y, f"{100 * r:.0f}%  ({p['k']}/{p['n']})", va="center", color=INK, fontsize=9)
    ax.set_yticks(ys)
    ax.set_yticklabels([b[0] for b in bars])
    ax.set_xlim(0, 118)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Items answered correctly (%), line = 95% Wilson interval")
    ax.axhline(len(bars) - 4.5, color=INK2, lw=0.6)
    cf = S.get("independent_counterfactual")
    if cf:
        x = 100 * cf["majority_of_5_if_independent"]
        ax.axvline(x, color=VIOLET, lw=1.2, ls="--")
        ax.text(x - 1, len(bars) - 0.35, f"{x:.0f}%: five INDEPENDENT judges at the models'\nmean accuracy would reach this (model)",
                color=VIOLET, fontsize=8, ha="right", va="bottom")
        ax.set_ylim(-0.7, len(bars) + 0.6)
    ax.set_title("Accuracy on the same labelled legal judgement items (studionet)", loc="left")
    ax.grid(axis="y", visible=False)
    fig.savefig(os.path.join(FIG, "accuracy.png"))
    plt.close(fig)


def rescue(S):
    r = S["robustness"]
    fig, ax = plt.subplots(figsize=(8.6, 2.4))
    rows = [("Round-0 leader was WRONG", r["rescued_by_jury"], r["first_leader_wrong"] - r["rescued_by_jury"],
             "jury fixed it", "jury kept the wrong answer", AQUA, RED),
            ("Round-0 leader was RIGHT", r["first_leader_right"] - r["overturned_by_jury"], r["overturned_by_jury"],
             "jury kept it", "jury overturned it", BLUE, RED)]
    for y, (lab, good, bad, gl_, bl, gc, bc) in zip([1, 0], rows):
        ax.barh(y, good, 0.55, color=gc, edgecolor="white", linewidth=2)
        ax.barh(y, bad, 0.55, left=good, color=bc, edgecolor="white", linewidth=2)
        ax.text(good + bad + 0.8, y, f"{good} {gl_}  ·  {bad} {bl}", va="center", color=INK, fontsize=9)
    ax.set_yticks([1, 0])
    ax.set_yticklabels([rows[0][0], rows[1][0]])
    ax.set_xlabel("Items")
    ax.set_xlim(0, max(r["first_leader_right"], r["first_leader_wrong"]) * 1.6 + 2)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=AQUA), plt.Rectangle((0, 0), 1, 1, color=BLUE),
                       plt.Rectangle((0, 0), 1, 1, color=RED)],
              labels=["jury fixed a wrong first answer", "jury kept a right first answer", "jury ended wrong"],
              loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=3, fontsize=8)
    ax.set_title("What the jury did with the first model's answer", loc="left")
    ax.grid(axis="y", visible=False)
    fig.savefig(os.path.join(FIG, "rescue.png"))
    plt.close(fig)


def shared_errors(S):
    e = S["error_correlation"]
    bars = [("…when the first model\nwas RIGHT", e["validator_wrong_given_leader_right"], BLUE),
            ("…on average\n(all round-0 answers)", e["seat_error_rate_round0"], MUTED),
            ("…when the first model\nwas WRONG", e["validator_wrong_given_leader_wrong"], RED)]
    fig, ax = plt.subplots(figsize=(7.4, 3.2))
    for x, (lab, p, col) in enumerate(bars):
        ax.bar(x, 100 * p["rate"], 0.56, color=col)
        lo, hi = p["ci95"]
        ax.plot([x, x], [100 * lo, 100 * hi], color=INK, lw=1.2)
        ax.text(x + 0.31, 100 * p["rate"], f"{100 * p['rate']:.0f}%\n({p['k']}/{p['n']})", va="center", fontsize=9, color=INK)
    ax.axhline(100 * e["seat_error_rate_round0"]["rate"], color=VIOLET, ls="--", lw=1.2)
    ax.text(-0.28, 100 * e["seat_error_rate_round0"]["rate"] + 2, "what independent errors would give",
            color=VIOLET, fontsize=8, ha="left")
    ax.set_xticks(range(3))
    ax.set_xticklabels([b[0] for b in bars])
    ax.set_ylim(0, 100)
    ax.set_ylabel("Validators that answered wrong (%)")
    ax.set_title("How often another model got it wrong too", loc="left")
    ax.grid(axis="x", visible=False)
    fig.savefig(os.path.join(FIG, "shared_errors.png"))
    plt.close(fig)


def cost(S):
    c = S["cost"]
    fig, axs = plt.subplots(1, 3, figsize=(9.6, 2.7))
    panels = [("Fee charged\n(× one leader-only tx)", 1.0, c["jury_fee_mean_in_units"], "{:.2f}×"),
              ("Compute time units\n(mean per tx)", c["solo_timeunits_mean"], c["jury_timeunits_mean"], "{:.1f}"),
              ("Time to decision\n(median, s)", c["solo_decided_median_s"], c["jury_decided_median_s"], "{:.1f} s")]
    for ax, (title, solo, jury, fmt) in zip(axs, panels):
        ax.bar([0, 1], [solo, jury], 0.6, color=[ORANGE, BLUE])
        for x, v in ((0, solo), (1, jury)):
            ax.text(x, v, fmt.format(v), ha="center", va="bottom", color=INK, fontsize=9)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["one model", "jury"])
        ax.set_title(title, fontsize=10)
        ax.set_ylim(0, max(solo, jury) * 1.25)
        ax.grid(axis="x", visible=False)
    fig.suptitle("What the jury costs over one model (studionet, same contract)", x=0.01, ha="left",
                 fontweight="bold", fontsize=11, y=1.13)
    fig.savefig(os.path.join(FIG, "cost.png"))
    plt.close(fig)


def main():
    os.makedirs(FIG, exist_ok=True)
    S = json.load(open(os.path.join(DATA, "summary.json")))
    accuracy(S)
    rescue(S)
    shared_errors(S)
    cost(S)
    print("charts ->", FIG)


if __name__ == "__main__":
    main()
