"""README charts (PNG), drawn from data/ only. Called at the end of scripts/analyze.py."""
import csv
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

C = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"]   # reference palette slots 1, 2, 3, 7, 8
SEQ = ["#ffffff", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
                     "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight",
                     "axes.titlesize": 11, "axes.titleweight": "bold"})


def _csv(d, name):
    with open(d / name) as f:
        return list(csv.DictReader(f))


def confusion(d, fig_dir):
    rows = list(csv.reader(open(d / "confusion_matrix.csv")))
    classes = rows[0][1:]
    M = np.array([[int(x) for x in r[1:]] for r in rows[1:]], float)
    R = M / np.maximum(M.sum(1, keepdims=True), 1)
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    fig, ax = plt.subplots(figsize=(8.6, 7.2))
    ax.grid(False)
    im = ax.imshow(R, cmap=cmap, vmin=0, vmax=1)
    ax.set_xticks(range(len(classes)), classes, rotation=55, ha="right")
    ax.set_yticks(range(len(classes)), classes)
    for i in range(len(classes)):
        for j in range(len(classes)):
            if M[i, j]:
                ax.text(j, i, int(M[i, j]), ha="center", va="center", fontsize=8,
                        color="#ffffff" if R[i, j] > 0.55 else INK)
    ax.set_xlabel("predicted family (held-out)")
    ax.set_ylabel("family in the validator's config")
    ax.set_title("Which family answered? One probe answer, held out by transaction")
    fig.colorbar(im, ax=ax, fraction=0.04, label="share of the row")
    fig.savefig(fig_dir / "confusion_matrix.png")
    plt.close(fig)


def k_curves(d, fig_dir):
    acc = _csv(d, "accuracy_vs_k.csv")
    att = [r for r in _csv(d, "attestation.csv") if abs(float(r["tau"]) - 0.05) < 1e-9]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2))
    ks = [int(r["answers_pooled"]) for r in acc]
    a.plot(ks, [float(r["accuracy"]) for r in acc], color=C[0], marker="o", markersize=6)
    for k, r in zip(ks, acc):
        if k in (1, 3, 8):
            a.annotate(f"{float(r['accuracy']):.0%}", (k, float(r["accuracy"])), textcoords="offset points",
                       xytext=(0, 8), ha="center", color=INK)
    a.set_ylim(0, 1.05); a.set_xlabel("probe answers pooled per validator (k)"); a.set_ylabel("attribution accuracy")
    a.set_title("Pooling answers helps a little, then plateaus")
    ka = [int(r["k"]) for r in att]
    b.plot(ka, [float(r["detection_rate"]) for r in att], color=C[0], marker="o", markersize=6,
           label="substituted model flagged")
    b.plot(ka, [float(r["false_positive_rate"]) for r in att], color=C[1], marker="s", markersize=6,
           label="honest validator flagged")
    b.set_ylim(0, 1.05); b.set_xlabel("probe answers per check (k)"); b.set_ylabel("share of checks")
    b.set_title("Attestation check: flag if P(claimed family) < 0.05")
    b.legend(loc="center right")
    fig.savefig(fig_dir / "k_curves.png")
    plt.close(fig)


def tokenizer(d, fig_dir):
    with gzip.open(d / "probe_answers.csv.gz", "rt") as f:
        rows = list(csv.DictReader(f))
    fams = sorted({r["family"] for r in rows},
                  key=lambda f: np.median([float(r["tok_in_per_char"]) for r in rows if r["family"] == f]))
    fig, ax = plt.subplots(figsize=(10, 4.6))
    rng = np.random.default_rng(1)
    for i, fam in enumerate(fams):
        v = [float(r["tok_in_per_char"]) for r in rows if r["family"] == fam]
        ax.scatter(i + rng.uniform(-0.18, 0.18, len(v)), v, s=22, color=C[0], alpha=0.75,
                   edgecolors="#ffffff", linewidths=0.6)
    ax.set_xticks(range(len(fams)), fams, rotation=40, ha="right")
    ax.set_ylabel("input tokens per prompt character")
    ax.set_title("Same prompt, different token counts: the tokenizer shows through the receipt")
    fig.savefig(fig_dir / "tokenizer_fingerprint.png")
    plt.close(fig)


def ablation(d, fig_dir):
    rows = _csv(d, "ablation.csv")
    fig, ax = plt.subplots(figsize=(9, 3.4))
    y = np.arange(len(rows))[::-1]
    acc = [float(r["accuracy"]) for r in rows]
    lo = [float(r["accuracy"]) - float(r["ci_lo"]) for r in rows]
    hi = [float(r["ci_hi"]) - float(r["accuracy"]) for r in rows]
    ax.barh(y, acc, 0.6, color=C[0], xerr=[lo, hi], error_kw={"ecolor": INK2, "lw": 1})
    for yi, v in zip(y, acc):
        ax.text(v + 0.03, yi, f"{v:.0%}", va="center", color=INK)
    ax.set_yticks(y, [r["feature set"] for r in rows])
    ax.set_xlim(0, 1.12); ax.set_xlabel("held-out accuracy, one answer (95% interval)")
    ax.set_title("What carries the fingerprint")
    fig.savefig(fig_dir / "ablation.png")
    plt.close(fig)


def render(root):
    root = Path(root)
    d, fig_dir = root / "data", root / "charts"
    fig_dir.mkdir(exist_ok=True)
    for fn in (confusion, k_curves, tokenizer, ablation):
        fn(d, fig_dir)
