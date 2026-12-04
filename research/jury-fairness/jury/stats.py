"""Small, dependency-light statistics helpers (exact tails, corrections, bootstrap p)."""
from __future__ import annotations

import numpy as np
from scipy.stats import binom


def sum_of_binomials_pmf(ns, ps) -> np.ndarray:
    """Exact pmf of sum_e Binomial(n_e, p_e) (independent), by convolution."""
    pmf = np.array([1.0])
    for n, p in zip(ns, ps):
        n = int(n)
        if n == 0:
            continue
        pmf = np.convolve(pmf, binom.pmf(np.arange(n + 1), n, p))
    return pmf


def two_sided_p(pmf: np.ndarray, x: int) -> float:
    """Two-sided exact p: twice the smaller tail, capped at 1 (the 'doubling' convention)."""
    x = int(x)
    lo = pmf[: x + 1].sum()
    hi = pmf[x:].sum()
    return float(min(1.0, 2 * min(lo, hi)))


def holm(p) -> np.ndarray:
    p = np.asarray(p, float)
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj


def bh(p) -> np.ndarray:
    """Benjamini-Hochberg q-values."""
    p = np.asarray(p, float)
    m = len(p)
    order = np.argsort(p)
    q = np.empty(m)
    prev = 1.0
    for rank in range(m - 1, -1, -1):
        i = order[rank]
        prev = min(prev, p[i] * m / (rank + 1))
        q[i] = prev
    return q


def g_stat(obs, exp) -> float:
    obs = np.asarray(obs, float)
    exp = np.asarray(exp, float)
    m = obs > 0
    return float(2 * (obs[m] * np.log(obs[m] / exp[m])).sum() - 2 * (obs - exp).sum())


def pearson(obs, exp, var=None) -> float:
    obs = np.asarray(obs, float)
    exp = np.asarray(exp, float)
    var = exp if var is None else np.asarray(var, float)
    return float(((obs - exp) ** 2 / var).sum())


def mc_p(observed: float, null: np.ndarray) -> float:
    """Monte Carlo p-value with the +1 correction (Davison & Hinkley 1997)."""
    null = np.asarray(null)
    return float((1 + (null >= observed - 1e-12).sum()) / (1 + len(null)))


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))
