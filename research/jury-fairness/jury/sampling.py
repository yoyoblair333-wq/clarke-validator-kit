"""Exact and simulated maths for weighted committee draws without replacement.

The model ("successive sampling"): a committee of n is drawn one validator at a time,
each draw proportional to weight among the validators not yet drawn. GenLayer's docs say
committee selection is weighted by selection weight and that successive draws exclude
identities "already consumed by that selection"; drawing with replacement and rejecting
repeats gives exactly the same distribution, so the two readings coincide.

Exact computations use the exponential-race representation: give validator i an
independent key T_i ~ Exp(rate w_i); the n smallest keys form the committee, in draw order.
Then, for a set A of validators,

    P(at least m members of A in the committee) = P(A's m-th key < the rest's (n-m+1)-th key)
        = integral over t of  d/dt P(N_A(t) >= m) * P(N_rest(t) <= n-m)  dt,

where N_S(t) counts members of S whose key is below t (a Poisson-binomial variable with
p_j(t) = 1 - exp(-w_j t)). When A's members share one weight w_a the first factor is a
Beta density after the change of variable u = 1 - exp(-w_a t), so the integral is an
expectation under Beta(m, k-m+1) and Gauss-Jacobi quadrature evaluates it to ~1e-12.

Everything here is checked in tests/ against (i) the hypergeometric distribution (equal
weights), (ii) brute-force enumeration of every ordered draw for small pools, and (iii)
Monte Carlo.
"""
from __future__ import annotations

import itertools
import math
from functools import lru_cache

import numpy as np
from scipy.special import roots_jacobi, roots_legendre, gammaln

# ----------------------------------------------------------------------------------------
# Poisson-binomial CDF, vectorised over time points
# ----------------------------------------------------------------------------------------

def _poisbin_cdf(p: np.ndarray, kmax: int) -> np.ndarray:
    """P(N <= kmax) for N = sum of independent Bernoulli(p[:, j]); p has shape (T, J).

    Dynamic programme truncated at kmax + 1 states (state kmax+1 absorbs 'more than kmax').
    Returns shape (T,).
    """
    T = p.shape[0]
    if kmax < 0:
        return np.zeros(T)
    dist = np.zeros((T, kmax + 2))
    dist[:, 0] = 1.0
    for j in range(p.shape[1]):
        pj = p[:, j:j + 1]
        new = dist * (1.0 - pj)
        new[:, 1:] += dist[:, :-1] * pj
        new[:, -1] += dist[:, -1] * pj[:, 0]  # overflow state stays overflow
        dist = new
    return dist[:, :kmax + 1].sum(axis=1)


# ----------------------------------------------------------------------------------------
# Inclusion probabilities (Part 1)
# ----------------------------------------------------------------------------------------

_LEG = {}


def _legendre01(nodes: int):
    if nodes not in _LEG:
        x, w = roots_legendre(nodes)
        _LEG[nodes] = ((x + 1) / 2, w / 2)
    return _LEG[nodes]


def inclusion_probs(weights, n: int, nodes: int = 256) -> np.ndarray:
    """Exact P(validator i is in a committee of n) for every i, successive sampling.

    pi_i = integral_0^1 P(N_{-i}(t(u)) <= n-1) du with t(u) = -ln(1-u)/w_i.
    The probabilities sum to n (checked in tests).
    """
    w = np.asarray(weights, float)
    N = len(w)
    if n >= N:
        return np.ones(N)
    x, qw = _legendre01(nodes)
    out = np.empty(N)
    for i in range(N):
        others = np.delete(w, i)
        # Change of variable 1-u = (1-x)^q. The integrand behaves like powers (1-u)^(w_j/w_i)
        # near u = 1; q makes every exponent at least 2, so Gauss-Legendre converges fast even
        # when a validator is much heavier than the lightest other one.
        q = max(1.0, 2.0 * w[i] / others.min())
        log1mu = q * np.log1p(-x)
        t = -log1mu / w[i]
        jac = q * np.exp((q - 1) * np.log1p(-x))
        p = -np.expm1(-np.outer(t, others))
        out[i] = float((qw * jac) @ _poisbin_cdf(p, n - 1))
    return out


# ----------------------------------------------------------------------------------------
# Attacker seat-count distribution (Part 2)
# ----------------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _jacobi(nodes: int, a: float, b: float):
    # weight (1-x)^a (1+x)^b on [-1, 1]
    x, w = roots_jacobi(nodes, a, b)
    return x, w


