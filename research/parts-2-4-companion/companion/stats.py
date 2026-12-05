"""Small numerical helpers (log-space binomial, Wilson interval, normal CDF)."""
from math import erfc, lgamma, log, sqrt, exp

import numpy as np


def log_binom_pmf(n, p):
    k = np.arange(n + 1)
    lc = np.array([lgamma(n + 1) - lgamma(i + 1) - lgamma(n - i + 1) for i in range(n + 1)])
    with np.errstate(divide="ignore"):
        return lc + k * np.log(p) + (n - k) * np.log1p(-p)


def binom_pmf(n, p):
    return np.exp(log_binom_pmf(n, p))


def binom_cdf_le(n, p, m):
    """P(Bin(n, p) <= m), summed in log space so tiny tails keep full relative accuracy."""
    if m < 0:
        return 0.0
    if m >= n:
        return 1.0
    lp = log_binom_pmf(n, p)[: m + 1]
    mx = lp.max()
    return float(exp(mx) * np.exp(lp - mx).sum())


def hypergeom_pmf(N, K, n):
    """P(j successes) when drawing n of N without replacement, K successes in the population."""
    out = np.zeros(n + 1)
    def lc(a, b):
        return lgamma(a + 1) - lgamma(b + 1) - lgamma(a - b + 1)
    tot = lc(N, n)
    for j in range(max(0, n - (N - K)), min(n, K) + 1):
        out[j] = exp(lc(K, j) + lc(N - K, n - j) - tot)
    return out


def wilson(x, n, z=1.959963984540054):
    ph = x / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


Z999 = 3.290526731491926


def norm_cdf(x):
    return 0.5 * erfc(-x / sqrt(2.0))
