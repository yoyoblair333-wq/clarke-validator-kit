"""Correlated Agreement (Shnayder, Agarwal, Frongillo and Parkes, EC 2016), deterministic expected-penalty form.

Rows are (item, agent, report, kind) with kind "real" or "probe". Only real reports estimate Delta and serve as
peers; a probe (a synthetic seat) is scored against real peers and is never anyone's peer.

    Delta(x, y) = P(x, y) - P(x) P(y)   over ordered pairs of distinct real reporters on the same item
    S(x, y)     = 1 if Delta(x, y) > 0 else 0          (integer test: N * n(x,y) > n(x) * n(y))
    pair score  = S(r_i^t, r_j^t) - sum_{x,y} S(x, y) f_i^{-t}(x) f_j^{-t}(y)
    score_i     = mean over (item t, real peer j != i on t) of the pair score

f^{-t} is the agent's report frequency over its other items; a pair is skipped if either agent has no other
item. `ca_exact` uses fractions (the reference); `ca_float` is the same algorithm in floats, used for the
thousands of bootstrap and permutation recomputations. Tests assert they agree.
"""
from collections import defaultdict
from fractions import Fraction


def _prep(rows):
    by_item = defaultdict(list)
    cnt = defaultdict(lambda: defaultdict(int))
    for item, agent, rep, kind in rows:
        by_item[item].append((agent, rep, kind))
        cnt[agent][rep] += 1
    signals = sorted({r for _, _, r, _ in rows})
    n = {(x, y): 0 for x in signals for y in signals}
    for reps in by_item.values():
        real = [r for _, r, k in reps if k == "real"]
        for a in range(len(real)):
            for b in range(len(real)):
                if a != b:
                    n[(real[a], real[b])] += 1
    N = sum(n.values())
    nx = {x: sum(n[(x, y)] for y in signals) for x in signals}
    S = {(x, y): 1 if N * n[(x, y)] > nx[x] * nx[y] else 0 for x in signals for y in signals}
    tot = {a: sum(c.values()) for a, c in cnt.items()}
    return by_item, cnt, tot, signals, S, {"pairs": N, "pair_counts": {f"{x}{y}": n[(x, y)] for x, y in n},
                                          "S": {f"{x}{y}": S[(x, y)] for x, y in S}}


def _scores(rows, num, zero):
    by_item, cnt, tot, signals, S, info = _prep(rows)
    acc = defaultdict(lambda: zero)
    npairs = defaultdict(int)
    items = defaultdict(set)
    for item, reps in by_item.items():
        peers = [(a, r) for a, r, k in reps if k == "real"]
        for a, ra, _ in reps:
            if tot[a] < 2:
                continue
            for b, rb in peers:
                if b == a or tot[b] < 2:
                    continue
                pen_num = 0
                for x in signals:
                    fa = cnt[a][x] - (1 if ra == x else 0)
                    if not fa:
                        continue
                    for y in signals:
                        if S[(x, y)]:
                            pen_num += fa * (cnt[b][y] - (1 if rb == y else 0))
                acc[a] = acc[a] + S[(ra, rb)] - num(pen_num, (tot[a] - 1) * (tot[b] - 1))
                npairs[a] += 1
                items[a].add(item)
    scores = {a: acc[a] / npairs[a] for a in npairs}
    return scores, {a: npairs[a] for a in npairs}, {a: len(items[a]) for a in items}, info


def ca_exact(rows):
    """-> (scores {agent: Fraction}, pairs {agent: int}, scored_items {agent: int}, info)."""
    return _scores(rows, lambda p, q: Fraction(p, q), Fraction(0))


def ca_float(rows):
    return _scores(rows, lambda p, q: p / q, 0.0)


def ppm(fr):
    """floor(score * 10^6) as an integer, the form the contract publishes."""
    return (fr.numerator * 10 ** 6) // fr.denominator
