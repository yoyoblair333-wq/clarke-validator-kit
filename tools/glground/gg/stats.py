"""Small exact statistics, standard library only."""
import math
import random


def wilson(k: int, n: int, z: float = 1.959964) -> list:
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """2x2 table [[a, b], [c, d]]; two-sided exact p (sum of tables no more likely than observed)."""
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2
    if n == 0:
        return 1.0

    def p(x):
        return math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)
    lo, hi = max(0, c1 - r2), min(r1, c1)
    obs = p(a)
    return min(1.0, sum(p(x) for x in range(lo, hi + 1) if p(x) <= obs * (1 + 1e-9)))


def newcombe_diff(k1: int, n1: int, k2: int, n2: int) -> list:
    """95% CI for p1 - p2 (Newcombe hybrid score, method 10)."""
    if n1 == 0 or n2 == 0:
        return [None, None]
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    lo = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return [round(lo, 4), round(hi, 4)]


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def mann_whitney_p(x: list, y: list, iters: int = 20000, seed: int = 20261205) -> float:
    """Two-sided permutation p for the difference in medians."""
    x, y = [v for v in x if v is not None], [v for v in y if v is not None]
    if not x or not y:
        return None
    obs = abs(median(x) - median(y))
    pool, n = x + y, len(x)
    rng = random.Random(seed)
    hit = 0
    for _ in range(iters):
        rng.shuffle(pool)
        if abs(median(pool[:n]) - median(pool[n:])) >= obs - 1e-12:
            hit += 1
    return round((hit + 1) / (iters + 1), 4)


def cochran_armitage(ks: list, ns: list, scores=None) -> dict:
    """Trend in proportions k_i/n_i over ordered groups; two-sided normal p."""
    scores = scores or list(range(1, len(ks) + 1))
    N, K = sum(ns), sum(ks)
    if N == 0 or K in (0, N):
        return {"z": None, "p": None}
    pbar = K / N
    t = sum(s * (k - n * pbar) for s, k, n in zip(scores, ks, ns))
    var = pbar * (1 - pbar) * (sum(n * s * s for s, n in zip(scores, ns)) - sum(n * s for s, n in zip(scores, ns)) ** 2 / N)
    if var <= 0:
        return {"z": None, "p": None}
    z = t / math.sqrt(var)
    return {"z": round(z, 3), "p": round(math.erfc(abs(z) / math.sqrt(2)), 4)}


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p from the discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return round(min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n), 4)


def paired_bootstrap(strata: dict, iters: int = 10000, seed: int = 20261205) -> dict:
    """strata: name -> list of per-item differences. Resample within each stratum; the statistic is the mean
    over all items. Percentile 95% interval."""
    rng = random.Random(seed)
    allv = [x for v in strata.values() for x in v]
    n = len(allv)
    obs = sum(allv) / n
    stats = []
    for _ in range(iters):
        s = 0
        for v in strata.values():
            s += sum(v[rng.randrange(len(v))] for _ in range(len(v)))
        stats.append(s / n)
    stats.sort()
    return {"mean": round(obs, 4), "ci95": [round(stats[int(0.025 * iters)], 4), round(stats[int(0.975 * iters) - 1], 4)],
            "iters": iters, "seed": seed}
