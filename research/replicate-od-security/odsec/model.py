"""Optimistic Democracy, as documented, for one binary question.

Two engines over the same rules:

exact_*   infinite validator pool, every seat answers wrongly with probability w given the item
          (w mixes dishonest seats, which always back the wrong answer, and honest seats that
          err). Committees are fresh draws, so given the item the seats are independent and
          every probability is a finite sum of binomial terms. Correlation enters only through
          the item: integrate w over an item-difficulty distribution (Beta with intra-class
          correlation rho; rho = 0 is the independence assumption).

simulate  finite pool with model families: a seat's answer comes from its family's answer on the
          item (families err together), committees are drawn from a named pool without
          replacement, appeal committees exclude seats already used, dishonest validators are a
          fixed subset of the pool. Monte Carlo.

Protocol (docs.genlayer.com, Optimistic Democracy pages; see data/claims.json for wording):
  * a round has n seats, one is the leader; the leader proposes its own answer and counts as an
    agree vote; the proposal is accepted on a strict majority (> n/2) of agree votes
  * otherwise the leader rotates, up to R times; after that the round is Undetermined
  * an accepted result can be appealed: a fresh committee of size m votes on it, and if a strict
    majority of m disagrees the appeal succeeds and the transaction is recomputed in a larger
    normal round; ties and agree-majorities leave the result standing
  * ladders give the size sequences: normal[k] for the k-th normal round, appeal[k] for the
    appeal of that round's result
  * appellants: an honest watcher appeals every wrong accepted result while its budget lasts
    (the optimistic best case); with attacker_appeals the attacker also appeals right results
"""
from math import comb

import numpy as np

LADDERS = {
    # current docs: 5 -> appeal N+2 = 7 -> expanded round 11; "later rounds continue growing"
    # (sizes past 11 are not given; 2N+1 / N+2 continuation is an assumption, flagged)
    "docs_current": {"normal": [5, 11, 23, 47], "appeal": [7, 13, 25, 49]},
    # older concept pages and the blog: "each round doubles the number of validators"
    "docs_doubling": {"normal": [5, 11, 23, 47], "appeal": [11, 23, 47, 95]},
    # what studionet did (data/live): 5 -> appeal 7 fresh -> recompute 19 overlapping;
    # a second appeal of a decision whose appeal failed got the 8 unused validators
    "studionet_observed": {"normal": [5, 19, 19, 19], "appeal": [7, 8, 8, 8]},
}


