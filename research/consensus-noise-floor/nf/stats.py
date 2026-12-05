"""Small, dependency-free statistics: Wilson interval and a transaction-cluster bootstrap for pair rates."""
import math
import random

Z = 1.959963984540054


def wilson(k, n):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


class PairTable:
    """Counts of (hits, total) for pairs of seats, indexed by the pair of transactions they came from.
    groups: prompt id -> list of transaction hashes. cell[(pid, i, j)] with i <= j -> [hits, total]."""

    def __init__(self, groups=None):
        self.groups = groups if groups is not None else {}
        self.cell = {}

    def add(self, pid, ti, tj, hit):
        g = self.groups[pid]
        i, j = sorted((g.index(ti), g.index(tj)))
        c = self.cell.setdefault((pid, i, j), [0, 0])
        c[0] += int(hit)
        c[1] += 1

    def ensure(self, pid, tx):
        g = self.groups.setdefault(pid, [])
        if tx not in g:
            g.append(tx)

    def totals(self, weights=None):
        h = n = 0.0
        for (pid, i, j), (a, b) in self.cell.items():
            w = 1.0 if weights is None else (weights[pid][i] if i == j else weights[pid][i] * weights[pid][j])
            h += w * a
            n += w * b
        return h, n

    def rate(self, weights=None):
        h, n = self.totals(weights)
        return h / n if n else None


def draw_weights(groups, rng):
    w = {}
    for pid, g in groups.items():
        c = [0] * len(g)
        for _ in range(len(g)):
            c[rng.randrange(len(g))] += 1
        w[pid] = c
    return w


def bootstrap(tables, fn, reps=4000, seed=20261204):
    """tables share the same transaction groups (call ensure() for every transaction first).
    fn(rates...) -> statistic. Returns [lo, hi] percentile 95% interval."""
    rng = random.Random(seed)
    groups = tables[0].groups
    out = []
    for _ in range(reps):
        w = draw_weights(groups, rng)
        rs = [t.rate(w) for t in tables]
        out.append(None if any(r is None for r in rs) else fn(*rs))
    return [pct(out, 0.025), pct(out, 0.975)]
