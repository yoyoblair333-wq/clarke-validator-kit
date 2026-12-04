"""Determinant mutual information (Kong, "Dominantly Truthful Multi-task Peer Prediction with a Constant Number
of Tasks", SODA 2020), coded separately from pps/ca.py and sharing nothing with it.

For each pair of agents (i, j) with at least MIN_SHARED shared items (j must be a real agent): shared items
are sorted by id and alternated into halves A and B; M_A and M_B are the C x C count matrices of
(report of i, report of j); the pair score is det(M_A) * det(M_B) / (|A|^2 |B|^2). An agent's DMI score is
the mean over its eligible pairs. Binary reports here, so C = 2 and the determinant is ad - bc.
"""
from collections import defaultdict
from fractions import Fraction

MIN_SHARED = 4


def _det2(m):
    return m[1][1] * m[0][0] - m[1][0] * m[0][1]


def dmi_scores(rows, exact=False):
    """rows: (item, agent, report, kind). -> (scores {agent: number}, eligible pairs {agent: int})."""
    rep = defaultdict(dict)
    kind = {}
    for item, agent, r, k in rows:
        rep[agent][item] = r
        kind[agent] = k
    real = sorted(a for a in rep if kind[a] == "real")
    acc, npairs = defaultdict(lambda: Fraction(0) if exact else 0.0), defaultdict(int)
    for a in sorted(rep):
        for b in real:
            if a == b:
                continue
            shared = sorted(set(rep[a]) & set(rep[b]))
            if len(shared) < MIN_SHARED:
                continue
            halves = (shared[0::2], shared[1::2])
            dets = []
            for h in halves:
                m = [[0, 0], [0, 0]]
                for t in h:
                    m[rep[a][t]][rep[b][t]] += 1
                dets.append(_det2(m))
            den = (len(halves[0]) ** 2) * (len(halves[1]) ** 2)
            v = Fraction(dets[0] * dets[1], den) if exact else dets[0] * dets[1] / den
            acc[a] = acc[a] + v
            npairs[a] += 1
    return {a: acc[a] / npairs[a] for a in npairs}, dict(npairs)
