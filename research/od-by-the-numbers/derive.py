# %% [markdown]
# # Optimistic Democracy by the numbers: a runnable walkthrough
#
# This script re-derives, from first principles, the numeric diagnostics that
# GenLayer Whitepaper v2 lists in its Appendix A, plus the supporting figures
# printed next to them in Part 2 of the research series. It is written as a
# notebook: each `# %%` block is one cell, and you can run it top to bottom
#
#     python3 derive.py            # prints every check, writes results.json and figures/
#
# Requirements: Python 3.9+, mpmath, matplotlib. No network access is used.
#
# Sources (pinned; see PREREGISTRATION.md for SHA-256 of both PDFs):
#   WP = genlayer-whitepaper-v2.pdf  (github.com/genlayerlabs/research @ 9ffae92)
#   P2 = part-2-adaptive-economic-disambiguation.pdf (same commit)

# %%
import json
import math
import time
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

import mpmath as mp

T0 = time.time()
HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
FIG.mkdir(exist_ok=True)
mp.mp.dps = 60  # 60 significant digits for every real-valued calculation

RESULTS = {}  # id -> dict(printed=..., derived=..., verdict=...)


def record(fid, printed, derived, verdict, note=""):
    RESULTS[fid] = {"printed": printed, "derived": derived, "verdict": verdict, "note": note}
    print(f"[{fid}] printed {printed!s:<28} derived {derived!s:<34} -> {verdict}" + (f"  ({note})" if note else ""))


def classify_decimal(printed_str, value):
    """Pre-registered rule: round `value` to the number of decimals printed.
    Equal -> exact; off by one unit in the last printed digit -> approximate."""
    decimals = len(printed_str.split(".")[1]) if "." in printed_str else 0
    unit = Fraction(1, 10 ** decimals)
    printed = Fraction(printed_str)
    exact = Decimal(mp.nstr(mp.mpf(value), 50, min_fixed=-100, max_fixed=100))
    rounded = Fraction(exact.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))
    gap = abs(rounded - printed)
    if gap == 0:
        return "reproduced exactly"
    if gap == unit:
        return "reproduced approximately"
    return "not reproduced"


# %% [markdown]
# ## 1. Why a majority committee at all?
#
# One validator running an LLM is a noisy judge: on a given question it says
# "agree" with some probability. Call the *population* acceptance rate mu, the
# share of all possible evaluator runs (model, prompt randomness, web fetch...)
# that would agree. The paper's reference decision is
#
#     D_inf = 1 if mu >= 1/2 else 0
#
# i.e. what an infinitely large committee would decide. A committee of n
# independent votes reproduces D_inf unless a majority happens to land on the
# wrong side. The paper calls gamma = |mu - 1/2| the *clarity* of the task.
#
# For a task with mu = 1/2 + gamma (so D_inf = accept) the committee errs when
# at most floor(n/2) of n votes agree. Number of agree votes X ~ Binomial(n, p)
# with p = 1/2 + gamma, so
#
#     error(n, gamma) = P(X <= floor(n/2)) = sum_{k=0}^{floor(n/2)} C(n,k) p^k (1-p)^(n-k)
#
# (n is always odd on the GenLayer ladder, so there are no ties.)


# %%
def exact_majority_error(n, gamma):
    """P(Binomial(n, 1/2+gamma) <= floor(n/2)), summed exactly term by term at 60 digits."""
    p = mp.mpf(1) / 2 + mp.mpf(gamma)
    q = 1 - p
    return mp.fsum(mp.binomial(n, k) * p**k * q ** (n - k) for k in range(n // 2 + 1))


def hoeffding_bound(n, gamma):
    """Hoeffding: P(mean of n votes deviates below its mean by >= gamma) <= exp(-2 n gamma^2)."""
    return mp.e ** (-2 * n * mp.mpf(gamma) ** 2)


for g in ("0.05", "0.1", "0.2"):
    row = [f"{float(exact_majority_error(n, mp.mpf(g))):.2e}" for n in (1, 5, 25, 101, 401)]
    print(f"gamma={g:<5} error at n=1,5,25,101,401: {row}")

# %% [markdown]
# Two lessons appear immediately, and they are the whitepaper's "four ideas":
#
# * error falls exponentially with n, and the exponent scales with gamma^2:
#   halving clarity needs about four times the committee for the same error;
# * at gamma = 0 (a genuine coin-flip question) error stays at 1/2 for every n.
#   No committee size repairs a task whose population sits on the threshold.
#
# And the guarantee is about reproducing D_inf, the declared population's
# decision. If every model shares the same mistake, D_inf itself is wrong and a
# bigger committee reproduces that mistake more reliably. That is what
# "certifies reproducibility, not truth" means (WP p. 5).

# %% Figure 1: error vs committee size
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 130,
})

