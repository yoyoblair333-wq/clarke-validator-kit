"""Part 2, §3.3 / Figure 3 / §S1 second pipeline: heterogeneous finite population.

199 validators: 100 with agreement probability 0.51 and 99 with p_H chosen so the
arithmetic mean is exactly 0.70 (p_H = 88.3/99 ≈ 0.891919). A committee of odd size n
is a uniform draw without replacement; given the committee, ballots are independent
(Poisson–Binomial). The panel errs when Accept-for-the-reference ballots are not a
strict majority.
"""
import numpy as np

from .stats import binom_pmf, hypergeom_pmf, wilson, Z999  # noqa: F401  (re-exported for run_all)

N_POP, N_LOW, P_LOW = 199, 100, 0.51
P_BAR = 0.70
P_HIGH = (N_POP * P_BAR - N_LOW * P_LOW) / (N_POP - N_LOW)
GAMMA = P_BAR - 0.5
SIZES = (5, 7, 11, 13, 23, 25, 47, 49, 95, 97, 191, 193, 199)
SEED = 20260804
DRAWS = 200_000


def exact_error(n):
    """Hypergeometric committee composition mixed with Poisson–Binomial ballot tails."""
    hj = hypergeom_pmf(N_POP, N_LOW, n)
    m = (n - 1) // 2
    tot = 0.0
    for j in range(n + 1):
        if hj[j] == 0:
            continue
        a = binom_pmf(j, P_LOW)
        b = binom_pmf(n - j, P_HIGH)
        bcdf = np.cumsum(b)
        # P(Sa + Sb <= m) = sum_a P(Sa=a) P(Sb <= m - a)
        s = 0.0
        for x in range(min(j, m) + 1):
            s += a[x] * bcdf[min(m - x, n - j)]
        tot += hj[j] * s
    return tot


def committee_mean(j, n):
    return (j * P_LOW + (n - j) * P_HIGH) / n


def exact_committee_tail(n, t=GAMMA / 2):
    """P(p̄_C < p̄ − t), strict inequality."""
    hj = hypergeom_pmf(N_POP, N_LOW, n)
    return float(sum(hj[j] for j in range(n + 1) if committee_mean(j, n) < P_BAR - t - 1e-15))


def serfling(n, t):
    if n >= N_POP:
        return 0.0
    return float(np.exp(-2 * n * t * t / (1 - (n - 1) / N_POP)))


def optimized_bound(n, gamma=GAMMA):
    """Theorem C.4: inf_t e^{-2n(γ−t)²} + e^{-2nt²/(1−(n−1)/N)}; n = N uses e^{-2nγ²}."""
    if n >= N_POP:
        return float(np.exp(-2 * n * gamma ** 2))
    f = lambda t: np.exp(-2 * n * (gamma - t) ** 2) + np.exp(-2 * n * t ** 2 / (1 - (n - 1) / N_POP))
    ts = np.linspace(0, gamma, 20001)[1:-1]
    i = int(np.argmin(f(ts)))
    lo, hi = ts[max(i - 1, 0)], ts[min(i + 1, len(ts) - 1)]
    g = (5 ** 0.5 - 1) / 2
    for _ in range(100):
        a, b = hi - g * (hi - lo), lo + g * (hi - lo)
        if f(a) < f(b):
            hi = b
        else:
            lo = a
    return float(f((lo + hi) / 2))


def coarse_bound(n, gamma=GAMMA):
    return float(2 * np.exp(-n * gamma ** 2 / 2))


def monte_carlo(sizes=SIZES, draws=DRAWS, seed=SEED):
    """Seeded simulation: committee composition, then ballots. Returns per-size event counts."""
    rng = np.random.default_rng(seed)
    out = {}
    for n in sizes:
        j = rng.hypergeometric(N_LOW, N_POP - N_LOW, n, size=draws)
        s = rng.binomial(j, P_LOW) + rng.binomial(n - j, P_HIGH)
        err = int((s <= (n - 1) // 2).sum())
        tail = int((committee_mean(j, n) < P_BAR - GAMMA / 2 - 1e-15).sum())
        out[n] = dict(error_events=err, tail_events=tail)
    return out


def run():
    mc = monte_carlo()
    rows = []
    for n in SIZES:
        e, t = exact_error(n), exact_committee_tail(n)
        ce, ct = mc[n]["error_events"], mc[n]["tail_events"]
        rows.append(dict(
            n=n, exact_error=e, exact_tail=t,
            optimized_bound=optimized_bound(n), coarse_bound=coarse_bound(n),
            serfling_half_gamma=serfling(n, GAMMA / 2),
            mc_error_events=ce, mc_tail_events=ct, draws=DRAWS,
            mc_error_ci95=wilson(ce, DRAWS), mc_tail_ci95=wilson(ct, DRAWS),
            mc_error_ci999=wilson(ce, DRAWS, Z999), mc_tail_ci999=wilson(ct, DRAWS, Z999),
        ))
    return dict(p_high=P_HIGH, gamma=GAMMA, seed=SEED, rows=rows)
