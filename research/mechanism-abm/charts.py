"""Render the README charts (PNG) from data/. Run after experiments.py."""
import csv
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
FIG = os.path.join(HERE, "charts")
os.makedirs(FIG, exist_ok=True)

C = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"]  # palette slots 1,2,3,7,8
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
                     "legend.frameon": False, "figure.dpi": 150, "savefig.bbox": "tight"})


def rows(name):
    with open(os.path.join(DATA, name)) as f:
        return list(csv.DictReader(f))


def f(x):
    return float(x)


def validation():
    s = json.load(open(os.path.join(DATA, "summary.json")))["validation"]
    fig, ax = plt.subplots(1, 3, figsize=(12, 3.4))
    x = np.arange(6)
    sel = s["selection"]
    ax[0].bar(x - 0.2, sel["observed_share"], 0.38, color=C[0], label="observed (3,503 rounds)")
    ax[0].bar(x + 0.2, sel["predicted_share"], 0.38, color=C[1], label="simulator")
    ax[0].set_title(f"Labs-named seats per 5-seat committee\nχ² = {sel['chi2']:.1f}, p = {sel['p']:.2f}",
                    color=INK, fontsize=10)
    ax[0].set_xlabel("Labs-named seats of 5")
    ax[0].set_ylabel("share of rounds")
    ax[0].set_ylim(0, 0.48)
    ax[0].legend(fontsize=8, loc="upper right")
    v = s["votes"]
    ax[1].bar(x - 0.2, v["split_observed_share"], 0.38, color=C[0], label="observed (4,731 rounds)")
    ax[1].bar(x + 0.2, v["split_model_share"], 0.38, color=C[1], label="simulator")
    ax[1].set_yscale("log")
    ax[1].set_title("Disagree votes per complete 5-seat round\n(calibrated: in-sample)", color=INK, fontsize=10)
    ax[1].set_xlabel("disagree votes of 5")
    ax[1].legend(fontsize=8)
    r = s["rewards"]["by_epoch"]
    ep = [d["epoch"] for d in r]
    ax[2].plot(ep, [d["gini_observed"] for d in r], "o-", color=C[0], label="observed (validator-earnings)")
    ax[2].plot(ep, [d["gini_forward_sim"] for d in r], "s--", color=C[1], label="simulator, run forward from epoch 4")
    ax[2].set_ylim(0, 0.2)
    ax[2].set_title("Reward Gini among earners, by epoch", color=INK, fontsize=10)
    ax[2].set_xlabel("epoch")
    ax[2].legend(fontsize=8)
    fig.savefig(os.path.join(FIG, "validation.png"))
    plt.close(fig)


def levers():
    rs = rows("levers.csv")
    names = [r["lever"] for r in rs]
    v = np.array([f(r["lazy_c_star_gen"]) for r in rs])
    lo = np.array([f(r["lazy_lo"]) for r in rs])
    hi = np.array([f(r["lazy_hi"]) for r in rs])
    order = np.argsort(v)
    fig, ax = plt.subplots(figsize=(8.5, 6))
    y = np.arange(len(rs))
    ax.barh(y, v[order], color=[C[0] if v[i] > 0 else C[1] for i in order], height=0.6)
    ax.errorbar(v[order], y, xerr=[v[order] - lo[order], hi[order] - v[order]], fmt="none", ecolor=INK, lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels([names[i] for i in order], fontsize=8.5)
    ax.set_xscale("symlog", linthresh=1)
    ax.axvline(0, color=INK, lw=1)
    ax.set_xlabel("break-even LLM cost c* (GEN per call); a lazy copier out-earns an honest validator when c > c*")
    ax.set_title("How much checking may cost before copying pays, by single rule change (95% CI)", color=INK,
                 fontsize=10)
    fig.savefig(os.path.join(FIG, "levers.png"))
    plt.close(fig)


def evolution():
    tr = json.load(open(os.path.join(DATA, "trajectories.json")))
    keys = ["c=0.01u,canaries=0", "c=0.01u,canaries=60", "c=0.5u,canaries=0", "c=0.5u,canaries=60"]
    titles = ["c = 1% of seat reward, no canaries", "c = 1% of seat reward, 60 canaries/epoch",
              "c = 50% of seat reward, no canaries", "c = 50% of seat reward, 60 canaries/epoch"]
    fig, ax = plt.subplots(1, 4, figsize=(13, 3.2), sharey=True)
    for a, k, t in zip(ax, keys, titles):
        d = tr[k]
        e = np.arange(len(d["honest"]))
        a.plot(e, d["honest"], color=C[0], label="honest")
        a.plot(e, d["lazy"], color=C[1], label="lazy copier")
        a.plot(e, d["random"], color=C[2], label="random voter")
        a.plot(e, d["flaky"], color=C[3], label="flaky")
        a.set_title(t, color=INK, fontsize=9.5)
        a.set_xlabel("epoch")
        a.set_ylim(0, 1)
    ax[0].set_ylabel("share of the 48 validators")
    h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=9, bbox_to_anchor=(0.5, -0.08))
    fig.savefig(os.path.join(FIG, "evolution.png"))
    plt.close(fig)