ns = list(range(1, 402, 4))
mp.mp.dps = 20  # plots need ~3 digits; checked figures below use 60
fig, ax = plt.subplots(figsize=(7, 4.2))
for g, col in (("0.05", BLUE), ("0.1", ORANGE), ("0.2", AQUA)):
    ex = [float(exact_majority_error(n, mp.mpf(g))) for n in ns]
    hb = [min(1.0, float(hoeffding_bound(n, mp.mpf(g)))) for n in ns]
    ax.plot(ns, ex, color=col, lw=2)
    ax.plot(ns, hb, color=col, lw=1.4, ls="--")
    i_lab = next((i for i, v in enumerate(ex) if v < 1e-13), len(ns) - 1)  # keep label inside the axes
    ax.annotate(f"γ = {g}", (ns[i_lab], ex[i_lab]), xytext=(6, 0), textcoords="offset points", color=INK, va="center")
ax.set_yscale("log")
ax.set_ylim(1e-15, 1)
ax.set_xlim(0, 450)
ax.set_xlabel("committee size n (independent votes)")
ax.set_ylabel("P(majority disagrees with D∞)")
ax.set_title("Clearer tasks need far fewer validators\nsolid: exact binomial  ·  dashed: Hoeffding bound exp(−2nγ²)", loc="left", color=INK)
fig.tight_layout()
fig.savefig(FIG / "fig1_error_vs_size.png")
plt.close(fig)
mp.mp.dps = 60

# %% [markdown]
# ## 2. Figure A1: the Hoeffding-sufficient margin, gamma ~ 0.0671
#
# Printed: "At n = 1535 and target disagreement probability 10^-6, Hoeffding
# supplies the sufficient margin gamma ~ 0.0671" (WP p. 9; also Appendix A p. 15
# and P2 Example J.2, which writes it as sqrt(ln(10^6)/3070)).
#
# Hoeffding's inequality for n independent {0,1} votes with mean 1/2 + gamma:
#
#     P(error) <= exp(-2 n gamma^2)
#
# Set the right side equal to delta and solve:
#
#     gamma_H = sqrt( ln(1/delta) / (2n) ) = sqrt( ln(10^6) / 3070 )
#
# Any task at least this clear is guaranteed to meet the target. It is
# *sufficient*, not necessary: Hoeffding throws away information about the
# exact binomial shape.

# %%
N_TOP = 1535
DELTA = mp.mpf(10) ** -6
gamma_H = mp.sqrt(mp.log(1 / DELTA) / (2 * N_TOP))
print("2n =", 2 * N_TOP, " ln(10^6) =", mp.nstr(mp.log(10**6), 20))
print("gamma_H =", mp.nstr(gamma_H, 20))
record("A1", "0.0671", mp.nstr(gamma_H, 12), classify_decimal("0.0671", gamma_H))

# %% [markdown]
# ## 3. Figure A2: the exact binomial margin, gamma ~ 0.06043
#
# Printed: "exact homogeneous binomial calculation reaches the target at about
# 0.06043 (Figure 7)" (WP p. 9-10, p. 15; P2 p. 24).
#
# Instead of bounding the error, compute it. With 1535 votes the committee
# errs when at most 767 agree, so we need the smallest gamma such that
#
#     P( Binomial(1535, 1/2 + gamma) <= 767 ) <= 10^-6
#
# The error is strictly decreasing in gamma, so bisection finds it. Each
# evaluation sums 768 exact terms at 60 significant digits.

# %%
def solve_exact_margin(n, delta, iters=80):
    lo, hi = mp.mpf(0), mp.mpf("0.5")  # gamma = 1/2 means every vote agrees: error 0
    for _ in range(iters):  # 80 halvings of an interval of 0.5 -> width ~4e-25
        mid = (lo + hi) / 2
        if exact_majority_error(n, mid) <= delta:
            hi = mid
        else:
            lo = mid
    return hi


