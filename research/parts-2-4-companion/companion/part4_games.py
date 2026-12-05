"""Part 4 closed forms: thresholds, the first-valid-transaction entry game,
the all-pay priority contest, capital availability and joint dispersion."""
from fractions import Fraction
from math import comb, log, sqrt

import numpy as np

from .stats import norm_cdf


# ---- Corollary C.3 / Theorem C.2 -------------------------------------------
def private_threshold(gross_return=Fraction(3, 2), m=0, B=1):
    """Risk-neutral bond-only threshold: q R = (1 - q) B + m with R = (gross - 1) B."""
    R = (Fraction(gross_return) - 1) * B
    return (Fraction(B) + m) / (R + B)


def calibrated_reward(q_star, B, m=0.0):
    """Theorem C.2, equation (3)."""
    return ((1 - q_star) * B + m) / q_star


def trigger_payoff(q, B, R, m=0.0):
    return q * R - (1 - q) * B - m


# ---- Theorem D.2 -----------------------------------------------------------
def entry_advantage(p, N, v, s, g):
    """D_N(p) = v(1-p)^{N-1} - g + s (1-(1-p)^N)/(N p), extended to p = 0."""
    ratio = 1.0 if p == 0 else (1 - (1 - p) ** N) / (N * p)
    return v * (1 - p) ** (N - 1) - g + s * ratio


def entry_equilibrium(N, v, s, g, tol=1e-13):
    if g >= v + s:
        return 0.0
    if g <= s / N:
        return 1.0
    lo, hi = 0.0, 1.0
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if entry_advantage(mid, N, v, s, g) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def entry_outcomes(N, v, s, g):
    p = entry_equilibrium(N, v, s, g)
    no_appeal = (1 - p) ** N
    redundant = N * p - (1 - no_appeal)
    return dict(p=p, no_appeal=no_appeal, redundant=redundant, redundant_over_N=redundant / N)


def entry_advantage_bruteforce(p, N, v, s, g):
    """Same quantity from the definition: enumerate the other N-1 actors' submissions."""
    sub, wait = 0.0, 0.0
    for x in range(N):
        w = comb(N - 1, x) * p ** x * (1 - p) ** (N - 1 - x)
        sub += w * (v + s / (x + 1) - g)
        wait += w * (v if x > 0 else 0.0)
    return sub - wait


def volunteer_benchmark(N, k, v):
    p = 1 - (k / v) ** (1 / (N - 1))
    return p, (k / v) ** (N / (N - 1))


# ---- Proposition D.3 -------------------------------------------------------
def allpay_cdf(b, N, s):
    return (np.clip(b, 0, s) / s) ** (1 / (N - 1))


def allpay_mean_bid(N, s, grid=200_001):
    b = np.linspace(0, s, grid)
    y = 1 - allpay_cdf(b, N, s)
    return float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(b)))


# ---- Proposition D.5 -------------------------------------------------------
LADDER = (7, 13, 25, 49, 97, 193, 385, 769)


def appeal_ladder(first_normal=5, rungs=8):
    out, n = [], first_normal
    for _ in range(rungs):
        out.append(n + 2)
        n = 2 * n + 1
    return out


def capital_threshold(B, lam=0.0, m0=0.0, x=0.0, zeta=0.5):
    return (1 + lam + (m0 - x) / B) / (1 + zeta)


def lognormal_below(B, median=100.0, sigma=1.0):
    return norm_cdf(log(B / median) / sigma)


def availability(B, N, median=100.0, sigma=1.0):
    return 1 - lognormal_below(B, median, sigma) ** N


# ---- Proposition B.3 -------------------------------------------------------
def joint_dispersion_regret(L, x, L_star, x_star, delta):
    """Δ E[|L − L*| 1{(L − L*)(x − x*) < 0}] for samples (L, x)."""
    L, x = np.asarray(L), np.asarray(x)
    return float(delta * np.mean(np.abs(L - L_star) * ((L - L_star) * (x - x_star) < 0)))


def misspecification_regret_uniform(kappa, t, q_star):
    """Proposition C.4 under q ~ Uniform[0, 1]."""
    return kappa / 2 * (t - q_star) ** 2
