"""Exact probabilities of the exponential race (successive weighted sampling without replacement).

A validator with weight w_i gets key E_i ~ Exp(w_i); the committee is the k smallest keys. Given its own key t,
validator i is seated iff fewer than k of the others have a key below t:
    f_i(t) = P(N_i(t) <= k - 1),   N_i(t) = sum_{j != i} Bernoulli(1 - exp(-w_j t))   (Poisson-binomial)
Fair inclusion:          pi_i     = integral w_i exp(-w_i t) f_i(t) dt
Best of c beacons (the withholding attacker keeps the smallest of its c independent keys, Exp(c w_i)):
                          pi_i(c)  = integral c w_i exp(-c w_i t) f_i(t) dt
Weights are normalised to sum 1 so t is of order 1.
"""
import numpy as np
from scipy import integrate


def f_seated(t, w_others, k):
    """P(at most k-1 of the others have a key below t), vectorised over t (1-D array)."""
    t = np.atleast_1d(np.asarray(t, dtype=float))
    q = 1.0 - np.exp(-np.outer(t, w_others))          # (T, n-1)
    dp = np.zeros((t.size, k))
    dp[:, 0] = 1.0
    for j in range(q.shape[1]):
        qj = q[:, j:j + 1]
        new = dp * (1 - qj)
        new[:, 1:] += dp[:, :-1] * qj
        dp = new
    return dp.sum(axis=1)


def inclusion(w, i, k, c=1.0):
    w = np.asarray(w, dtype=float)
    w = w / w.sum()
    others = np.delete(w, i)
    rate = c * w[i]
    g = lambda t: rate * np.exp(-rate * t) * f_seated(t, others, k)[0]
    val, err = integrate.quad(g, 0, np.inf, limit=400, epsabs=1e-13, epsrel=1e-11)
    return val, err


def inclusion_all(w, k, c=1.0):
    return np.array([inclusion(w, i, k, c)[0] for i in range(len(w))])


def mc_inclusion(w, k, draws, rng, chunk=200_000):
    """Monte Carlo inclusion and first-seat frequencies of the same race (numpy, float keys)."""
    w = np.asarray(w, dtype=float)
    n = len(w)
    inc = np.zeros(n)
    first = np.zeros(n)
    done = 0
    while done < draws:
        m = min(chunk, draws - done)
        keys = rng.exponential(size=(m, n)) / w
        part = np.argpartition(keys, k - 1, axis=1)[:, :k]
        inc += np.bincount(part.ravel(), minlength=n)
        first += np.bincount(keys.argmin(axis=1), minlength=n)
        done += m
    return inc / draws, first / draws


def history_counts(w, k, epochs, rng):
    """One simulated history: (first-seat counts, inclusion counts) over `epochs` draws."""
    w = np.asarray(w, dtype=float)
    n = len(w)
    keys = rng.exponential(size=(epochs, n)) / w
    part = np.argpartition(keys, k - 1, axis=1)[:, :k]
    return np.bincount(keys.argmin(axis=1), minlength=n), np.bincount(part.ravel(), minlength=n)
