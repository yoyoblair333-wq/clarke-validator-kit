"""Finite-panel certificate of 'Aggregate Disambiguation Systems' (Part 1), written from the paper text.

Paper references in comments: Sec. 2.4 eq. (2), Theorem 2.1, Appendix E.2-E.4, Supplement S4 and S6.

Notation
    tau      inclusive decision threshold; population decision is 1[p >= tau]
    q_K      integer quota ceil(tau * K), computed with exact rational arithmetic (S6)
    e_acc    P(Bin(K, p) <  q_K)   panel error when the population accepts
    e_rej    P(Bin(K, p) >= q_K)   panel error when the population rejects
    Cert     1 iff (L >= tau and e_acc(L) <= delta) or (U < tau and e_rej(U) <= delta)   (Lemma E.6)
"""
from fractions import Fraction
import math

import numpy as np
from scipy import stats


def quota(K, tau):
    """q_K = ceil(tau*K) with exact rationals (S6 warns against float products)."""
    t = Fraction(str(tau)) if not isinstance(tau, Fraction) else tau
    v = t * K
    return int(-((-v.numerator) // v.denominator))


def e_acc(K, p, tau):
    return stats.binom.cdf(quota(K, tau) - 1, K, p)


def e_rej(K, p, tau):
    return stats.binom.sf(quota(K, tau) - 1, K, p)


def panel_error(K, p, tau):
    """Ideal pointwise panel error e_K(p) against the population decision (Definition E.1)."""
    p = np.asarray(p, dtype=float)
    return np.where(p >= tau, e_acc(K, p, tau), e_rej(K, p, tau))


def known_coverage(means, weights, K_grid, delta, tau):
    """R_K = sum_i w_i 1[e_K(p_i) <= delta] for a known discrete generator law (Definition E.2)."""
    means = np.asarray(means, float)
    weights = np.asarray(weights, float)
    return np.array([float(np.sum(weights * (panel_error(K, means, tau) <= delta))) for K in K_grid])


def clopper_pearson(c, M, alpha):
    """Two-sided exact interval from beta quantiles (S6)."""
    c = np.asarray(c)
    lo = np.where(c > 0, stats.beta.ppf(alpha / 2, np.maximum(c, 1), M - c + 1), 0.0)
    hi = np.where(c < M, stats.beta.ppf(1 - alpha / 2, c + 1, np.maximum(M - c, 1)), 1.0)
    return lo, hi


def cert_from_interval(L, U, K, delta, tau):
    L = np.asarray(L, float)
    U = np.asarray(U, float)
    acc = (L >= tau) & (e_acc(K, L, tau) <= delta)
    rej = (U < tau) & (e_rej(K, U, tau) <= delta)
    return acc | rej


def cert_table(M, alpha, K_grid, delta, tau):
    """Certification flag for every possible column count c = 0..M and every K: shape (M+1, |K|)."""
    c = np.arange(M + 1)
    L, U = clopper_pearson(c, M, alpha)
    return np.stack([cert_from_interval(L, U, K, delta, tau) for K in K_grid], axis=1), L, U


def eps_G(n_grid, eta_G, A):
    return math.sqrt(math.log(n_grid / eta_G) / (2 * A))


def mass_bound(R_hat, xi_E, n_grid, eta_G, A):
    """Theorem 2.1 / eq. (2)."""
    return np.maximum(0.0, R_hat - xi_E - eps_G(n_grid, eta_G, A))


def familywise_bound(R_hat, n_grid, eta_G, A):
    """Theorem E.7."""
    return np.maximum(0.0, R_hat - eps_G(n_grid, eta_G, A))


def sizing_rule(n_grid, eta_G, beta, xi_E=0.0):
    """A >= log(|K|/eta_G) / (2 (beta - xi_E)^2), rounded up (E.4)."""
    return math.ceil(math.log(n_grid / eta_G) / (2 * (beta - xi_E) ** 2))


def sample_counts(rng, cat_means_eval, M, rho, A, weights):
    """One calibration matrix, summarised by its column counts.

    Rows: with probability rho a row uses one common uniform for every column, else independent
    uniforms per cell (S4). For a shared row the cell is 1[U <= p_a], so the shared contribution to a
    column depends only on its latent mean; the independent contribution is Binomial(M - S, p_a).
    This is distributionally identical to building the full M x A matrix (verify.py builds it in full).
    Returns (category index per column, count per column).
    """
    cat = rng.choice(len(weights), size=A, p=weights)
    S = rng.binomial(M, rho) if rho > 0 else 0
    if S:
        u = rng.random(S)
        shared = np.array([(u <= p).sum() for p in cat_means_eval])
    else:
        shared = np.zeros(len(cat_means_eval), dtype=int)
    indep = rng.binomial(M - S, np.asarray(cat_means_eval)[cat])
    return cat, shared[cat] + indep
