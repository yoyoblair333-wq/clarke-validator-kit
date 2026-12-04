"""Small, dependency-free statistics: Wilson intervals, exact McNemar, paired bootstrap."""
import math
import random


def wilson(k, n, z=1.959963984540054):
    """95% Wilson score interval for k successes in n trials, as (low, high). (0, 1) when n = 0."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact(b, c):
    """Two-sided exact McNemar test on the discordant pairs: b = only A right, c = only B right.
    p = 2 * P(X <= min(b, c)) for X ~ Binomial(b + c, 1/2), capped at 1."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired_bootstrap_diff(a, b, reps=10000, seed=20261204):
    """Mean of a minus mean of b over paired 0/1 lists, with a 95% percentile bootstrap interval
    (resampling items). Returns (diff, low, high)."""
    assert len(a) == len(b)
    n = len(a)
    if n == 0:
        return (0.0, 0.0, 0.0)
    rnd = random.Random(seed)
    d = [x - y for x, y in zip(a, b)]
    est = sum(d) / n
    boots = []
    for _ in range(reps):
        s = 0
        for _ in range(n):
            s += d[rnd.randrange(n)]
        boots.append(s / n)
    boots.sort()
    return (est, boots[int(0.025 * reps)], boots[int(0.975 * reps) - 1])


def majority(labels):
    """Strict majority label among 'yes'/'no' (others ignored); None on a tie or no votes."""
    y = sum(1 for x in labels if x == "yes")
    n = sum(1 for x in labels if x == "no")
    if y == n:
        return None
    return "yes" if y > n else "no"
