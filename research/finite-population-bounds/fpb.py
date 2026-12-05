"""Finite-population panel error on GenLayer stake: exact values, Part 2 bounds, Monte Carlo.

Implements prereg.json. numpy + scipy. No network access.

Exact panel error
  uniform design   generating-function DP over validators, states (size, agree count)
  successive PPSWOR exponential clocks T_i ~ Exp(w_i); the committee is the first n
                   arrivals. P(error) = integral over t of sum_j w_j e^{-w_j t} *
                   P(n-1 others arrived by t, the error event on the n), computed by a
                   DP with states (size, agree count, marker for the arriving
                   validator), vectorised over quadrature nodes in u = ln t.
"""
import csv
import math
from fractions import Fraction

import numpy as np

LADDER = (5, 7, 11, 13, 23, 25, 47)
MEANS = (0.60, 0.70, 0.80)
SHAPES = ("HOM", "TWO-A", "TWO-D", "LIN-A", "LIN-D")
MIN_STAKE = 42000.0
SEED = 20261205
DRAWS = 1_000_000


# ----------------------------------------------------------------------------- pools
def load_pools(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))

    def weight(r):
        return math.sqrt(0.6 * float(r["self_stake_gen"]) + 0.4 * float(r["delegated_stake_gen"]))

    def pool(sel):
        vs = [(weight(r), r["validator_wallet"].lower(), r) for r in sel]
        vs.sort(key=lambda x: (x[0], x[1]))
        return [v[0] for v in vs], [v[1] for v in vs]

    total = lambda r: float(r["self_stake_gen"]) + float(r["delegated_stake_gen"])
    pools = {}
    pools["CG"] = dict(w=[1.0] * 42, ids=[f"seat{i:02d}" for i in range(42)], design="uniform", role="primary")
    w, ids = pool([r for r in rows if r["network"] == "clarke" and total(r) >= MIN_STAKE])
    pools["CS"] = dict(w=w, ids=ids, design="ppswor", role="primary")
    w, ids = pool([r for r in rows if r["network"] == "bradbury" and r["selectable"] == "1"])
    pools["BR"] = dict(w=w, ids=ids, design="ppswor", role="primary")
    w, ids = pool([r for r in rows if r["network"] == "clarke"])
    pools["CA"] = dict(w=w, ids=ids, design="ppswor", role="secondary")
    for p in pools.values():
        p["N"] = len(p["w"])
        p["alpha"] = min(p["w"]) / max(p["w"])
    return pools


def profile(shape, pbar, N, exact=False):
    """p_i in validator_order (weight ascending). exact=True returns Fractions."""
    F = Fraction if exact else float
    pb = Fraction(str(pbar)) if exact else pbar
    low = Fraction(9, 20) if exact else 0.45
    if shape == "HOM":
        return [pb] * N
    if shape in ("TWO-A", "TWO-D"):
        k = N // 4
        ph = (N * pb - low * k) / (N - k)
        p = [low] * k + [ph] * (N - k)  # smallest weights weak
        return p if shape == "TWO-A" else p[::-1]
    if shape in ("LIN-A", "LIN-D"):
        h = Fraction(3, 20) if exact else 0.15
        p = [pb + h * (F(2 * r) / (N - 1) - 1) for r in range(N)]  # largest weight most accurate
        return p if shape == "LIN-A" else p[::-1]
    raise ValueError(shape)


# ----------------------------------------------------------------------------- exact, uniform
def exact_uniform_all(p):
    """Error for every n = 1..N under the uniform design. Returns array err[n]."""
    N = len(p)
    coef = np.zeros((N + 1, N + 1))
    coef[0, 0] = 1.0
    for pi in p:
        new = coef.copy()
        new[1:, :] += (1 - pi) * coef[:-1, :]
        new[1:, 1:] += pi * coef[:-1, :-1]
        coef = new
    err = np.full(N + 1, np.nan)
    for n in range(1, N + 1):
        m = (n - 1) // 2
        err[n] = coef[n, : m + 1].sum() / math.comb(N, n)
    return err


