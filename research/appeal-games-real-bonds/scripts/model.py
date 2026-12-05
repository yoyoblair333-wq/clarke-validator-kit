"""Appeal games under real bonds: the model fixed in PREREG.md section 3.

Everything is in units of W (one validator time budget, Part 4 section F.2) unless a
function says GEN. numpy is used for speed; verify.py re-derives the checks with the
standard library only.
"""
import csv
import hashlib
import json
import os
from math import erf, log, sqrt

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MASTER_SEED = 20261205

# 18-entry nominal schedule (Part 4 section F.4; Part 2 section 3.2): normal 5, 11, ..., 1535;
# validator-appeal jury = previous normal + 2.
NORMALS = [5, 11, 23, 47, 95, 191, 383, 767, 1535]
RUNGS = [n + 2 for n in NORMALS]  # 7 ... 1537

# ---- measured inputs -------------------------------------------------------------
def measured():
    st = json.load(open(os.path.join(ROOT, "data/inputs/appeal_economics_stats.json")))
    s7 = st["d3"]["single_7_validator_appeals"]
    succ, fail = s7["succeeded"]["n"], s7["failed"]["n"]
    profit = st["d3"]["profit_over_bond"]
    return dict(success=succ, failed=fail, mu=succ / (succ + fail),
                zeta=float(list(profit)[0]), zeta_n=list(profit.values())[0],
                funding=st["d3"]["funding_over_bond_typical"])


def stakes(network):
    rows = csv.DictReader(open(os.path.join(ROOT, "data/inputs/validators_block811932.csv")))
    return np.array([float(r["self_stake_gen"]) + float(r["delegated_stake_gen"])
                     for r in rows if r["network"] == network])


PRIMARY = dict(mu=None, zeta=1.5, kappa=10.0, g=0.1, vmed=10.0, lam=0.0, phi=0.0,
               cap="LN", wgen=None)


def primary():
    p = dict(PRIMARY)
    p["mu"] = measured()["mu"]
    return p


def cell_seed(key):
    h = hashlib.sha256(f"{MASTER_SEED}|{key}".encode()).digest()
    return int.from_bytes(h[:8], "big")


# ---- capital -----------------------------------------------------------------------
def draw_capital(rng, n, cap, wgen):
    """Liquid capital in W."""
    if cap == "LN":
        return np.exp(log(100.0) + rng.standard_normal(n))
    if cap == "INF":
        return np.full(n, np.inf)
    if cap == "ZERO":
        return np.zeros(n)
    if cap == "CG":
        gen = np.full(n, 42000.0)
    elif cap == "CS":
        gen = rng.choice(stakes("clarke"), n)
    elif cap == "BS":
        gen = rng.choice(stakes("bradbury"), n)
    else:
        raise ValueError(cap)
    return gen / wgen


def norm_cdf(x):
    return 0.5 * (1 + erf(x / sqrt(2)))


def priced_out_exact(B, cap, wgen=None, phi=0.0):
    """P(K < (1+phi) B) exactly (no sampling)."""
    need = (1 + phi) * B
    if cap == "LN":
        return norm_cdf(log(need / 100.0))
    if cap == "INF":
        return 0.0
    if cap == "ZERO":
        return 1.0
    gen = {"CG": np.full(42, 42000.0), "CS": stakes("clarke"), "BS": stakes("bradbury")}[cap]
    return float(np.mean(gen / wgen < need))


# ---- types -------------------------------------------------------------------------
def draw_types(rng, M, prm):
    mu, kap = prm["mu"], prm["kappa"]
    q = rng.beta(mu * kap, (1 - mu) * kap, M)
    if prm["vmed"] > 0:
        V = np.exp(log(prm["vmed"]) + rng.standard_normal(M))
    else:
        V = np.zeros(M)
    K = draw_capital(rng, M, prm["cap"], prm["wgen"])
    return q, V, K


def payoffs(q, V, K, B, prm):
    v = q * V
    s = q * (1 + prm["zeta"]) * B - (1 + prm["lam"]) * B
    feas = K >= (1 + prm["phi"]) * B
    return v, s, feas


# ---- arm R: race (heterogeneous Theorem D.2) ----------------------------------------
def h_ratio(p, k):
    p = np.asarray(p, float)
    out = np.ones_like(p)
    nz = p > 0
    out[nz] = (1 - (1 - p[nz]) ** k) / (k * p[nz])
    return out


def submit_share(v, s, feas, g, k, p):
    """P(a random agent submits | others submit w.p. p)."""
    d = v * (1 - p) ** (k - 1) - g + s * float(h_ratio(np.array([p]), k)[0])
    return float(np.mean(feas & (d > 0)))


