"""Tokenizer fingerprint from receipts alone (no output text needed).

Studio records each seat's input-token count. Seats that answer the same transaction
in the same mode receive the same prompt, so their counts differ only by tokenizer
(and by any fixed wrapper text the gateway adds). Model:

    log(tokens_in[i]) = g[group of i] + m[family of i] + noise

g is the prompt's size, m a per-family tokenizer offset. Fitted by alternating means
(two-way fixed effects, unbalanced). To attribute a held-out seat, g is estimated from
the *other* seats in its group, whose families are taken as known (in a protocol these
are the reference seats), and the seat is given the family whose offset is nearest.
"""
from collections import defaultdict

import numpy as np


def fit_offsets(rows, iters=50):
    """rows: list of (group, family, log_tokens). Returns ({family: offset}, {family: sd}, {group: g})."""
    fams = sorted({f for _, f, _ in rows})
    m = {f: 0.0 for f in fams}
    g = {}
    for _ in range(iters):
        acc = defaultdict(list)
        for gr, f, lt in rows:
            acc[gr].append(lt - m[f])
        g = {gr: float(np.mean(v)) for gr, v in acc.items()}
        acc = defaultdict(list)
        for gr, f, lt in rows:
            acc[f].append(lt - g[gr])
        m = {f: float(np.mean(acc[f])) for f in fams}
        mu = float(np.mean(list(m.values())))
        m = {f: v - mu for f, v in m.items()}
    res = defaultdict(list)
    for gr, f, lt in rows:
        res[f].append(lt - g[gr] - m[f])
    sd = {f: float(np.std(v, ddof=1)) if len(v) > 2 else 0.05 for f, v in res.items()}
    return m, sd, g


def attribute(group_rows, i, m, sd, floor=0.01):
    """Family attributed to seat i of one group, using the other seats as reference.
    group_rows: list of (family, log_tokens). Returns (family, residual) or (None, None)."""
    others = [(f, lt) for j, (f, lt) in enumerate(group_rows) if j != i and f in m]
    if not others:
        return None, None
    g = float(np.mean([lt - m[f] for f, lt in others]))
    r = group_rows[i][1] - g
    best, bestll = None, -1e18
    for f, mu in m.items():
        s = max(sd.get(f, 0.05), floor)
        ll = -0.5 * ((r - mu) / s) ** 2 - np.log(s)
        if ll > bestll:
            best, bestll = f, ll
    return best, r
