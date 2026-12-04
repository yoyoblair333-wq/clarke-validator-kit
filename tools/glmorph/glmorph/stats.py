"""Small, dependency-free statistics: Wilson intervals and Fisher's exact test."""
import math


def wilson(k, n, z=1.959963984540054):
    """95% Wilson score interval for k successes in n trials, as percentages (lo, hi)."""
    if n == 0:
        return (None, None)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (round(100 * max(0.0, mid - half), 1), round(100 * min(1.0, mid + half), 1))


def _hyper(a, b, c, d):
    n = a + b + c + d
    return math.comb(a + b, a) * math.comb(c + d, c) / math.comb(n, a + c)


def fisher(a, b, c, d, alternative="greater"):
    """Fisher's exact test on the 2x2 table [[a, b], [c, d]].
    'greater': is a/(a+b) larger than c/(c+d) beyond chance. 'two-sided' sums every table no more
    likely than the observed one. Returns the p-value."""
    r1, r2, c1 = a + b, c + d, a + c
    lo, hi = max(0, c1 - r2), min(r1, c1)
    p_obs = _hyper(a, b, c, d)
    total = 0.0
    for x in range(lo, hi + 1):
        p = _hyper(x, r1 - x, c1 - x, r2 - (c1 - x))
        if alternative == "greater" and x >= a:
            total += p
        elif alternative == "less" and x <= a:
            total += p
        elif alternative == "two-sided" and p <= p_obs * (1 + 1e-9):
            total += p
    return min(1.0, total)


def rate(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None, "ci95": list(wilson(k, n))}
