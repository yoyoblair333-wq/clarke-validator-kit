"""Charts drawn only from data/per_language.csv, data/flips.csv and data/borderline.csv.

    python -m mlc.charts
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "charts")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
# the kit's validated palette; outcomes get fixed colours that follow the label, never the rank
OC = {"YES": "#257de0", "NO": "#f47230", "UNCLEAR": "#f2a600", "NO_VERDICT": "#9c9c9c", "INVALID": "#ec4647"}
LANG_ORDER = ["en", "es", "zh", "ar", "hi", "sw"]
NAMES = {"en": "English", "es": "Spanish", "zh": "Mandarin", "ar": "Arabic", "hi": "Hindi", "sw": "Swahili"}


def rd(name):
    p = os.path.join(DATA, name)
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def chart_language():
    rows = {r["lang"]: r for r in rd("per_language.csv")}
    langs = [l for l in LANG_ORDER if l in rows]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    x = range(len(langs))
    # 1. clear-case accuracy with Wilson interval
    ax = axes[0]
    acc = [float(rows[l]["clear_accuracy"]) * 100 for l in langs]
    lo = [float(rows[l]["clear_acc_ci_lo"]) * 100 for l in langs]
    hi = [float(rows[l]["clear_acc_ci_hi"]) * 100 for l in langs]
    ax.bar(x, acc, color="#257de0", width=0.6)
    ax.errorbar(x, acc, yerr=[[a - l for a, l in zip(acc, lo)], [h - a for a, h in zip(acc, hi)]],
                fmt="none", ecolor=INK2, capsize=3, lw=1)
    for i, l in enumerate(langs):
        ax.text(i, 3, f'{rows[l]["clear_correct"]}/{rows[l]["n_clear"]}', ha="center", color="white", fontsize=9)
    ax.set_ylim(0, 105)
    ax.set_title("Clear cases: final verdict = expected (%)\n95% Wilson interval", fontsize=10, color=INK, loc="left")
    # 2. consensus status
    ax = axes[1]
    maj = [int(rows[l]["first_round_consensus"]) for l in langs]
    later = [int(rows[l]["majority_agree"]) - int(rows[l]["first_round_consensus"]) for l in langs]
    none = [int(rows[l]["not_majority"]) for l in langs]
    ax.bar(x, maj, color="#257de0", width=0.6, label="agreed in round 1", edgecolor="white", lw=1)
    ax.bar(x, later, bottom=maj, color="#00b894", width=0.6, label="agreed after rotation", edgecolor="white", lw=1)
    ax.bar(x, none, bottom=[a + b for a, b in zip(maj, later)], color="#9c9c9c", width=0.6,
           label="no majority", edgecolor="white", lw=1)
    ax.set_title("Consensus status, 12 cases per language", fontsize=10, color=INK, loc="left")
    ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3)
    # 3. dissent and latency
    ax = axes[2]
    lat = [float(rows[l]["median_t_decided_s"] or 0) for l in langs]
    ax.bar(x, lat, color="#6a4ce2", width=0.6)
    for i, l in enumerate(langs):
        ax.text(i, lat[i] + 0.3, f'{rows[l]["dissent_votes_total"]} dissent', ha="center", fontsize=8, color=INK2)
    ax.set_title("Median seconds from pending to decided\n(label: disagree votes, all rounds)", fontsize=10,
                 color=INK, loc="left")
    for ax in axes:
        style(ax)
        ax.set_xticks(list(x))
        ax.set_xticklabels([NAMES[l] for l in langs], rotation=0, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "per_language.png"), dpi=150)
    plt.close(fig)


def chart_grid():
    rows = rd("flips.csv")
    cases = sorted({r["case"] for r in rows}, key=lambda c: (c[0] == "B", c))
    langs = [l for l in LANG_ORDER if any(r["lang"] == l for r in rows)]
    cell = {(r["case"], r["lang"]): r for r in rows}
    fig, ax = plt.subplots(figsize=(8, 6.2))
    for i, c in enumerate(cases):
        for j, l in enumerate(langs):
            r = cell.get((c, l))
            if not r:
                continue
            o = r["final_outcome"]
            ax.add_patch(plt.Rectangle((j + 0.04, i + 0.04), 0.92, 0.92, color=OC.get(o, "#cccccc")))
            txt = {"NO_VERDICT": "none"}.get(o, o)
            ax.text(j + 0.5, i + 0.5, txt + (" *" if r["flip_vs_en"] == "1" else ""), ha="center", va="center",
                    fontsize=8, color="white" if o in ("YES", "NO", "INVALID", "NO_VERDICT") else INK)
    ax.set_xlim(0, len(langs))
    ax.set_ylim(len(cases), 0)
    ax.set_xticks([j + 0.5 for j in range(len(langs))])
    ax.set_xticklabels([NAMES[l] for l in langs], fontsize=9)
    ax.set_yticks([i + 0.5 for i in range(len(cases))])
    ax.set_yticklabels([f'{c} ({(cell.get((c, "en")) or {}).get("expected") or "borderline"})' for c in cases],
                       fontsize=9)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0, colors=INK2)
    ax.set_title("Final verdict per case and language (main run). * = differs from English\n"
                 "Row label: expected answer", fontsize=10, color=INK, loc="left")
    ax.legend(handles=[Patch(color=v, label=k) for k, v in OC.items()], fontsize=8, frameon=False,
              loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "verdict_grid.png"), dpi=150)
    plt.close(fig)


def chart_borderline():
    rows = rd("borderline.csv")
    if not rows:
        return
    cases = sorted({r["case"] for r in rows})
    fig, axes = plt.subplots(1, len(cases), figsize=(6 * len(cases), 3.8), squeeze=False)
    keys = ["YES", "NO", "UNCLEAR", "NO_VERDICT", "INVALID"]
    for ax, c in zip(axes[0], cases):
        rs = {r["lang"]: r for r in rows if r["case"] == c}
        langs = [l for l in LANG_ORDER if l in rs]
        bottom = [0] * len(langs)
        for k in keys:
            v = [int(rs[l]["n_" + k]) for l in langs]
            if not any(v):
                continue
            ax.bar(range(len(langs)), v, bottom=bottom, color=OC[k], width=0.6, label=k, edgecolor="white", lw=1)
            bottom = [a + b for a, b in zip(bottom, v)]
        for i, l in enumerate(langs):
            t = rs[l]["translate_outcomes"]
            if t:
                ax.text(i, bottom[i] + 0.1, "T: " + t.replace("NO_VERDICT", "none"), ha="center", fontsize=7, color=INK2)
        ax.set_xticks(range(len(langs)))
        ax.set_xticklabels([NAMES[l] for l in langs], fontsize=8)
        ax.set_ylim(0, max(bottom) + 0.8)
        ax.set_title(f"{c}: final verdicts over native runs\nT = translate-then-judge run", fontsize=10,
                     color=INK, loc="left")
        style(ax)
        ax.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=5)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "borderline.png"), dpi=150)
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    chart_language()
    chart_grid()
    chart_borderline()


if __name__ == "__main__":
    main()
