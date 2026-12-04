"""Small, dependency-free statistics helpers."""
import math


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def fisher_two_sided(a, b, c, d):
    """2x2 table [[a, b], [c, d]] -> two-sided Fisher exact p (sum of tables no more likely than observed)."""
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d

    def p(x):
        return math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)
    obs = p(a)
    lo, hi = max(0, c1 - r2), min(r1, c1)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= obs * (1 + 1e-9)))


def median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def gini(xs):
    xs = sorted(x for x in xs)
    n, s = len(xs), sum(xs)
    if n == 0 or s == 0:
        return 0.0
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(xs)) / (n * s)


def permutation_p(xs_a, xs_b, stat, n=10000, seed=20261204):
    """One-sided permutation test that stat(a) - stat(b) is at least the observed difference."""
    import random
    rng = random.Random(seed)
    obs = stat(xs_a) - stat(xs_b)
    pool = list(xs_a) + list(xs_b)
    k = len(xs_a)
    hit = 0
    for _ in range(n):
        rng.shuffle(pool)
        if stat(pool[:k]) - stat(pool[k:]) >= obs - 1e-12:
            hit += 1
    return (hit + 1) / (n + 1)