def tail(n, k, p):
    """P(Bin(n, p) >= k), exact finite sum (n <= ~100 here)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    return float(sum(_C[n][j] * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1)))


_C = [[comb(n, j) for j in range(n + 1)] for n in range(200)]


def round_dist(n, w, rotations=0):
    """One normal round with up to `rotations` leader rotations inside the same committee.
    Returns (P accept wrong, P accept right, P undetermined).

    Given j wrong seats, a wrong proposal is accepted iff j > n/2 and a right one iff n-j > n/2.
    Leaders are taken in random order without replacement, so with j > n/2 the round accepts
    the wrong answer unless all R+1 leaders are right-answering (then it is Undetermined)."""
    L = min(rotations + 1, n)
    aw = ar = 0.0
    cl = _C[n][L]
    for j in range(n + 1):
        pj = _C[n][j] * w ** j * (1 - w) ** (n - j)
        if 2 * j > n:
            aw += pj * (1 - (_C[n - j][L] if L <= n - j else 0) / cl)
        elif 2 * (n - j) > n:
            ar += pj * (1 - (_C[j][L] if L <= j else 0) / cl)
    return aw, ar, max(0.0, 1.0 - aw - ar)


def random_vote_round(n, p_agree, rotations=0):
    """The vote(p) lever on studionet: every seat's check (the leader's own included) agrees
    with probability p, independently on each attempt. Returns (P accepted, P undetermined,
    expected attempts)."""
    a = tail(n, n // 2 + 1, p_agree)
    und = (1 - a) ** (rotations + 1)
    attempts = sum((1 - a) ** i for i in range(rotations + 1))
    return 1 - und, und, attempts


def appeal_success(m, w, result_wrong):
    """A fresh committee of m overturns the result if a strict majority disagrees with it."""
    k = m // 2 + 1
    return tail(m, k, 1 - w) if result_wrong else tail(m, k, w)


def exact_final(w, ladder="docs_current", appeals=2, rotations=2, attacker_appeals=False):
    """P(final wrong), P(final right), P(undetermined) for one item with per-seat wrong prob w.
    `appeals` is each side's budget of appeals."""
    L = LADDERS[ladder] if isinstance(ladder, str) else ladder
    memo = {}

    def from_result(level, wrong, hb, ab):
        key = (level, wrong, hb, ab)
        if key in memo:
            return memo[key]
        can = level < len(L["appeal"]) and level + 1 < len(L["normal"])
        if wrong and hb > 0 and can:
            ps = appeal_success(L["appeal"][level], w, True)
            nxt = recompute(level + 1, hb - 1, ab)
            out = tuple(ps * x for x in nxt)
            out = (out[0] + (1 - ps), out[1], out[2])
        elif (not wrong) and attacker_appeals and ab > 0 and can:
            ps = appeal_success(L["appeal"][level], w, False)
            nxt = recompute(level + 1, hb, ab - 1)
            out = tuple(ps * x for x in nxt)
            out = (out[0], out[1] + (1 - ps), out[2])
        else:
            out = (1.0, 0.0, 0.0) if wrong else (0.0, 1.0, 0.0)
        memo[key] = out
        return out

    def recompute(level, hb, ab):
        aw, ar, und = round_dist(L["normal"][level], w, rotations)
        a = from_result(level, True, hb, ab)
        b = from_result(level, False, hb, ab)
        return (aw * a[0] + ar * b[0], aw * a[1] + ar * b[1], aw * a[2] + ar * b[2] + und)

    return recompute(0, appeals, appeals if attacker_appeals else 0)


def seat_wrong(p_honest_err, dishonest):
    """Per-seat wrong probability with a dishonest share that always backs the wrong answer."""
    return dishonest + (1 - dishonest) * p_honest_err


def beta_nodes(mean, rho, n=400):
    """Equal-mass quantile nodes of the item-difficulty distribution: Beta with the given mean
    and intra-class correlation rho (rho = 0 -> every item has the same error rate)."""
    if rho <= 0:
        return np.array([mean]), np.array([1.0])
    from scipy.stats import beta as B
    s = (1 - rho) / rho
    a, b = mean * s, (1 - mean) * s
    q = (np.arange(n) + 0.5) / n
    return B.ppf(q, a, b), np.full(n, 1.0 / n)


def exact_integrated(mean_err, rho, dishonest=0.0, nodes=400, **kw):
    """exact_final averaged over items. Returns dict with P(final wrong) etc."""
    xs, ws = beta_nodes(mean_err, rho, nodes)
    acc = np.zeros(3)
    for x, wt in zip(xs, ws):
        acc += wt * np.array(exact_final(seat_wrong(float(x), dishonest), **kw))
    return {"final_wrong": float(acc[0]), "final_right": float(acc[1]), "undetermined": float(acc[2])}


def single_model_wrong(mean_err, dishonest=0.0):
    """One model deciding alone: the leader-only baseline."""
    return seat_wrong(mean_err, dishonest)


def pair_icc(p_both_wrong, p):
    """Intra-class correlation of errors from P(two seats both wrong) and the error rate."""
    return (p_both_wrong - p * p) / (p * (1 - p))


