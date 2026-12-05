"""Part 2, §S1 first pipeline: the homogeneous independent-round benchmark.

Statistical schedule (Definition D.1, R_max = 18 rounds): normal rounds 5, 11, 23, ...,
appeal rounds = previous normal + 2, the uncapped 1537 represented by the
involve-all cap 1535. Every round draws fresh Binomial(n_r, 1/2 + γ) ballots and
decides by strict majority. D∞ = Accept without loss of generality.

Policies: no appeals (π ≡ 0); the perfect oracle π* (appeals exactly the wrong
rounds); the fresh-signal watcher (Definition K.24: a fresh independent signal,
correct with probability p_a, and an appeal exactly when it differs from the round
decision). The last modelled round always finalizes.
"""
import numpy as np

from .stats import binom_cdf_le, norm_cdf, wilson, Z999

R_MAX = 18
CAP = 1535
SEED = 42


def schedule(r_max=R_MAX, cap=CAP):
    out, normal = [], 5
    while len(out) < r_max:
        out.append(min(normal, cap))
        if len(out) < r_max:
            out.append(min(normal + 2, cap))
        normal = 2 * normal + 1
    return out


SCHED = schedule()


def round_errors(gamma, sched=SCHED):
    p = 0.5 + gamma
    return np.array([binom_cdf_le(n, p, n // 2) for n in sched])


def coarse_round_bound(gamma, sched=SCHED):
    return np.minimum(1.0, 2 * np.exp(-np.array(sched) * gamma ** 2 / 2))


def perfect(gamma, sched=SCHED):
    eps = round_errors(gamma, sched)
    reach = np.concatenate([[1.0], np.cumprod(eps[:-1])])
    return dict(error=float(np.prod(eps)), seats=float((reach * np.array(sched)).sum()))


def watcher(gamma, pa=0.9, sched=SCHED):
    eps = round_errors(gamma, sched)
    reach, err, seats = 1.0, 0.0, 0.0
    R = len(sched)
    for r in range(R):
        seats += reach * sched[r]
        if r == R - 1:
            err += reach * eps[r]
            break
        err += reach * eps[r] * (1 - pa)
        reach *= eps[r] * pa + (1 - eps[r]) * (1 - pa)
    return dict(error=float(err), seats=float(seats))


def union_benchmark(gamma, pa=0.9, sched=SCHED):
    """Theorem K.25 with the exact homogeneous ε_r in place of ε̄_r."""
    eps = round_errors(gamma, sched)
    return float((1 - pa) * eps[:-1].sum() + eps[-1])


def flip_probability(gamma, k0, n0=5, n1=7):
    """Fig. S3: P(d_1 ≠ d_0 | k_0) with D∞ = Accept and fresh round-1 ballots."""
    e1 = binom_cdf_le(n1, 0.5 + gamma, n1 // 2)
    d0_accept = 2 * k0 > n0
    return e1 if d0_accept else 1 - e1


def plug_in_score(k0, n0=5, n1=7):
    mu = k0 / n0
    sig = (mu * (1 - mu)) ** 0.5
    if sig == 0:
        return 0.0
    return norm_cdf(-abs(mu - 0.5) * n1 ** 0.5 / sig)


GRID = np.linspace(0.02, 0.45, 18)


# ---------------- Monte Carlo ----------------
def mc_round_errors(gammas=(0.05, 0.1, 0.2, 0.3), draws=400_000, seed=SEED, sched=SCHED):
    rng = np.random.default_rng(seed)
    out = {}
    for g in gammas:
        out[g] = [int((rng.binomial(n, 0.5 + g, size=draws) <= n // 2).sum()) for n in sched]
    return out


def mc_policies(gammas=GRID, pa=0.9, draws=200_000, seed=SEED + 1, sched=SCHED):
    """Simulate no-appeal, perfect and watcher policies end to end (shared round draws)."""
    rng = np.random.default_rng(seed)
    R = len(sched)
    res = []
    for g in gammas:
        wrong = np.stack([rng.binomial(n, 0.5 + g, size=draws) <= n // 2 for n in sched])  # R x draws
        sig_ok = rng.random((R, draws)) < pa
        # watcher
        alive = np.ones(draws, bool)
        final_wrong = np.zeros(draws, bool)
        seats = np.zeros(draws)
        for r in range(R):
            seats[alive] += sched[r]
            if r == R - 1:
                final_wrong[alive] = wrong[r][alive]
                break
            appeal = np.where(wrong[r], sig_ok[r], ~sig_ok[r])
            stop = alive & ~appeal
            final_wrong[stop] = wrong[r][stop]
            alive &= appeal
        # perfect: reaches r iff all previous wrong
        reach = np.vstack([np.ones(draws, bool), np.cumprod(wrong[:-1], axis=0).astype(bool)])
        pseats = (reach * np.array(sched)[:, None]).sum(0)
        res.append(dict(gamma=float(g), noappeal_events=int(wrong[0].sum()),
                        watcher_events=int(final_wrong.sum()), watcher_seats=float(seats.mean()),
                        watcher_seats_se=float(seats.std(ddof=1) / draws ** 0.5),
                        perfect_events=int(wrong.all(0).sum()), perfect_seats=float(pseats.mean()),
                        perfect_seats_se=float(pseats.std(ddof=1) / draws ** 0.5), draws=draws))
    return res


def mc_round0(gammas=GRID, draws=200_000, seed=SEED + 2):
    rng = np.random.default_rng(seed)
    return [int((rng.binomial(5, 0.5 + g, size=draws) <= 2).sum()) for g in gammas]
