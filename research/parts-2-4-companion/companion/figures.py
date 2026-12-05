"""Regenerate the Part 2 and Part 4 figures from the companion modules.

Colours: a validated colour-blind-aware categorical order (#0072B2, #D55E00,
#009E73, #CC79A7); every series also carries a distinct marker or line style.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from . import part2_hetero as H
from . import part2_ladder as LD
from . import part2_planner as PL
from . import part4_games as G4

C = ["#0072B2", "#D55E00", "#009E73", "#CC79A7"]
GREY = "#555555"
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.color": "#e3e3e3", "grid.linewidth": 0.6,
                     "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
                     "savefig.dpi": 160, "savefig.bbox": "tight"})


def _save(fig, path):
    fig.savefig(path)
    plt.close(fig)


def p2_fig1(out, Ls):
    pl = PL.Planner(100, 1)
    tab = pl.round0_table()
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    k = [r[0] for r in tab]
    ax[0].plot(k, [r[1] for r in tab], "o-", color=C[0], label="Stop loss")
    ax[0].plot(k, [r[2] for r in tab], "s--", color=C[1], label="Continuation value")
    for kk in PL.table()["continue_set"]:
        ax[0].axvspan(kk - 0.15, kk + 0.15, color=C[2], alpha=0.15, lw=0)
    ax[0].set(xlabel="Round-0 Accept count $k_0$ (of 5)", ylabel="Conditional future social loss",
              title="Exact round-0 Bellman action (L = 100, g = 1)")
    ax[0].legend(frameon=False)
    ax[1].plot(Ls["L"], Ls["bellman"], "-", color=C[2], label="Bellman policy")
    ax[1].plot(Ls["L"], Ls["stop5"], "--", color=C[0], label="Stop after 5")
    ax[1].plot(Ls["L"], Ls["buyall"], ":", color=C[1], label="Buy all rounds")
    ax[1].set(xlabel="Loss of population-inconsistent finalization L", ylabel="Ex ante social objective",
              title="Economic policy depends on the declared loss")
    ax[1].legend(frameon=False)
    _save(fig, out)


def p2_fig2(out):
    path = [5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193, 383, 385, 767, 769, 1535]
    S = np.cumsum(path)
    ks = np.arange(5, 1536)
    idx = np.searchsorted(path, ks)
    cum = S[idx]
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    ax[0].loglog(ks, cum, "-", color=C[0], label="Nominal ladder cumulative seats")
    ax[0].loglog(ks, ks, "--", color=GREY, label="One oracle-sized panel")
    ax[0].loglog(ks, 6 * ks, ":", color=C[1], label="6k envelope")
    ax[0].set(xlabel="Oracle adequate panel size k", ylabel="Evaluator seats purchased", title="First adequate rung")
    ax[0].legend(frameon=False)
    r = cum / ks
    ax[1].semilogx(ks, r, "-", color=C[0])
    ax[1].axhline(6, ls=":", color=C[1], label="Proved factor 6")
    i = int(np.argmax(r))
    ax[1].plot(ks[i], r[i], "o", color=C[3], label=f"Largest integer-grid ratio = {r[i]:.3f} (k = {ks[i]})")
    ax[1].set(xlabel="Oracle adequate panel size k", ylabel="Cumulative seats / k", title="Schedule overhead")
    ax[1].legend(frameon=False, loc="lower right")
    _save(fig, out)


def p2_fig3(out, het):
    rows = het["rows"]
    n = np.array([r["n"] for r in rows])
    lim = 0.5 / H.DRAWS
    floor = 1e-16
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
    for a, key, ev, title, ylab in [(ax[0], "exact_error", "mc_error_events", "Two-stage heterogeneous panel law", "Population-disagreement probability"),
                                    (ax[1], "exact_tail", "mc_tail_events", "Committee-selection stage", r"$P(\bar p_C < \bar p - \gamma/2)$")]:
        ex = np.array([max(r[key], floor) for r in rows])
        a.semilogy(n, ex, "o-", color=C[0], label="Exact")
        mc = np.array([r[ev] / H.DRAWS for r in rows])
        a.semilogy(n[mc > 0], mc[mc > 0], "x", color=C[1], ms=8, mew=1.6, label="Monte Carlo (200,000)")
        a.semilogy(n[mc == 0], np.full((mc == 0).sum(), lim), "v", mfc="none", color=C[1], ms=7,
                   label="Monte Carlo: zero events (plotted at 0.5/200,000)")
        a.set(xlabel="Uniform committee size n", ylabel=ylab, title=title)
    ax[0].semilogy(n, [min(1, r["optimized_bound"]) for r in rows], "--", color=C[2], label="Optimized Serfling + Hoeffding")
    ax[0].semilogy(n, [min(1, r["coarse_bound"]) for r in rows], ":", color=C[3], label=r"Coarse $2e^{-n\gamma^2/2}$")
    ax[1].semilogy(n, [max(min(1, r["serfling_half_gamma"]), floor) for r in rows], "--", color=C[2], label=r"Serfling at $t=\gamma/2$")
    ax[0].legend(frameon=False, fontsize=7)
    ax[1].legend(frameon=False, fontsize=7, loc="lower left")
    fig.suptitle(f"Fixed heterogeneous population: N = 199, p̄ = 0.70, p_L = 0.51, p_H = {H.P_HIGH:.6f}", fontsize=9)
    _save(fig, out)


def p2_figS1(out, mc):
    fig, ax = plt.subplots(figsize=(8, 4.2))
    r = np.arange(len(LD.SCHED))
    for c, g in zip(C, (0.05, 0.1, 0.2, 0.3)):
        e = LD.round_errors(g)
        ax.semilogy(r, np.maximum(e, 1e-300), "-", color=c, label=f"γ = {g} exact")
        ax.semilogy(r, LD.coarse_round_bound(g), ":", color=c, alpha=0.6)
        m = np.array(mc[g]) / 400_000
        ax.semilogy(r[m > 0], m[m > 0], "o", color=c, ms=4)
    ax.set_ylim(1e-16, 2)
    ax.set_xticks(range(0, 18, 2))
    ax.set(xlabel="Round r", ylabel=r"Per-round error $\varepsilon_r$",
           title="Per-round error on the statistical schedule (lines exact, dots Monte Carlo, dotted coarse bound)")
    ax.legend(frameon=False, fontsize=8)
    _save(fig, out)


def p2_figS2_S5(out2, out5, rows, mcpol):
    g = np.array([r["gamma"] for r in rows])
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.semilogy(g, [r["noappeal"] for r in rows], "o-", color=C[0], label="No appeals (π ≡ 0) = ε₀")
    ax.semilogy(g, [r["watcher_error"] for r in rows], "^-", color=C[1], label="Fresh-signal appellant (p_a = 0.9)")
    ax.semilogy(g, [r["union"] for r in rows], ":", color=C[1], label="Fresh-signal union benchmark (Thm K.25)")
    ax.semilogy(g, [max(r["perfect_error"], 1e-300) for r in rows], "d-", color=C[2], label="Perfect appellant (π*), below axis")
    w = np.array([m["watcher_events"] / m["draws"] for m in mcpol])
    ax.semilogy(g[w > 0], w[w > 0], "x", color=GREY, label="Monte Carlo (watcher)")
    ax.set_ylim(1e-6, 1)
    ax.set(xlabel="Agreement margin γ", ylabel=r"$P(d_\tau \neq D_\infty)$", title="End-to-end error by appeal policy")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    _save(fig, out2)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.semilogy(g, [5] * len(g), "o-", color=C[0], label="No appeals")
    ax.semilogy(g, [r["watcher_seats"] for r in rows], "^-", color=C[1], label="Fresh-signal (p_a = 0.9)")
    ax.semilogy(g, [r["perfect_seats"] for r in rows], "d-", color=C[2], label="Perfect (π*), Prop H.4 closed form")
    ax.semilogy(g, [m["perfect_seats"] for m in mcpol], "x", color=GREY, label="Monte Carlo (perfect)")
    ax.semilogy(g, [m["watcher_seats"] for m in mcpol], "+", color=GREY, label="Monte Carlo (watcher)")
    ax.set(xlabel="Agreement margin γ", ylabel="Expected total validators E[G]/g", title="Expected ladder cost by appeal policy")
    ax.legend(frameon=False, fontsize=8)
    _save(fig, out5)


def p2_figS3(out):
    fig, ax = plt.subplots(figsize=(7, 4))
    k = np.arange(6)
    for c, mk, g in zip(C, "osd^", (0.05, 0.1, 0.2, 0.3)):
        ax.plot(k, [LD.flip_probability(g, kk) for kk in k], mk + "-", color=c, label=f"Realized (γ = {g})")
    ax.plot(k, [LD.plug_in_score(kk) for kk in k], "k^--", label="Plug-in score h(γ̂₀, n₁)")
    ax.axhline(2 / 3, ls=":", color=GREY, label="Flat-bond threshold 2/3")
    ax.set(xlabel="Round-0 Accept votes k₀ (of n₀ = 5)", ylabel="Round-1 flip probability",
           title="Uncalibrated margin score vs exact flip probability")
    ax.legend(frameon=False, fontsize=7)
    _save(fig, out)


def p2_figS4(out, mc0):
    gg = np.linspace(0.02, 0.45, 200)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(gg, [LD.round_errors(x)[0] for x in gg], "-", color=C[0], label="Exact binomial")
    ax.plot(LD.GRID, np.array(mc0) / 200_000, "o", color=C[1], ms=3, label="Monte Carlo (200,000)")
    st = [0.1, 0.2, 0.3, 0.4]
    ax.plot(st, [LD.round_errors(x)[0] for x in st], "*", color="k", ms=11,
            label="Exported table (values reproduced in od-by-the-numbers B4)")
    ax.axvline(np.sqrt(np.log(1e6) / 3070), ls=":", color=GREY, label="Top-round Hoeffding margin (od-by-the-numbers A1)")
    ax.set(xlabel="Agreement margin γ", ylabel="Round-0 disagreement probability", title="Round-0 error benchmark")
    ax.legend(frameon=False, fontsize=7)
    _save(fig, out)


def p2_figS6(out):
    from .stats import binom_cdf_le
    n = 1535
    gg = np.linspace(0.01, 0.15, 300)
    ex = np.array([binom_cdf_le(n, 0.5 + x, 767) for x in gg])
    lo, hi = 0.05, 0.07
    for _ in range(60):
        mid = (lo + hi) / 2
        if binom_cdf_le(n, 0.5 + mid, 767) > 1e-6:
            lo = mid
        else:
            hi = mid
    gh = np.sqrt(np.log(1e6) / (2 * n))
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.semilogy(gg, ex, "-", color=C[0], label="Top round: exact binomial (n = 1535)")
    ax.semilogy(gg, np.exp(-2 * n * gg ** 2), "--", color=C[1], label="Hoeffding upper bound")
    ax.axhline(1e-6, color="#999999", lw=1, label="δ = 1e-6")
    ax.axvline(gh, ls=":", color="k", label=f"Hoeffding sufficient = {gh:.4f}")
    ax.axvline(hi, ls=":", color=C[0], label=f"Exact homogeneous threshold = {hi:.5f}")
    ax.set_ylim(1e-12, 1)
    ax.set(xlabel="Agreement margin γ", ylabel="Top-round disagreement probability",
           title="Top-round design margins (values scored in od-by-the-numbers A1, A2)")
    ax.legend(frameon=False, fontsize=7)
    _save(fig, out)


def p4_fig1(out):
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.2))
    q = np.linspace(0, 1, 401)
    Q, QS = np.meshgrid(q, q)
    planner = Q > QS
    private = Q > 2 / 3
    region = np.where(planner & private, 3, np.where(~planner & ~private, 0, np.where(private, 2, 1)))
    from matplotlib.colors import ListedColormap
    cmap = ListedColormap(["#d9e6f2", "#E69F00", C[3], C[2]])
    ax[0].imshow(region, origin="lower", extent=(0, 1, 0, 1), cmap=cmap, vmin=0, vmax=3, aspect="auto")
    ax[0].plot([0, 1], [0, 1], "k-", label="Planner boundary q = q*")
    ax[0].axvline(2 / 3, ls="--", color=C[0], label="Flat-bond threshold q = 2/3")
    for x, y, s in [(0.2, 0.75, "Aligned stop"), (0.42, 0.2, "Premature stop"), (0.83, 0.92, "Excess appeal"), (0.83, 0.35, "Aligned continue")]:
        ax[0].text(x, y, s, ha="center", fontsize=8, weight="bold", bbox=dict(fc="white", ec="none", alpha=0.8))
    ax[0].set(xlabel="Calibrated payout-event probability q", ylabel="Planner threshold q*",
              title="A. Planner action versus flat-bond action")
    ax[0].grid(False)
    ax[0].legend(fontsize=7, loc="upper left")
    gs = np.linspace(0, 1.4, 1401)
    o = [G4.entry_outcomes(10, 1.0, 0.3, g) for g in gs]
    ax[1].plot(gs, [x["p"] for x in o], "-", color=C[0], label="Submit probability p")
    ax[1].plot(gs, [x["no_appeal"] for x in o], "--", color=C[1], label="No effective appeal")
    ax[1].plot(gs, [x["redundant_over_N"] for x in o], "-.", color=C[2], label="Redundant submissions / N")
    for x, s in [(0.03, "all submit"), (1.3, "none submit")]:
        ax[1].axvline(x, ls=":", color="k", lw=1)
        ax[1].text(x + 0.01, 0.05, s, rotation=90, fontsize=7)
    ax[1].set(xlabel="Per-submission race cost g", ylabel="Equilibrium probability / normalized waste",
              title="B. First-valid-transaction preemption (N = 10, v = 1, s = 0.3)", xlim=(0, 1.4), ylim=(0, 1))
    ax[1].legend(frameon=False, fontsize=7, loc="upper center")
    _save(fig, out)


def p4_fig2(out):
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.2))
    lad = G4.appeal_ladder()
    ax[0].semilogy(range(1, 9), lad, "o-", color=C[0])
    for i, v in enumerate(lad, 1):
        ax[0].annotate(str(v), (i, v), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8)
    ax[0].set(xlabel="Nominal validator-appeal index", ylabel="Required bond B_val / W = n′",
              title="A. Capital locked by the nominal appeal ladder")
    B = np.logspace(0, np.log10(2000), 600)
    for c, ls, N in zip((C[1], C[0], C[2]), ("-", "--", "-."), (1, 5, 20)):
        ax[1].semilogx(B, [G4.availability(b, N) for b in B], ls, color=c, label=f"N = {N}")
    ax[1].set(xlabel="Bond B/W", ylabel="P(at least one actor can post the bond)", ylim=(0, 1), xlim=(1, 2000),
              title="B. Capital-only availability (lognormal, median 100W, σ = 1)")
    ax[1].legend(frameon=False, title="Independent actors", fontsize=8)
    _save(fig, out)