# ---------------------------------------------------------------- Monte Carlo, finite pool
class FamilyModel:
    """Per-item answers by family: logit P(family f wrong on item) = alpha_f + sigma * z_item.
    A seat copies its family's item answer with probability `copy`, otherwise draws its own
    answer at the family's item rate."""

    def __init__(self, alpha, sigma, copy):
        self.alpha = dict(alpha)
        self.sigma = float(sigma)
        self.copy = float(copy)

    def item_answers(self, rng, pool_families):
        z = rng.standard_normal()
        fams = sorted(set(pool_families))
        pf = {f: 1 / (1 + np.exp(-(self.alpha[f] + self.sigma * z))) for f in fams}
        fam_wrong = {f: rng.random() < pf[f] for f in fams}
        out = np.empty(len(pool_families), dtype=bool)
        for i, f in enumerate(pool_families):
            out[i] = fam_wrong[f] if rng.random() < self.copy else (rng.random() < pf[f])
        return out


def simulate(model, pool_families, items=20000, ladder="docs_current", appeals=2, rotations=2,
             dishonest=0, overlapping_recompute=False, attacker_appeals=False, seed=1):
    """Monte Carlo of the same protocol on a finite pool. `dishonest` = number of pool
    validators that always back the wrong answer (chosen afresh for each item)."""
    L = LADDERS[ladder] if isinstance(ladder, str) else ladder
    rng = np.random.default_rng(seed)
    P = len(pool_families)
    res = {"final_wrong": 0, "final_right": 0, "undetermined": 0, "appeals_used": 0, "short_committees": 0,
           "first_wrong": 0, "first_appeal_on_wrong": 0, "first_appeal_on_wrong_overturned": 0}
    for _ in range(items):
        wrong_ans = model.item_answers(rng, pool_families)
        if dishonest:
            wrong_ans[rng.choice(P, size=dishonest, replace=False)] = True
        used = np.zeros(P, dtype=bool)

        def normal(level):
            n = L["normal"][level]
            avail = np.arange(P) if (overlapping_recompute and level > 0) else np.flatnonzero(~used)
            if len(avail) < n:
                res["short_committees"] += 1
                n = len(avail)
            if n == 0:
                return None
            seats = rng.choice(avail, size=n, replace=False)
            used[seats] = True
            order = rng.permutation(seats)
            for r in range(min(rotations, n - 1) + 1):
                lead = order[r]
                prop_wrong = wrong_ans[lead]
                agree = int(np.sum(wrong_ans[seats] == prop_wrong))   # leader counts as agree
                if agree > n / 2:
                    return bool(prop_wrong)
            return None

        def appeal_ok(level, result_wrong):
            m = L["appeal"][level]
            avail = np.flatnonzero(~used)
            if len(avail) < m:
                res["short_committees"] += 1
                m = len(avail)
            if m == 0:
                return False
            seats = rng.choice(avail, size=m, replace=False)
            used[seats] = True
            disagree = int(np.sum(wrong_ans[seats] != result_wrong))
            return disagree > m / 2

        level, hb, ab = 0, appeals, (appeals if attacker_appeals else 0)
        out = normal(0)
        first = True
        if out:
            res["first_wrong"] += 1
        while out is not None:
            can = level < len(L["appeal"]) and level + 1 < len(L["normal"])
            if out and hb > 0 and can:
                hb -= 1
            elif (not out) and ab > 0 and can:
                ab -= 1
            else:
                break
            res["appeals_used"] += 1
            ok = appeal_ok(level, out)
            if first and out:
                res["first_appeal_on_wrong"] += 1
                res["first_appeal_on_wrong_overturned"] += ok
            first = False
            if not ok:
                break
            level += 1
            out = normal(level)
        if out is None:
            res["undetermined"] += 1
        elif out:
            res["final_wrong"] += 1
        else:
            res["final_right"] += 1
    out = {k: v / items for k, v in res.items()} | {"items": items}
    out["p_overturn_given_wrong"] = (res["first_appeal_on_wrong_overturned"] / res["first_appeal_on_wrong"]
                                     if res["first_appeal_on_wrong"] else None)
    return out