gamma_E = solve_exact_margin(N_TOP, DELTA)
print("gamma_exact =", mp.nstr(gamma_E, 20))
print("check: error at gamma_exact =", mp.nstr(exact_majority_error(N_TOP, gamma_E), 15))
print("ratio Hoeffding / exact =", mp.nstr(gamma_H / gamma_E, 8))
record("A2", "0.06043", mp.nstr(gamma_E, 12), classify_decimal("0.06043", gamma_E))

# %% [markdown]
# A sanity check by normal approximation. The agree count has mean
# 767.5 + 1535*gamma and sd sqrt(1535 p q). With the continuity correction the
# committee errs when the count falls below 767.5, which is 1535*gamma / sd
# standard deviations below the mean. The one-sided 10^-6 normal quantile is
# z ~ 4.753, so gamma ~ z * sqrt(p q / 1535) with p q = 1/4 - gamma^2 (solved by
# iteration). That gives about 0.06022, 0.0002 below the exact answer: this far
# out, the normal curve slightly understates the binomial tail, which is why
# the paper computes the tail exactly.
# Hoeffding's 0.0671 is about 11% larger than exact: that is the price of a bound
# that holds for every distribution on [0, 1] with the same mean.

# %%
z = -mp.sqrt(2) * mp.erfinv(2 * DELTA - 1)
gamma_normal = mp.mpf("0.06")
for _ in range(50):  # fixed point of gamma = z * sqrt((1/4 - gamma^2) / n)
    gamma_normal = z * mp.sqrt((mp.mpf(1) / 4 - gamma_normal**2) / N_TOP)
print("normal-approximation margin (with continuity correction) =", mp.nstr(gamma_normal, 8))
RESULTS["A2"]["normal_approx_cross_check"] = mp.nstr(gamma_normal, 8)

# %% Figure 3 (top-round margins, after WP Figure 7)
mp.mp.dps = 20  # plot precision
gs = [mp.mpf(i) / 2000 for i in range(60, 181)]  # gamma 0.030 .. 0.090
fig, ax = plt.subplots(figsize=(7, 4.2))
ax.plot([float(g) for g in gs], [float(exact_majority_error(N_TOP, g)) for g in gs], color=BLUE, lw=2, label="exact binomial, n = 1535")
ax.plot([float(g) for g in gs], [float(hoeffding_bound(N_TOP, g)) for g in gs], color=ORANGE, lw=2, ls="--", label="Hoeffding bound exp(−2nγ²)")
ax.axhline(1e-6, color=INK2, lw=1, ls=":")
ax.text(0.0305, 1.6e-6, "target 10⁻⁶", color=INK2)
for g, lab, col, off, ha in ((gamma_E, "exact γ ≈ 0.06043", BLUE, (-8, -18), "right"), (gamma_H, "Hoeffding γ ≈ 0.0671", ORANGE, (8, 8), "left")):
    ax.plot([float(g)], [1e-6], "o", ms=8, color=col, mec="white", mew=2)
    ax.annotate(lab, (float(g), 1e-6), xytext=off, textcoords="offset points", ha=ha, color=INK)
ax.set_yscale("log")
ax.set_xlabel("clarity γ = |μ − 1/2|")
ax.set_ylabel("P(top round disagrees with D∞)")
ax.set_title("Where each method reaches 10⁻⁶ at n = 1535", loc="left", color=INK)
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig(FIG / "fig3_top_round_margins.png")
plt.close(fig)
mp.mp.dps = 60

# %% [markdown]
# ## 4. Figure A3: the nominal size ladder 5, 7, 11, 13, ..., 767, 769, 1535, 1537
#
# Printed: "The nominal FeeManager entries are 5, 7, 11, 13, ..., 767, 769,
# 1535, 1537" (WP p. 7, Appendix A). P2 Definition D.1 gives the rule:
# appeal rounds are "previous normal + 2"; normal rounds are "each ~ 2 x
# previous normal + 1".
#
# Where does 2n+1 come from? WP p. 7: a successor "can combine the prior
# normal committee (minus its leader) with the appeal jury". So
#
#     appeal_j     = normal_j + 2
#     normal_{j+1} = (normal_j - 1) + appeal_j = 2 * normal_j + 1
#
# Starting from 5 this gives normal_j = 6 * 2^j - 1 and appeal_j = 6 * 2^j + 1
# (P2 Corollary A.14 uses exactly these closed forms).