def p_at_least(m: int, k: int, w_att: float, honest, n: int, nodes: int = 160) -> float:
    """Exact P(at least m of k equal-weight attacker identities sit in a committee of n),
    drawn by successive sampling from the k attackers plus the honest validators.

    Accuracy: about 1e-12 when identities weigh no more than a few times the honest
    validators (every budget row here: identities sit at or near the minimum stake); about
    1e-6 in the extreme case of identities 10-50 times heavier than every honest validator
    (tests/test_sampling.py checks both).
    """
    honest = np.asarray(honest, float)
    H = len(honest)
    if m <= 0:
        return 1.0
    if m > min(k, n):
        return 0.0
    if n >= k + H:  # everyone is seated
        return 1.0 if k >= m else 0.0
    # U ~ Beta(m, k-m+1) on [0,1]; on x in [-1,1] with u=(1+x)/2 the weight is
    # (1-x)^(k-m) (1+x)^(m-1)
    a, b = float(k - m), float(m - 1)
    x, qw = _jacobi(nodes, a, b)
    u = (1 + x) / 2
    # normalise: integral of Beta density = 1  ->  divide by sum of weights
    t = -np.log1p(-u) / w_att
    p = -np.expm1(-np.outer(t, honest))
    G = _poisbin_cdf(p, n - m)
    return float(np.clip(qw @ G / qw.sum(), 0.0, 1.0))


def seat_distribution(k: int, w_att: float, honest, n: int, nodes: int = 160) -> np.ndarray:
    """Exact distribution of the number of attacker seats (0..min(k, n)) in a committee of n."""
    top = min(k, n)
    ge = np.array([p_at_least(m, k, w_att, honest, n, nodes) for m in range(top + 2)])
    ge[0] = 1.0
    ge[-1] = 0.0
    pmf = ge[:-1] - ge[1:]
    return np.clip(pmf, 0.0, 1.0)


def majority(n: int) -> int:
    """Seats needed for a strict majority of n (assumption: more than half)."""
    return n // 2 + 1


def p_majority(k, w_att, honest, n, nodes=160):
    return p_at_least(majority(n), k, w_att, honest, n, nodes)


def p_majority_and_leader(k, w_att, honest, n, nodes=160):
    """P(attacker majority AND the leader seat is the attacker's), with the leader uniform
    among the n members (what Bradbury's data show)."""
    pmf = seat_distribution(k, w_att, honest, n, nodes)
    j = np.arange(len(pmf))
    mask = j >= majority(n)
    return float((pmf[mask] * j[mask] / n).sum())


# ----------------------------------------------------------------------------------------
# Reference implementations used by the tests and the Monte Carlo cross-checks
# ----------------------------------------------------------------------------------------

def hypergeom_at_least(m: int, k: int, H: int, n: int) -> float:
    """Equal weights: attacker seats are hypergeometric."""
    def lc(a, b):
        if b < 0 or b > a:
            return -math.inf
        return gammaln(a + 1) - gammaln(b + 1) - gammaln(a - b + 1)
    tot = lc(k + H, n)
    return float(sum(math.exp(lc(k, j) + lc(H, n - j) - tot) for j in range(m, min(k, n) + 1)))


def brute_force_inclusion(weights, n):
    """Enumerate every ordered draw (small pools only)."""
    w = list(map(float, weights))
    N = len(w)
    pi = np.zeros(N)
    for seq in itertools.permutations(range(N), n):
        p, rem = 1.0, sum(w)
        for s in seq:
            p *= w[s] / rem
            rem -= w[s]
        for s in seq:
            pi[s] += p
    return pi


def brute_force_count(weights, members, n):
    """Exact distribution of how many of `members` are drawn (small pools only)."""
    w = list(map(float, weights))
    N = len(w)
    members = set(members)
    out = np.zeros(n + 1)
    for seq in itertools.permutations(range(N), n):
        p, rem = 1.0, sum(w)
        for s in seq:
            p *= w[s] / rem
            rem -= w[s]
        out[sum(1 for s in seq if s in members)] += p
    return out


def draw_committees(weights, n: int, reps: int, rng: np.random.Generator, exclude_mask=None):
    """Monte Carlo: `reps` committees of n by exponential keys. Returns (reps, n) indices in
    draw order (first = first drawn)."""
    w = np.asarray(weights, float)
    keys = rng.exponential(size=(reps, len(w))) / w
    if exclude_mask is not None:
        keys[:, exclude_mask] = np.inf
    idx = np.argpartition(keys, n - 1, axis=1)[:, :n]
    order = np.take_along_axis(keys, idx, axis=1).argsort(axis=1)
    return np.take_along_axis(idx, order, axis=1)


def mc_attacker_seats(k, w_att, honest, n, reps, rng, chunk=200_000):
    """Monte Carlo seat counts for k equal attackers (indices 0..k-1) among honest."""
    w = np.concatenate([np.full(k, float(w_att)), np.asarray(honest, float)])
    counts = []
    done = 0
    while done < reps:
        r = min(chunk, reps - done)
        keys = rng.exponential(size=(r, len(w))) / w
        idx = np.argpartition(keys, n - 1, axis=1)[:, :n]
        counts.append((idx < k).sum(axis=1))
        done += r
    return np.concatenate(counts)