# ----------------------------------------------------------------------------- exact, PPSWOR
def _nodes(w, panels, order=20):
    w = np.asarray(w, float)
    lo = math.log(1e-18 / w.sum())
    hi = math.log(80.0 / w.min())
    x, g = np.polynomial.legendre.leggauss(order)
    edges = np.linspace(lo, hi, panels + 1)
    us, ws = [], []
    for a, b in zip(edges[:-1], edges[1:]):
        us.append((b - a) / 2 * x + (a + b) / 2)
        ws.append((b - a) / 2 * g)
    u = np.concatenate(us)
    t = np.exp(u)
    return t, np.concatenate(ws) * t  # quadrature weight includes dt = t du


def _ppswor_once(w, p, panels):
    w = np.asarray(w, float) / max(w)
    N = len(w)
    t, qw = _nodes(w, panels)
    T = t.size
    dp = np.zeros((N + 1, N + 1, 2, T))
    dp[0, 0, 0, :] = 1.0
    for wi, pi in zip(w, p):
        b = np.exp(-wi * t)
        a = -np.expm1(-wi * t)
        c = wi * b
        new = dp * b
        new[1:, :, 0] += a * (1 - pi) * dp[:-1, :, 0]
        new[1:, 1:, 0] += a * pi * dp[:-1, :-1, 0]
        new[1:, :, 1] += a * (1 - pi) * dp[:-1, :, 1] + c * (1 - pi) * dp[:-1, :, 0]
        new[1:, 1:, 1] += a * pi * dp[:-1, :-1, 1] + c * pi * dp[:-1, :-1, 0]
        dp = new
    err = np.full(N + 1, np.nan)
    mass = np.full(N + 1, np.nan)
    for n in range(1, N + 1):
        m = (n - 1) // 2
        err[n] = float(dp[n, : m + 1, 1, :].sum(axis=0) @ qw)
        mass[n] = float(dp[n, :, 1, :].sum(axis=0) @ qw)
    return err, mass


def exact_ppswor_all(w, p, panels=24):
    """Error for every n under successive PPSWOR, with a K vs 2K convergence check."""
    e1, m1 = _ppswor_once(w, p, panels)
    e2, m2 = _ppswor_once(w, p, 2 * panels)
    n = np.arange(len(e1))
    ok = np.all((np.abs(e1[1:] - e2[1:]) <= 1e-12) | (np.abs(e1[1:] - e2[1:]) <= 1e-9 * np.abs(e2[1:])))
    return e2, dict(converged=bool(ok), max_abs_diff=float(np.nanmax(np.abs(e1 - e2))),
                    mass_err=float(np.nanmax(np.abs(m2[1:] - 1))), n=n)


def inclusion_probs(w, panels=96):
    """pi[i, n] = P(validator i in the first n successive draws), all n = 0..N."""
    w = np.asarray(w, float) / max(w)
    N = len(w)
    t, qw = _nodes(w, panels)
    a_all = -np.expm1(-np.outer(w, t))
    b_all = np.exp(-np.outer(w, t))
    pi = np.zeros((N, N + 1))
    for i in range(N):
        cnt = np.zeros((N, t.size))
        cnt[0] = 1.0
        for k in range(N):
            if k == i:
                continue
            new = cnt * b_all[k]
            new[1:] += cnt[:-1] * a_all[k]
            cnt = new
        cdf = np.cumsum(cnt, axis=0)  # P(#others arrived by t <= c)
        dens = w[i] * b_all[i] * qw
        for n in range(1, N + 1):
            pi[i, n] = float(cdf[n - 1] @ dens)
    return pi


# ----------------------------------------------------------------------------- bounds
def _minimise(f, lo, hi, grid=20001):
    ts = np.linspace(lo, hi, grid + 2)[1:-1]
    vals = f(ts)
    j = int(np.argmin(vals))
    a = ts[max(j - 1, 0)] if j > 0 else lo
    b = ts[min(j + 1, grid - 1)] if j < grid - 1 else hi
    g = (math.sqrt(5) - 1) / 2
    x1, x2 = b - g * (b - a), a + g * (b - a)
    f1, f2 = float(f(np.array([x1]))[0]), float(f(np.array([x2]))[0])
    for _ in range(200):
        if f1 <= f2:
            b, x2, f2 = x2, x1, f1
            x1 = b - g * (b - a)
            f1 = float(f(np.array([x1]))[0])
        else:
            a, x1, f1 = x1, x2, f2
            x2 = a + g * (b - a)
            f2 = float(f(np.array([x2]))[0])
    best = min(f1, f2, float(vals[j]))
    return best