# %%
def build_ladder(first=5, cap=1537):
    ladder, normal = [], first
    while True:
        appeal = normal + 2
        ladder += [normal, appeal]
        if appeal >= cap:
            return ladder
        normal = (normal - 1) + appeal


LADDER = build_ladder()
print("ladder (", len(LADDER), "entries):", LADDER)
assert all(LADDER[2 * j] == 6 * 2**j - 1 and LADDER[2 * j + 1] == 6 * 2**j + 1 for j in range(len(LADDER) // 2))
printed_head, printed_tail = [5, 7, 11, 13], [767, 769, 1535, 1537]
ok = LADDER[:4] == printed_head and LADDER[-4:] == printed_tail
record("A3", "5, 7, 11, 13, ..., 767, 769, 1535, 1537", f"{len(LADDER)} entries, {LADDER[:4]} ... {LADDER[-4:]}",
       "reproduced exactly" if ok else "not reproduced",
       "the elided middle is 23, 25, 47, 49, 95, 97, 191, 193, 383, 385")
RESULTS["A3"]["full_ladder"] = LADDER

# %% [markdown]
# ## 5. Figure A4: "N = 1543 gives a 1535-member successor after eight juries"
#
# Printed: WP p. 8 and Appendix A; P2 Remark D.2.
#
# Appeal juries must be drawn from validators not yet used on this
# transaction ("previously unconsumed"). Normal successors reuse the survivors
# and need no fresh validators when the prior committee and the jury already
# add up to the new size. So along the path
#
#     5 -> jury 7 -> 11 -> jury 13 -> 23 -> ... -> 767 -> jury 769 -> 1535
#
# the fresh validators consumed are 5 + 7 + 13 + 25 + 49 + 97 + 193 + 385 + 769.

# %%
juries = LADDER[1::2][:8]
consumed = LADDER[0] + sum(juries)
successor = (LADDER[-4] - 1) + LADDER[-3]  # (767 - 1) + 769
print("eight juries:", juries, " sum =", sum(juries))
print("validators consumed = 5 +", sum(juries), "=", consumed)
print("successor size = 766 + 769 =", successor)
print("unconsumed left for a ninth jury of", LADDER[-1], ":", 1543 - consumed)
print("cross-check: every successor drops one leader -> 1543 - 8 =", 1543 - 8)
ok = consumed == 1543 and successor == 1535 and 1543 - consumed < LADDER[-1]
record("A4", "N = 1543 -> 1535 after eight juries", f"consumed {consumed}; successor {successor}; {1543 - consumed} left",
       "reproduced exactly" if ok else "not reproduced",
       "1543 is the smallest validator set that can seat all eight juries")
RESULTS["A4"].update({"juries": juries, "consumed": consumed, "successor": successor})

# Figure 2: the ladder and the capacity path
fig, ax = plt.subplots(figsize=(7.5, 4.2))
xs = range(len(LADDER))
cols = [BLUE if i % 2 == 0 else ORANGE for i in xs]
ax.bar(xs, LADDER, color=cols, width=0.8, edgecolor="white", linewidth=2)
cum = [LADDER[0]]
for j in juries:
    cum.append(cum[-1] + j)
ax.step([0] + [2 * i + 1 for i in range(8)], cum, where="post", color=AQUA, lw=2)
ax.text(0.5, 350, "green: fresh validators consumed so far\n(5 + 7 + 13 + ... + 769 = 1543 at the 8th jury)", color=INK, fontsize=9)
for i, v in enumerate(LADDER):
    if i in (0, 1, 15, 16, 17):
        ax.text(i, v * 1.12, str(v), ha="center", color=INK, fontsize=8)
ax.set_yscale("log")
ax.set_xticks(list(xs))
ax.set_xticklabels([f"{'N' if i % 2 == 0 else 'A'}{i // 2}" for i in xs], fontsize=7)
ax.set_xlabel("round (N = normal committee, A = appeal jury)")
ax.set_ylabel("validators (log scale)")
ax.set_title("The nominal size ladder: normal rounds (blue) and appeal juries (orange)", loc="left", color=INK)
fig.tight_layout()
fig.savefig(FIG / "fig2_ladder.png")
plt.close(fig)

# %% [markdown]
# ## 6. Figure A5: the successor threshold floor(1535/2) + 1 = 768
#
# "Strict majority of the realized committee length" (WP p. 8). For an odd
# committee of n, the smallest strict majority is floor(n/2) + 1.
# P2 Remark D.11 adds the contrast: a threshold frozen at the active set of
# 1543 would have been floor(1543/2) + 1 = 772 (Tier B, figure B2).

# %%
thr = N_TOP // 2 + 1
record("A5", "768", thr, "reproduced exactly" if thr == 768 else "not reproduced")
thr_frozen = 1543 // 2 + 1
record("B2", "772", thr_frozen, "reproduced exactly" if thr_frozen == 772 else "not reproduced")

# %% [markdown]
# ## 7. Tier B: supporting figures
#
# ### B1 and B4: small committees, exact versus bound
# WP p. 8: "At gamma = 0.2 the model's 5-vote round disagrees with that decision
# 16.3% of the time". P2 p. 20 prints a five-row table. Its last column uses
# the bound P2 applies at n = 5, 2 exp(-n gamma^2 / 2), which drops below 1
# ("becomes informative") once n > 2 ln(2) / gamma^2.

# %%
B4_PRINT = {"0.10": ("31.7", 139), "0.20": ("16.3", 35), "0.30": ("5.8", 16), "0.40": ("0.86", 9), "0.45": ("0.12", 7)}
b4_ok, b4_rows = True, []
for g, (pct, nmin) in B4_PRINT.items():
    e = exact_majority_error(5, mp.mpf(g)) * 100
    v = classify_decimal(pct, e)
    # smallest integer n strictly greater than 2 ln 2 / gamma^2
    thresh = 2 * mp.log(2) / mp.mpf(g) ** 2
    n_inf = int(mp.floor(thresh)) + 1
    b4_rows.append({"gamma": g, "printed_pct": pct, "exact_pct": mp.nstr(e, 10), "pct_verdict": v,
                    "printed_n": nmin, "derived_n": n_inf, "threshold": mp.nstr(thresh, 8)})
    b4_ok &= v == "reproduced exactly" and n_inf == nmin
    print(f"  gamma {g}: exact {mp.nstr(e, 8)}% (printed {pct}%, {v}); n > {mp.nstr(thresh, 6)} -> {n_inf} (printed {nmin})")
e02 = exact_majority_error(5, mp.mpf("0.2")) * 100
record("B1", "16.3%", mp.nstr(e02, 10) + "%", classify_decimal("16.3", e02))
record("B4", "five-row table", "see rows", "reproduced exactly" if b4_ok else "not reproduced")
RESULTS["B4"]["rows"] = b4_rows

# %% [markdown]
# ### B5: a leader that always agrees with itself (P2 Proposition E.6)
# Four ordinary seats vote Agree with probability pA; the leader always votes
# Agree. The panel accepts when at least 2 of the 4 agree. If the population
# target is Accept, error = P(X <= 1); if Reject, error = P(X >= 2).

# %%
def binom_cdf(n, p, k):
    p = mp.mpf(p)
    return mp.fsum(mp.binomial(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


b5 = {
    "accept, pA=0.70 (8.4%)": ("8.4", binom_cdf(4, "0.7", 1) * 100),
    "reject, pA=0.30 (34.8%)": ("34.8", (1 - binom_cdf(4, "0.3", 1)) * 100),
    "reject, pA=0.20 (18.1%)": ("18.1", (1 - binom_cdf(4, "0.2", 1)) * 100),
    "five exchangeable, 0.20 (5.8%)": ("5.8", (1 - binom_cdf(5, "0.2", 2)) * 100),
}
b5_ok = True
for k, (pr, val) in b5.items():
    v = classify_decimal(pr, val)
    b5_ok &= v == "reproduced exactly"
    print(f"  {k:<32} exact {mp.nstr(val, 8)}% -> {v}")
record("B5", "8.4%, 34.8%, 18.1%, 5.8%", ", ".join(mp.nstr(v, 5) + "%" for _, v in b5.values()),
       "reproduced exactly" if b5_ok else "not reproduced")

# %% [markdown]
# ### B3: the "less than six times" schedule coefficient (P2 Corollary A.14)
# Walk up the non-repeated ladder 5, 7, ..., 769, 1535. If the adequate panel
# size k is just above rung j-1, an oracle that stops at the first adequate
# rung has paid S_j = n_0 + ... + n_j seats. The worst ratio S_j / n_{j-1} is
# the coefficient chi.

# %%
path = LADDER[:-1]  # stop at 1535: the first capacity-size round
S = [sum(path[: j + 1]) for j in range(len(path))]
ratios = [Fraction(S[j], path[j - 1]) for j in range(1, len(path))]
chi = max(ratios)
jmax = ratios.index(chi) + 1
print("cumulative work through 1535 =", S[-1])
print("chi =", chi, "=", f"{float(chi):.4f}", " at transition", path[jmax - 1], "->", path[jmax])
tight = Fraction(S[-1], path[-2] + 1)
print("integer-grid ratio =", tight, "=", f"{float(tight):.4f}")
ok = (chi == Fraction(4595, 769) and classify_decimal("5.9753", mp.mpf(chi.numerator) / chi.denominator) == "reproduced exactly"
      and tight == Fraction(4595, 770) and classify_decimal("5.9675", mp.mpf(tight.numerator) / tight.denominator) == "reproduced exactly")
record("B3", "4595/769 ~ 5.9753; 4595/770 ~ 5.9675", f"{chi} ~ {float(chi):.4f}; {tight} ~ {float(tight):.4f}",
       "reproduced exactly" if ok else "not reproduced")

# Figure 4: work ratio per rung
fig, ax = plt.subplots(figsize=(7, 3.6))
ax.plot(range(1, len(path)), [float(r) for r in ratios], "o-", color=BLUE, lw=2, ms=8, mec="white", mew=2)
ax.axhline(6, color=INK2, ls=":", lw=1)
ax.text(1, 6.1, "6× bound", color=INK2)
ax.annotate("4595/769 ≈ 5.975", (jmax, float(chi)), xytext=(-120, -125), textcoords="offset points", color=INK,
            arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
ax.set_ylim(2.2, 6.5)
ax.set_xticks(range(1, len(path)))
ax.set_xticklabels([str(n) for n in path[1:]], rotation=60, fontsize=7)
ax.set_xlabel("rung reached")
ax.set_ylabel("seats paid ÷ previous rung")
ax.set_title("Climbing the ladder costs under 6× one adequate panel", loc="left", color=INK)
fig.tight_layout()
fig.savefig(FIG / "fig4_ladder_work.png")
plt.close(fig)

# %% [markdown]
# ## 8. What each rung buys (teaching table, not a paper figure)
#
# For every normal-round size on the ladder: how clear must a task be for one
# round of that size to reproduce D_inf with probability 1 - 10^-3 and
# 1 - 10^-6, exact binomial versus Hoeffding? Read it as "the committee size
# buys clarity resolution": each doubling of n shrinks the needed gamma by about
# 1/sqrt(2). Hoeffding values above 1/2 mean the bound can never certify that
# target at that size, even for a task every evaluator agrees on 99% of the time.
# A neat coincidence: Hoeffding at n = 767 for 10^-3 is 0.0671, the same as at
# n = 1535 for 10^-6, because doubling the committee squares the bound.

# %%
RUNG_TABLE = []
mp.mp.dps = 25  # 4 printed decimals need far less than 25 digits
for n in LADDER[0::2]:
    row = {"n": n}
    for tag, d in (("1e-3", mp.mpf(10) ** -3), ("1e-6", DELTA)):
        row[f"exact_{tag}"] = float(solve_exact_margin(n, d, iters=40))
        row[f"hoeffding_{tag}"] = float(mp.sqrt(mp.log(1 / d) / (2 * n)))
    RUNG_TABLE.append(row)
    print(f"  n={n:>5}: exact {row['exact_1e-3']:.4f} / {row['exact_1e-6']:.4f}   Hoeffding {row['hoeffding_1e-3']:.4f} / {row['hoeffding_1e-6']:.4f}")

mp.mp.dps = 60

# %% [markdown]
# ## 9. Summary

# %%
elapsed = time.time() - T0
summary = {
    "sources": {"repo": "github.com/genlayerlabs/research", "commit": "9ffae92cf4d102a8527a074eafbbd830af2ea721"},
    "precision_digits": mp.mp.dps,
    "results": RESULTS,
    "rung_table": RUNG_TABLE,
    "runtime_seconds": round(elapsed, 2),
}
(HERE / "results.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
print(f"\n{sum(r['verdict'] == 'reproduced exactly' for r in RESULTS.values())}/{len(RESULTS)} reproduced exactly;"
      f" runtime {elapsed:.1f} s")
