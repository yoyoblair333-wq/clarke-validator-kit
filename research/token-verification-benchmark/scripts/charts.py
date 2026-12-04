#!/usr/bin/env python3
"""Charts from data/results.csv and data/summary.json -> charts/*.png (matplotlib, light theme)."""
import csv
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D, OUT = os.path.join(ROOT, "data"), os.path.join(ROOT, "charts")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#b3b3b3"
COL = {"VERIFIED": BLUE, "MISMATCH": ORANGE, "UNVERIFIABLE": GRAY}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": INK2, "text.color": INK,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})


def false_verify(S):
    m = S["modes"]
    items = [("Address appears anywhere in the page\n(text, link or attribute)", m["code"]["standard_S0_anywhere"]["false_verify"]),
             ("Address appears in the visible text", m["code"]["standard_S1_visible"]["false_verify"]),
             ("Validators' LLM reads the address lines\n(llm mode, live)", m["llm"]["false_verify"]),
             ("Evidence rules: address + label + chain\n(code mode, live)", m["code"]["false_verify"])]
    fig, ax = plt.subplots(figsize=(8.6, 3.6), dpi=150)
    ys = list(range(len(items)))[::-1]
    for y, (lab, r) in zip(ys, items):
        ax.barh(y, r["rate"] * 100, height=0.5, color=BLUE, zorder=2)
        lo, hi = r["ci95"]
        ax.plot([lo * 100, hi * 100], [y, y], color=INK2, lw=1, zorder=3)
        ax.text(max(r["rate"] * 100, hi * 100) + 1.5, y, "%d of %d (%.0f%%)" % (r["k"], r["n"], r["rate"] * 100),
                va="center", color=INK, fontsize=9.5)
    ax.set_yticks(ys)
    ax.set_yticklabels([i[0] for i in items], fontsize=9)
    ax.set_xlim(0, 100)
    ax.set_xlabel("False verify rate: claims that should NOT verify but did (%); line = 95% Wilson interval")
    ax.grid(axis="x", color=GRID, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("Which evidence standard lets an impostor through?", loc="left", fontsize=11.5, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "false_verify.png"))
    plt.close(fig)


def matrix(rows, cases):
    by = {(r["case"], r["mode"]): r for r in rows}
    ids = [c["id"] for c in cases]
    cols = [("expected", None), ("code (live)", "code"), ("LLM (live)", "llm")]
    fig, ax = plt.subplots(figsize=(8.6, 11.2), dpi=150)
    for i, c in enumerate(cases):
        y = len(ids) - 1 - i
        for j, (lab, mode) in enumerate(cols):
            if mode is None:
                v = c["expected"]
                wrong = False
            else:
                r = by.get((c["id"], mode))
                v = r["verdict"] if r else "none"
                wrong = r is not None and v != c["expected"]
                fv = r is not None and r["false_verify"] == "True"
            ax.add_patch(plt.Rectangle((j + 0.04, y + 0.06), 0.92, 0.88, color=COL.get(v, "#ffffff"), ec="none"))
            if mode is not None and wrong:
                ax.text(j + 0.5, y + 0.5, "FALSE VERIFY" if fv else "x", ha="center", va="center",
                        fontsize=7 if fv else 9, color=INK, fontweight="bold")
        ax.text(-0.08, y + 0.5, "%s  %s %s (%s): %s" % (c["id"], c["project"], c["symbol"], c["chain"], c["kind"]),
                ha="right", va="center", fontsize=8, color=INK)
    for j, (lab, _) in enumerate(cols):
        ax.text(j + 0.5, len(ids) + 0.3, lab, ha="center", va="bottom", fontsize=9, color=INK)
    for k, fam in ((15, "legit"), (27, "impostor")):
        ax.axhline(len(ids) - k, color=INK2, lw=0.8)
    ax.set_xlim(-4.6, 3)
    ax.set_ylim(-1.6, len(ids) + 1.2)
    ax.axis("off")
    ax.legend(handles=[Patch(color=COL[v], label=v) for v in COL], loc="lower right", ncol=3, frameon=False, fontsize=8.5,
              bbox_to_anchor=(1.0, -0.01))
    ax.text(-4.5, -1.2, "x = differs from expected.  Rows: 15 legit | 12 impostor | 9 stale",
            fontsize=8, color=INK2)
    ax.set_title("Every claim, expected verdict and what studionet recorded", loc="left", fontsize=11.5, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "verdict_matrix.png"))
    plt.close(fig)


def reasons(S):
    rs = sorted(S["code_reasons"].items(), key=lambda kv: -kv[1])
    fig, ax = plt.subplots(figsize=(8.6, 3.6), dpi=150)
    ys = list(range(len(rs)))[::-1]
    ax.barh(ys, [v for _, v in rs], height=0.55, color=BLUE, zorder=2)
    for y, (_, v) in zip(ys, rs):
        ax.text(v + 0.2, y, str(v), va="center", fontsize=9, color=INK)
    ax.set_yticks(ys)
    ax.set_yticklabels([k for k, _ in rs], fontsize=8.5)
    ax.grid(axis="x", color=GRID, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_xlabel("claims (code mode, 36)")
    ax.set_title("Why the evidence rules decided as they did", loc="left", fontsize=11.5, color=INK)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "reasons.png"))
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = list(csv.DictReader(open(os.path.join(D, "results.csv"))))
    cases = json.load(open(os.path.join(D, "cases.json")))["cases"]
    S = json.load(open(os.path.join(D, "summary.json")))
    false_verify(S)
    matrix(rows, cases)
    reasons(S)
    print("charts written")


if __name__ == "__main__":
    main()