def equilibria(v, s, feas, g, k, grid=501, tol=1e-9):
    """All fixed points of G(p) = P(submit|p) - p on [0, 1]."""
    if k == 1:
        return [float(np.mean(feas & (v + s - g > 0)))]
    ps = np.linspace(0, 1, grid)
    G = np.array([submit_share(v, s, feas, g, k, p) for p in ps]) - ps
    roots = []
    if G[0] <= 0:
        roots.append(0.0)
    for i in range(grid - 1):
        a, b = ps[i], ps[i + 1]
        ga, gb = G[i], G[i + 1]
        if ga > 0 and gb == 0:
            roots.append(float(b))  # exact fixed point on the grid
        elif ga > 0 and gb < 0:
            lo, hi = a, b
            while hi - lo > tol:
                mid = (lo + hi) / 2
                if submit_share(v, s, feas, g, k, mid) - mid > 0:
                    lo = mid
                else:
                    hi = mid
            roots.append((lo + hi) / 2)
    return roots


def equilibrium_near(v, s, feas, g, k, p0, width=0.15, tol=1e-9):
    """Re-solve near a known root (used in bootstrap); falls back to the full scan."""
    if k == 1:
        return float(np.mean(feas & (v + s - g > 0)))
    lo, hi = max(0.0, p0 - width), min(1.0, p0 + width)
    glo = submit_share(v, s, feas, g, k, lo) - lo
    ghi = submit_share(v, s, feas, g, k, hi) - hi
    if lo == 0.0 and glo <= 0:
        return 0.0
    if glo > 0 and ghi <= 0:
        while hi - lo > tol:
            mid = (lo + hi) / 2
            if submit_share(v, s, feas, g, k, mid) - mid > 0:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    return min(equilibria(v, s, feas, g, k))


def race_outcomes(p, k, g, mu):
    none = (1 - p) ** k
    subs = k * p
    red = subs - (1 - none)
    return dict(p=p, missed=none, redundant=red,
                redundant_share=(red / subs if subs > 0 else 0.0),
                race_cost=g * subs, wasted=g * red, corrections=(1 - none) * mu)


# ---- arm S: exclusive lottery slots (Corollary D.4) ---------------------------------
def slots_myopic(v, s, feas, g, k, F=None):
    F = k - 1 if F is None else F
    a = float(np.mean(feas & (v + s - g > 0)))
    slots = min(F + 1, k)
    missed = (1 - a) ** slots
    return dict(a=a, missed=missed, redundant=0.0, race_cost=g * (1 - missed),
                corrections=0.0)  # filled by caller with mu


def slots_wait(v, s, feas, g, k, F=None, delta=0.9):
    F = k - 1 if F is None else F
    slots = min(F + 1, k)
    A_next = 0.0
    for _ in range(slots):
        a_j = float(np.mean(feas & (s - g + v * (1 - delta * A_next) > 0)))
        A_next = 1 - (1 - a_j) * (1 - A_next)
    return dict(missed=1 - A_next, redundant=0.0)


# ---- arm P: all-pay rent (Prop. D.3) -------------------------------------------------
def allpay_rent(s, feas):
    m = feas & (s > 0)
    return float(np.mean(s[m])) if m.any() else 0.0


# ---- direct play ---------------------------------------------------------------------
def direct_play(rng, prm, B, k, p, games):
    """Play `games` rounds with fresh types; agents use the equilibrium rule at p."""
    q, V, K = draw_types(rng, games * k, prm)
    v, s, feas = payoffs(q, V, K, B, prm)
    if k == 1:
        sub = feas & (v + s - prm["g"] > 0)
    else:
        hr = float(h_ratio(np.array([p]), k)[0])
        sub = feas & (v * (1 - p) ** (k - 1) - prm["g"] + s * hr > 0)
    n = sub.reshape(games, k).sum(1)
    return float(np.mean(n == 0)), float(np.mean(np.maximum(n - 1, 0)))


def direct_play_sample(rng, v, s, feas, g, k, p, games):
    """Play `games` rounds with agents drawn from the fixed type sample (tests the closed
    forms given the equilibrium strategy, free of type-sample error)."""
    if k == 1:
        rule = feas & (v + s - g > 0)
    else:
        hr = float(h_ratio(np.array([p]), k)[0])
        rule = feas & (v * (1 - p) ** (k - 1) - g + s * hr > 0)
    idx = rng.integers(0, len(v), games * k)
    n = rule[idx].reshape(games, k).sum(1)
    return float(np.mean(n == 0)), float(np.mean(np.maximum(n - 1, 0))), float(np.mean(rule))
