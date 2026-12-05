"""Allocation rules, concentration metrics and committee probabilities for the
Pre-Mainnet Staking seat study. Pure functions; every random draw takes an
explicit numpy Generator so that results are reproducible from the seeds in
prereg.json.

Seed spec (also used, re-implemented, by verify.py):
    stakes for (config_index c, replicate r) = numpy.random.default_rng([seed_root, c, r])
    Pareto:     x = x_min * (1 + rng.pareto(alpha, N))
    lognormal:  x = rng.lognormal(mu, sigma, N)
"""
import math

import numpy as np
from scipy.stats import hypergeom

GEN_VALIDATOR_MIN = 42_000  # whitepaper v2 s6.6 / docs: validator self-stake minimum
GEN_DELEGATION_MIN = 42     # whitepaper v2 s6.6 / docs: delegation minimum


# ---------------------------------------------------------------- stake draws
def draw_stakes(seed_root, config_index, replicate, cfg):
    rng = np.random.default_rng([seed_root, config_index, replicate])
    n = cfg["N"]
    if cfg["dist"] == "pareto":
        x = cfg["x_min"] * (1.0 + rng.pareto(cfg["alpha"], n))
    elif cfg["dist"] == "lognormal":
        x = rng.lognormal(cfg["mu"], cfg["sigma"], n)
    elif cfg["dist"] == "equal":
        x = np.full(n, float(cfg["x_min"]))
    else:
        raise ValueError(cfg["dist"])
    return x, rng


# ------------------------------------------------------- leaderboard (D'Hondt)
def leaderboard_seats(points, seats, kmax):
    """Top-`seats` wallets by points when entity i may present up to kmax[i]
    equal wallets. Entity i then holds min(floor(points_i / c), kmax_i) seats for
    the cutoff c that fills exactly `seats` (Jefferson/D'Hondt with caps).
    With kmax = 1 this is the plain one-wallet leaderboard."""
    points = np.asarray(points, float)
    kmax = np.broadcast_to(np.asarray(kmax, float), points.shape)
    if kmax.sum() <= seats:
        return kmax.astype(np.int64)

    def filled(c):
        return np.minimum(np.floor(points / c), kmax).sum()

    lo, hi = 0.0, float(points.max()) * 2.0  # filled(hi) = 0 < seats <= filled(lo->0)
    lo = hi * 1e-15
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if filled(mid) >= seats:
            lo = mid
        else:
            hi = mid
    alloc = np.minimum(np.floor(points / lo), kmax).astype(np.int64)
    extra = int(alloc.sum()) - seats
    if extra > 0:  # exact ties at the cutoff: drop the weakest marginal quotients
        q = np.where(alloc > 0, points / np.maximum(alloc, 1), np.inf)
        for i in np.argsort(q, kind="stable")[:extra]:
            alloc[i] -= 1
    return alloc


# ------------------------------------------------------------------- lotteries
def weighted_sample_without_replacement(rng, weights, m):
    """Efraimidis-Spirakis: key = Exp(1)/w, the m smallest keys win."""
    w = np.asarray(weights, float)
    keys = rng.exponential(1.0, w.size) / np.where(w > 0, w, np.nan)
    keys = np.where(np.isnan(keys), np.inf, keys)
    if m >= np.isfinite(keys).sum():
        return np.flatnonzero(np.isfinite(keys))
    return np.argpartition(keys, m - 1)[:m]


def lottery_seats(rng, entity_points, wallets_per_entity, m, weight="linear", min_wallet_points=0.0):
    """Lottery of m seats, one seat per wallet, entity i split into k_i equal wallets."""
    k = np.asarray(wallets_per_entity, np.int64)
    owner = np.repeat(np.arange(k.size), k)
    wp = np.repeat(entity_points / k, k)
    if weight == "linear":
        w = wp
    elif weight == "sqrt":
        w = np.sqrt(wp)
    elif weight == "uniform":
        w = np.ones_like(wp)
    else:
        raise ValueError(weight)
    w = np.where(wp >= min_wallet_points, w, 0.0)
    won = weighted_sample_without_replacement(rng, w, m)
    return np.bincount(owner[won], minlength=k.size)


def split_wallets(stakes, unit, cap):
    return np.clip(np.floor(stakes / unit), 1, cap).astype(np.int64)


# --------------------------------------------------------------------- metrics
def gini(values):
    v = np.sort(np.asarray(values, float))
    n = v.size
    if n == 0 or v.sum() == 0:
        return 0.0
    i = np.arange(1, n + 1)
    return float((2.0 * (i * v).sum()) / (n * v.sum()) - (n + 1.0) / n)


def nakamoto(seat_counts, fraction):
    s = np.sort(np.asarray(seat_counts))[::-1]
    total = s.sum()
    c = np.cumsum(s)
    return int(np.searchsorted(c, fraction * total, side="right") + 1)


def top_share(seat_counts, k):
    s = np.sort(np.asarray(seat_counts))[::-1]
    return float(s[:k].sum() / s.sum())


def p_majority(total_seats, attacker_seats, committee):
    need = committee // 2 + 1
    return float(hypergeom.sf(need - 1, total_seats, attacker_seats, committee))


def p_majority_then_appeal(total_seats, attacker_seats, first=5, second=7):
    """Strict majority of the first committee, then of a fresh `second` drawn
    from the seats not used by the first (equal seat weights)."""
    need1, need2 = first // 2 + 1, second // 2 + 1
    tot = 0.0
    for x1 in range(need1, min(first, attacker_seats) + 1):
        p1 = hypergeom.pmf(x1, total_seats, attacker_seats, first)
        if p1 == 0.0 or attacker_seats - x1 > total_seats - first:
            continue
        p2 = hypergeom.sf(need2 - 1, total_seats - first, attacker_seats - x1, second)
        tot += p1 * p2
    return float(tot)


def summarize(seat_counts, total_seats):
    s = np.asarray(seat_counts)
    holders = s[s > 0]
    top1 = int(np.sort(s)[-1])
    top10 = int(np.sort(s)[::-1][:10].sum())
    return {
        "entities_with_seat": int(holders.size),
        "top1_share": top_share(s, 1),
        "top10_share": top_share(s, 10),
        "top50_share": top_share(s, 50),
        "gini_holders": gini(holders),
        "nakamoto_third": nakamoto(s, 1 / 3),
        "nakamoto_half": nakamoto(s, 1 / 2),
        "p_maj5_top1": p_majority(total_seats, top1, 5),
        "p_maj5_top10": p_majority(total_seats, top10, 5),
        "p_maj5then7_top10": p_majority_then_appeal(total_seats, top10),
    }


# ----------------------------------------------------------- point accrual
def accrue(balance_hourly, mode):
    """Points from an hourly balance path (GEN held during each hour).
    continuous: 1 point per GEN-day = sum(balance)/24
    snapshot:   balance at the last hour of each day (one daily read)
    daily_min:  minimum balance within each day"""
    b = np.asarray(balance_hourly, float).reshape(-1, 24)
    if mode == "continuous":
        return float(b.sum() / 24.0)
    if mode == "snapshot":
        return float(b[:, -1].sum())
    if mode == "daily_min":
        return float(b.min(axis=1).sum())
    raise ValueError(mode)


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))
