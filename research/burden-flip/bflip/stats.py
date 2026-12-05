"""Small exact statistics, standard library only (the verifier uses scipy instead)."""
import math


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return [None, None]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def newcombe_diff(k1, n1, k2, n2):
    """Newcombe hybrid score interval for p1 - p2 (method 10)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return [d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)]


def fisher_greater(a, b, c, d):
    """One-sided Fisher exact p for the 2x2 [[a, b], [c, d]]: P(X >= a) under the hypergeometric null."""
    r1, c1, n = a + b, a + c, a + b + c + d
    den = math.comb(n, c1)
    hi = min(r1, c1)
    return sum(math.comb(r1, x) * math.comb(n - r1, c1 - x) for x in range(a, hi + 1)) / den


def mcnemar_exact(b, c):
    """Two-sided exact McNemar on discordant counts b, c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = 2 * sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, p)


def auroc(scores, ys):
    """P(score of a positive > score of a negative), ties count 1/2."""
    pos = [s for s, y in zip(scores, ys) if y]
    neg = [s for s, y in zip(scores, ys) if not y]
    if not pos or not neg:
        return None
    win = 0.0
    for p in pos:
        for q in neg:
            win += 1.0 if p > q else 0.5 if p == q else 0.0
    return win / (len(pos) * len(neg))
