"""Small exact statistics, standard library only."""
from math import comb, sqrt


def wilson(k, n, z=1.959964):
    """95% Wilson score interval for k successes in n, as (low, high) proportions."""
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - h) / d), min(1.0, (c + h) / d))


def binom_two_sided(k, n, p=0.5):
    """Exact two-sided binomial test: sum of probabilities of outcomes no more likely than k."""
    if n == 0:
        return 1.0
    pk = comb(n, k) * p ** k * (1 - p) ** (n - k)
    tot = 0.0
    for i in range(n + 1):
        pi = comb(n, i) * p ** i * (1 - p) ** (n - i)
        if pi <= pk * (1 + 1e-9):
            tot += pi
    return min(1.0, tot)


def mcnemar_exact(b, c):
    """Exact McNemar test on the two discordant counts (binomial, p = 0.5)."""
    return binom_two_sided(min(b, c), b + c) if b + c else 1.0