def c4_opt(n, N, gamma):
    if gamma <= 0:
        return math.inf
    if n >= N:
        return math.exp(-2 * n * gamma ** 2)
    fpc = 1 - (n - 1) / N
    f = lambda t: np.exp(-2 * n * (gamma - t) ** 2) + np.exp(-2 * n * t ** 2 / fpc)
    return _minimise(f, 0.0, gamma)


def c4_coarse(n, gamma):
    return 2 * math.exp(-n * gamma ** 2 / 2) if gamma > 0 else math.inf


def c6_v(n, N, alpha, Delta, alt=False):
    """Second-branch coefficient (1+4 alpha^2) as printed in Theorem C.6; alt=True uses
    (1+4 alpha), the reading that reproduces Remark C.7's n=1535 row (AMENDMENT-1.md)."""
    coef = (1 + 4 * alpha) if alt else (1 + 4 * alpha ** 2)
    return min(4 * Delta ** 2 * n, coef / (alpha * (1 - alpha)) * Delta ** 2 * N * ((N - n) / N) ** alpha)


def c6_opt(n, N, alpha, Delta, gamma_w, alt=False):
    if not (alpha < 1) or gamma_w <= 0:
        return None
    if Delta == 0 or n >= N:
        return math.exp(-2 * n * gamma_w ** 2)
    v = c6_v(n, N, alpha, Delta, alt)
    f = lambda t: np.exp(-(n ** 2) * t ** 2 / (2 * v)) + np.exp(-2 * n * (gamma_w - t) ** 2)
    return _minimise(f, 0.0, gamma_w)


def nu_bound(n, N, alpha, gamma):
    """alpha^{-n} * C4opt: near-uniform transfer (this study)."""
    c4 = c4_opt(n, N, gamma)
    try:
        return math.exp(-n * math.log(alpha)) * c4
    except OverflowError:
        return math.inf


# ----------------------------------------------------------------------------- Monte Carlo
def monte_carlo(w, p, draws=DRAWS, seed=SEED, batch=50_000):
    """Counts of errors for every n from one stream of successive orders + ballots."""
    rng = np.random.default_rng(seed)
    w = np.asarray(w, float)
    p = np.asarray(p, float)
    N = len(w)
    errs = np.zeros(N + 1, dtype=np.int64)
    thresh = (np.arange(1, N + 1) - 1) // 2
    done = 0
    while done < draws:
        B = min(batch, draws - done)
        clocks = rng.exponential(size=(B, N)) / w
        order = np.argsort(clocks, axis=1)
        agree = rng.random((B, N)) < p
        cums = np.cumsum(np.take_along_axis(agree, order, axis=1), axis=1)
        errs[1:] += (cums <= thresh).sum(axis=0)
        done += B
    return errs


def wilson(k, n, z):
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


# ----------------------------------------------------------------------------- brute force (G3)
def brute_ppswor_fraction(w, p, n):
    """Exact rational error via subset DP of the successive law (small N only)."""
    N = len(w)
    W = sum(w)
    f = {0: Fraction(1)}
    for mask in range(1, 1 << N):
        k = bin(mask).count("1")
        if k > n:
            continue
        sw = sum(w[i] for i in range(N) if mask >> i & 1)
        tot = Fraction(0)
        for j in range(N):
            if mask >> j & 1:
                prev = mask ^ (1 << j)
                tot += f[prev] * w[j] / (W - (sw - w[j]))
        f[mask] = tot
    m = (n - 1) // 2
    err = Fraction(0)
    for mask, pr in f.items():
        if bin(mask).count("1") != n:
            continue
        dist = [Fraction(1)]
        for i in range(N):
            if mask >> i & 1:
                nd = [Fraction(0)] * (len(dist) + 1)
                for v, q in enumerate(dist):
                    nd[v] += q * (1 - p[i])
                    nd[v + 1] += q * p[i]
                dist = nd
        err += pr * sum(dist[: m + 1])
    return err
