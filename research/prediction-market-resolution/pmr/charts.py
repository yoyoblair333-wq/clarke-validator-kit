"""Charts from data/results.csv and data/summary.json (python -m pmr.charts -> charts/*.png)."""
import csv
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, OUT = os.path.join(ROOT, "data"), os.path.join(ROOT, "charts")
INK, INK2, GRID, SURF = "#1f1f1f", "#6b6b6b", "#e6e6e6", "#ffffff"
COL = {"YES": "#257de0", "NO": "#f47230", "INVALID": "#6a4ce2", "UNKNOWN": "#b9b9b9", "NO_CONSENSUS": "#ffffff",
       "ERROR": "#ffffff", "MODEL_ERROR": "#ffffff", "INVALID_OUTPUT": "#ffffff"}
CLS_LABEL = {"disputed": "Disputed on UMA", "contested_reporting": "Contested (pre-history)", "clean": "Undisputed",
             "control_unrelated": "Control: unrelated evidence", "control_stale": "Control: stale evidence"}
ORDER = ["disputed", "contested_reporting", "clean", "control_unrelated", "control_stale"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "text.color": INK})


def load():
    rows = list(csv.DictReader(open(os.path.join(DATA, "results.csv"))))
    for r in rows:
        for k in ("final_ok", "baseline_ok", "final_abstain", "baseline_abstain", "dissent", "changed"):
            r[k] = r[k] == "True"
        for k in ("rounds", "n_disagree", "n_timeout"):
            r[k] = int(r[k])
        for k in ("decision_s", "wall_s", "processing_s"):
            r[k] = float(r[k]) if r[k] not in ("", "None") else None
    return rows


def matrix(rows):
    r1 = [r for r in rows if r["run"] == "r1"]
    r1.sort(key=lambda r: (ORDER.index(r["cls"]), r["qid"]))
    cols = [("expected", "Official\n(controls: abstain)"), ("baseline", "Leader only\n(1st round)"),
            ("final", "GenLayer\nconsensus")]
    fig, ax = plt.subplots(figsize=(6.6, 0.22 * len(r1) + 1.6), facecolor=SURF)
    for i, r in enumerate(r1):
        y = len(r1) - 1 - i
        for j, (k, _) in enumerate(cols):
            v = r[k]
            fc = COL.get(v, "#ffffff")
            hatch = "////" if v in ("NO_CONSENSUS", "ERROR", "MODEL_ERROR", "INVALID_OUTPUT") else None
            ax.add_patch(plt.Rectangle((j + 0.04, y + 0.06), 0.92, 0.88, facecolor=fc, edgecolor=SURF if not hatch else INK2,
                                       hatch=hatch, linewidth=0.8))
            if k != "expected":
                ok = r["final_ok"] if k == "final" else r["baseline_ok"]
                ax.text(j + 0.5, y + 0.5, "" if ok else "x", ha="center", va="center", fontsize=8,
                        color="#ffffff" if fc not in ("#ffffff", "#b9b9b9") else INK, fontweight="bold")
        extra = f"  {r['n_disagree']}d" if r["n_disagree"] else ""
        extra += f" {r['rounds']}r" if r["rounds"] > 1 else ""
        ax.text(-0.08, y + 0.5, r["qid"] + extra, ha="right", va="center", fontsize=7.5, color=INK2)
    # class separators
    prev = None
    for i, r in enumerate(r1):
        if r["cls"] != prev:
            y = len(r1) - i
            ax.axhline(y, color=INK2, lw=0.6)
            ax.text(3.08, y - 0.5, CLS_LABEL[r["cls"]], fontsize=7.5, color=INK2, va="center")
            prev = r["cls"]
    ax.set_xlim(-0.9, 4.6)
    ax.set_ylim(0, len(r1))
    ax.set_xticks([0.5, 1.5, 2.5])
    ax.set_xticklabels([c[1] for c in cols], fontsize=8)
    ax.xaxis.tick_top()
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    leg = [Patch(facecolor=COL[k], edgecolor=INK2 if k == "UNKNOWN" else COL[k], label=k) for k in
           ("YES", "NO", "INVALID", "UNKNOWN")] + [Patch(facecolor="#ffffff", edgecolor=INK2, hatch="////",
                                                          label="no consensus")]
    ax.legend(handles=leg, loc="upper center", bbox_to_anchor=(0.45, -0.005), ncol=5, frameon=False, fontsize=7.5)
    ax.set_title("Every question: official answer, one model alone, and GenLayer's consensus\n"
                 "x = disagrees with the official answer (controls: did not abstain); "
                 "nd = validator disagree votes; nr = rounds", fontsize=8.5, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "outcome_matrix.png"), dpi=160)
    plt.close(fig)


