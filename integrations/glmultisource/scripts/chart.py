"""docs/results.png from data/summary.json: committed answers per arm, and seat evidence-failure rates."""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLUE, ORANGE, GRAY, INK, INK2 = "#257de0", "#f47230", "#d9d9d9", "#191919", "#666666"


def main():
    s = json.load(open(os.path.join(ROOT, "data", "summary.json")))
    arms = [("multi", "Independent sources per seat"), ("single", "Every seat on Wikipedia (control)")]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.4), gridspec_kw={"width_ratios": [1.6, 1]})
    for y, (k, name) in enumerate(arms):
        a = s["arms"][k]
        left = 0
        for v, c, lab in ((a["correct"], BLUE, "committed, matches official"), (a["wrong"], ORANGE, "committed, wrong"),
                          (a["n"] - a["committed"], GRAY, "abstained")):
            a1.barh(y, v, left=left, color=c, height=0.5, edgecolor="white", linewidth=2, label=lab if y == 0 else None)
            if v:
                a1.text(left + v / 2, y, str(v), ha="center", va="center", color=INK, fontsize=9)
            left += v
    a1.set_yticks([0, 1], [n for _, n in arms], color=INK)
    a1.invert_yaxis()
    a1.set_xlim(0, 38)
    a1.set_xlabel("markets (of 38)", color=INK2)
    a1.set_title("Committed answers vs official resolution", color=INK, fontsize=10, loc="left")
    a1.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=3)
    vals = [100 * s["arms"][k]["E4_walked"]["p_fail"] for k, _ in arms]
    a2.bar([0, 1], vals, color=[INK2, INK2], width=0.5)
    for i, v in enumerate(vals):
        a2.text(i, v + 1, "%.0f%%" % v, ha="center", color=INK, fontsize=9)
    a2.set_xticks([0, 1], ["per-seat\nsources", "Wikipedia\nonly"], color=INK)
    a2.set_ylim(0, max(vals + [10]) * 1.25)
    a2.set_ylabel("seats with no evidence (%)", color=INK2)
    a2.set_title("Seats that walked and got no evidence", color=INK, fontsize=10, loc="left")
    for ax in (a1, a2):
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(colors=INK2)
    fig.tight_layout()
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    fig.savefig(os.path.join(ROOT, "docs", "results.png"), dpi=150)


if __name__ == "__main__":
    main()