def heatmap():
    rs = rows("evolution_grid.csv")
    cs = sorted({f(r["llm_cost_over_seat_inflation"]) for r in rs})
    ks = sorted({int(f(r["canaries_per_epoch"])) for r in rs})
    M = np.zeros((len(cs), len(ks)))
    for r in rs:
        M[cs.index(f(r["llm_cost_over_seat_inflation"])), ks.index(int(f(r["canaries_per_epoch"])))] = f(r["honest"])
    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    im = ax.imshow(M, cmap="Blues", vmin=0, vmax=1, aspect="auto", origin="lower")
    for i in range(len(cs)):
        for j in range(len(ks)):
            ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=9,
                    color="white" if M[i, j] > 0.6 else INK)
    ax.set_xticks(range(len(ks)))
    ax.set_xticklabels(ks)
    ax.set_yticks(range(len(cs)))
    ax.set_yticklabels([f"{c:g}" for c in cs])
    ax.set_xlabel("canary rounds per epoch (plus as many positive controls)")
    ax.set_ylabel("LLM cost per call ÷ inflation per seat")
    ax.grid(False)
    ax.set_title("Honest share after 150 epochs of imitation (mean of last 30)", color=INK, fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.04)
    fig.savefig(os.path.join(FIG, "honest_share_heatmap.png"))
    plt.close(fig)


def cartel():
    rs = rows("cartel.csv")
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for a, man in zip(ax, ["subtle", "gross"]):
        for i, lz in enumerate([0.0, 0.5, 1.0]):
            sub = [r for r in rs if r["manipulation"] == man and abs(f(r["lazy_share_of_others"]) - lz) < 1e-9]
            x = [100 * f(r["cartel_stake_share"]) for r in sub]
            y = [100 * f(r["captured_per_target_tx"]) for r in sub]
            lo = [100 * f(r["lo"]) for r in sub]
            hi = [100 * f(r["hi"]) for r in sub]
            a.plot(x, y, "o-", color=C[i], label=f"{int(lz * 100)}% of other validators lazy")
            a.fill_between(x, lo, hi, color=C[i], alpha=0.15, lw=0)
        a.set_xlabel("cartel share of total stake (%), split into 42,000 GEN validators")
        a.set_title({"subtle": "Subtle wrong result (honest object 40% of the time)",
                     "gross": "Gross wrong result (honest object 95% of the time)"}[man], color=INK, fontsize=9.5)
    ax[0].set_ylabel("cartel target transactions finalized wrong (%)")
    ax[0].legend(fontsize=8)
    fig.savefig(os.path.join(FIG, "cartel.png"))
    plt.close(fig)


def griefing():
    rs = rows("griefing.csv")
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.4), sharey=True)
    for a, kind in zip(ax, ["random", "lazy"]):
        sub = [r for r in rs if r["population"] == "all honest" or r["population"].startswith(kind)]
        x = [0.0 if r["population"] == "all honest" else float(r["population"].split()[1].rstrip("%")) for r in sub]
        a.plot(x, [f(r["ev_per_appeal_in_bonds_indiscriminate"]) for r in sub], "o-", color=C[1],
               label="indiscriminate griefer (any accepted result)")
        a.plot(x, [f(r["ev_per_appeal_in_bonds_when_result_wrong"]) for r in sub], "s-", color=C[0],
               label="appeal of a result that is wrong")
        a.axhline(0, color=INK, lw=1)
        a.set_xlabel(f"{kind} voters (% of the 48 validators, rest honest)")
        a.set_title(f"Appellant's expected return per appeal vs {kind} share", color=INK, fontsize=9.5)
    ax[0].set_ylabel("expected net per appeal (in bonds)")
    ax[0].legend(fontsize=8)
    fig.savefig(os.path.join(FIG, "griefing.png"))
    plt.close(fig)


if __name__ == "__main__":
    validation()
    levers()
    evolution()
    heatmap()
    cartel()
    griefing()
    print("charts written to", FIG)