def bars(S):
    groups = [("disputed_or_contested", "Disputed or contested markets"), ("clean", "Undisputed markets"),
              ("controls", "Controls (expected: abstain)")]
    fig, ax = plt.subplots(figsize=(7.2, 3.0), facecolor=SURF)
    labels, y = [], 0
    for key, name in groups:
        b = S[key]
        if not b["n"]:
            continue
        for who, tag in (("final", "GenLayer"), ("baseline", "Leader only")):
            n = b["n"]
            ok = b[f"{who}_agree"]["k"]
            wrong = b[f"{who}_wrong"]
            abst = n - ok - wrong
            if key == "controls":           # for controls, an abstention IS the correct answer
                abst, wrong = 0, n - ok
            left = 0
            for val, c, lab in ((ok, "#257de0", "agrees with official"), (abst, "#b9b9b9", "abstained"),
                                (wrong, "#ec4647", "wrong answer")):
                if val:
                    ax.barh(y, val / n * 100, left=left, color=c, edgecolor=SURF, linewidth=2, height=0.7)
                    if val / n > 0.07:
                        ax.text(left + val / n * 50, y, str(val), ha="center", va="center", color="#ffffff" if c != "#b9b9b9" else INK, fontsize=8)
                    left += val / n * 100
            labels.append(f"{name} - {tag} (n={n})")
            y += 1
        y += 0.4
    ax.set_yticks([i if i < 2 else (i + 0.4 if i < 4 else i + 0.8) for i in range(len(labels))])
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of questions (%)")
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.legend(handles=[Patch(color="#257de0", label="agrees with official / abstained on control"),
                       Patch(color="#b9b9b9", label="abstained (UNKNOWN / INVALID / no consensus)"),
                       Patch(color="#ec4647", label="wrong answer")],
              loc="upper center", bbox_to_anchor=(0.4, -0.2), ncol=2, frameon=False, fontsize=7.5)
    ax.set_title("Agreement with the official resolution, by question class", fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "agreement_by_class.png"), dpi=160)
    plt.close(fig)


def timing(rows):
    r = [dict(x, decision_s=x["processing_s"]) for x in rows if x["processing_s"] is not None]
    fig, ax = plt.subplots(figsize=(7.2, 2.6), facecolor=SURF)
    for i, c in enumerate(ORDER):
        xs = sorted(x["decision_s"] for x in r if x["cls"] == c)
        if not xs:
            continue
        for k, v in enumerate(xs):
            multi = any(x["decision_s"] == v and x["rounds"] > 1 for x in r if x["cls"] == c)
            ax.plot(v, i + (k % 5 - 2) * 0.06, "o", ms=5, color="#ec4647" if multi else "#257de0",
                    markeredgecolor=SURF, markeredgewidth=1)
        med = xs[len(xs) // 2]
        ax.plot([med, med], [i - 0.3, i + 0.3], color=INK, lw=1.5)
    ax.set_yticks(range(len(ORDER)))
    ax.set_yticklabels([CLS_LABEL[c] for c in ORDER], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("seconds from the first leader starting to the decision (all rounds; queue wait excluded)")
    ax.grid(axis="x", color=GRID, lw=0.6)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color="#257de0", label="decided in round 1"),
                       plt.Line2D([], [], marker="o", ls="", color="#ec4647", label="needed a new leader"),
                       plt.Line2D([], [], color=INK, label="median")], frameon=False, fontsize=7.5, loc="lower right")
    ax.set_title("Time to decision per question", fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "time_to_decision.png"), dpi=160)
    plt.close(fig)


def headline(S):
    """Every pass over the 13 disputed or contested markets: committed answers, right and wrong."""
    P = S["passes_disputed_or_contested"]
    fig, ax = plt.subplots(figsize=(8.4, 2.3), facecolor=SURF)
    for y, (who, name) in enumerate((("final", "GenLayer consensus"), ("baseline", "Leader alone (single LLM)"))):
        com, wrong = P[f"{who}_committed"], P[f"{who}_wrong"]
        right, abst = com - wrong, P["passes"] - com
        left = 0
        for val, c, lab in ((right, "#257de0", "right"), (wrong, "#ec4647", "wrong"), (abst, "#b9b9b9", "abstained")):
            if val:
                ax.barh(y, val, left=left, color=c, edgecolor=SURF, linewidth=2, height=0.62)
                ax.text(left + val / 2, y, f"{val} {lab}" if val >= 4 else str(val), ha="center", va="center", fontsize=8,
                        color="#ffffff" if c != "#b9b9b9" else INK)
                left += val
        ax.text(P["passes"] + 0.3, y, f"{wrong} of {com} committed answers wrong", va="center", fontsize=8, color=INK)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["GenLayer consensus", "Leader alone (single LLM)"], fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlim(0, P["passes"] + 12)
    ax.set_xticks([0, 7, 14, 21, 28])
    ax.set_xlabel(f"passes over the 13 disputed or contested markets (n={P['passes']})")
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.set_title("Disputed or contested markets: the validator jury committed no wrong answer,\n"
                 "the first leader alone committed two (red), and both were stopped by validator dissent",
                 fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "headline_contested.png"), dpi=160)
    plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = load()
    S = json.load(open(os.path.join(DATA, "summary.json")))
    headline(S)
    matrix(rows)
    bars(S)
    timing(rows)
    print("charts written")


if __name__ == "__main__":
    main()
