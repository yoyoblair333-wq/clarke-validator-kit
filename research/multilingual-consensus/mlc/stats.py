"""Exact small-sample tests, written out so nothing depends on scipy."""
from math import comb, sqrt


def fisher_two_sided(a, b, c, d):
    """Fisher's exact test on [[a, b], [c, d]], two-sided (sum of tables no more likely than the
    observed one, with the usual 1e-7 relative tolerance)."""
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2
    den = comb(n, c1)

    def p(x):
        return comb(r1, x) * comb(r2, c1 - x) / den
    lo, hi = max(0, c1 - r2), min(r1, c1)
    obs = p(a)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= obs * (1 + 1e-7)))


def mcnemar_exact(b, c):
    """Exact McNemar (two-sided sign test on the b + c discordant pairs)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, m - h), 4), round(min(1.0, m + h), 4))


def min_detectable(n, base=None, alpha=0.05):
    """Largest k such that Fisher still finds base/n vs k/n significant at alpha: i.e. the drop a
    language would need to show before this sample could call it different from the reference."""
    base = n if base is None else base
    best = None
    for k in range(base, -1, -1):
        if fisher_two_sided(base, n - base, k, n - k) < alpha:
            best = k
            break
    return best
