"""Small, dependency-free statistics: Wilson and exact (Clopper-Pearson) intervals, binomial tails,
and a rank-sum test. Standard library only."""
import math


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def binom_pmf(k, n, p):
    if p <= 0:
        return 1.0 if k == 0 else 0.0
    if p >= 1:
        return 1.0 if k == n else 0.0
    return math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
                    + k * math.log(p) + (n - k) * math.log(1 - p))


def binom_sf(t, n, p):
    """P(X >= t), X ~ Binomial(n, p)."""
    if t <= 0:
        return 1.0
    if t > n:
        return 0.0
    return min(1.0, sum(binom_pmf(k, n, p) for k in range(t, n + 1)))


def binom_cdf(t, n, p):
    """P(X <= t)."""
    return 1.0 - binom_sf(t + 1, n, p)


def cp_upper(k, n, alpha=0.05):
    """One-sided exact upper confidence bound for a binomial proportion (bisection)."""
    if k >= n:
        return 1.0
    lo, hi = k / n if n else 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def threshold(k, p_honest, alpha):
    """Smallest count t >= 1 such that an honest validator with miss rate p_honest reaches t or more
    misses in k seats with probability at most alpha."""
    for t in range(1, k + 2):
        if binom_sf(t, k, p_honest) <= alpha:
            return t
    return k + 1


def ranksum(x, y):
    """Two-sided Mann-Whitney U test, normal approximation with tie correction. Returns (U, p)."""
    allv = sorted([(v, 0) for v in x] + [(v, 1) for v in y])
    ranks, i = [0.0] * len(allv), 0
    ties = 0.0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        r = (i + j) / 2 + 1
        for m in range(i, j + 1):
            ranks[m] = r
        t = j - i + 1
        ties += t ** 3 - t
        i = j + 1
    n1, n2 = len(x), len(y)
    if not n1 or not n2:
        return (0.0, 1.0)
    r1 = sum(r for r, (_, g) in zip(ranks, allv) if g == 0)
    u = r1 - n1 * (n1 + 1) / 2
    n = n1 + n2
    var = n1 * n2 / 12 * ((n + 1) - ties / (n * (n - 1)))
    if var <= 0:
        return (u, 1.0)
    z = (u - n1 * n2 / 2) / math.sqrt(var)
    return (u, math.erfc(abs(z) / math.sqrt(2)))


def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)
