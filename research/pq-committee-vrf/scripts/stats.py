#!/usr/bin/env python3
"""C2 statistics on the 10,000 offline epochs (pre-registered tests in data/prereg.json).

    python3 scripts/stats.py        reads data/offline/*, writes data/c2_stats.json and data/c2_by_validator.csv

Primary:   first-seat counts vs w_i / sum(w), Pearson chi-square, df 47 (scipy.stats.chisquare; and by hand).
Secondary: inclusion counts (all 5 seats) vs exact inclusion probabilities (pqvrf.race, numerical integration,
           cross-checked by 4,000,000 Monte Carlo draws), p-value from a Monte Carlo null of 1,000 histories.
Controls:  the hash-based LINEAR-stake draw on the same outputs (power control, must be flagged);
           1,000 numpy sqrt-stake histories (calibration: false-alarm rate at alpha 0.01);
           1,000 numpy linear-stake histories (power of the primary test).
Also: maximum-likelihood stake exponent beta from first seats (profile-likelihood 95% interval).
"""
import csv, json, os, sys

import numpy as np
from scipy import optimize, stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqvrf import race  # noqa: E402

OFF = os.path.join(ROOT, "data", "offline")
SEED = 20261204                       # numpy seed for the control simulations, fixed in this file


def wilson(x, n, z=1.96):
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [float(c - h), float(c + h)]


def counts(path, n):
    first = np.zeros(n, int)
    inc = np.zeros(n, int)
    rows = list(csv.reader(open(path)))[1:]
    for r in rows:
        seats = [int(x) for x in r[1:]]
        first[seats[0]] += 1
        for s in seats:
            inc[s] += 1
    return first, inc, len(rows)


def pearson(obs, p):
    e = obs.sum() * p
    x2 = float(((obs - e) ** 2 / e).sum())
    return x2


def beta_fit(first, stake):
    ls = np.log(stake)

    def nll(b):
        lp = b * ls - np.log(np.exp(b * ls).sum())
        return -float((first * lp).sum())
    r = optimize.minimize_scalar(nll, bounds=(0, 2), method="bounded", options={"xatol": 1e-8})
    b0, m = r.x, r.fun
    lo = optimize.brentq(lambda b: nll(b) - m - 1.920729, 0, b0)
    hi = optimize.brentq(lambda b: nll(b) - m - 1.920729, b0, 2)
    return {"beta_hat": round(float(b0), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


def main():
    S = json.load(open(os.path.join(OFF, "setup.json")))
    ids = S["ids"]
    n, k = len(ids), S["k"]
    w = np.array([int(S["weights_sqrt"][str(i)]) for i in ids], dtype=float)
    wl = np.array([int(S["weights_linear"][str(i)]) for i in ids], dtype=float)
    stake = np.array([int(S["stake_wei"][str(i)]) for i in ids], dtype=float) / 1e18
    p1 = w / w.sum()
    first, inc, N = counts(os.path.join(OFF, "committees_sqrt.csv"), n)
    lfirst, linc, _ = counts(os.path.join(OFF, "committees_linear.csv"), n)

    # exact inclusion probabilities, two ways
    pi = race.inclusion_all(w, k)
    rng = np.random.default_rng(SEED)
    mc_inc, mc_first = race.mc_inclusion(w, k, 4_000_000, rng)
    pi_lin = race.inclusion_all(wl, k)

    # primary, two ways
    sc = stats.chisquare(first, N * p1)
    x2_hand = pearson(first, p1)
    p_hand = float(stats.chi2.sf(x2_hand, n - 1))
    # power control on the hash-based linear draw, same test
    lc = stats.chisquare(lfirst, N * p1)

    # secondary with Monte Carlo null; calibration and power from the same machinery
    x2_inc = pearson(inc, pi / k)
    null_inc, null_first_p, lin_first_p = [], [], []
    for _ in range(1000):
        f0, i0 = race.history_counts(w, k, N, rng)
        null_inc.append(pearson(i0, pi / k))
        null_first_p.append(stats.chisquare(f0, N * p1).pvalue)
        fl, _ = race.history_counts(wl, k, N, rng)
        lin_first_p.append(stats.chisquare(fl, N * p1).pvalue)
    null_inc = np.array(null_inc)
    p_inc = float((1 + (null_inc >= x2_inc).sum()) / (1 + len(null_inc)))
    x2_inc_lin = pearson(linc, pi / k)
    p_inc_lin = float((1 + (null_inc >= x2_inc_lin).sum()) / (1 + len(null_inc)))
    fa = int((np.array(null_first_p) < 0.01).sum())
    # sensitivity: how far from beta = 0.5 the primary test notices at 10,000 epochs (200 histories each)
    sens = {}
    for beta in (0.45, 0.55, 0.6):
        wb = stake ** beta
        hits = sum(stats.chisquare(race.history_counts(wb, k, N, rng)[0], N * p1).pvalue < 0.01 for _ in range(200))
        sens[str(beta)] = {"n": 200, "flagged_at_0.01": int(hits), "rate": hits / 200}
    pw = int((np.array(lin_first_p) < 0.01).sum())

    # per validator
    rows = []
    zmax = 0.0
    for j, i in enumerate(ids):
        z1 = (first[j] - N * p1[j]) / np.sqrt(N * p1[j] * (1 - p1[j]))
        zi = (inc[j] - N * pi[j]) / np.sqrt(N * pi[j] * (1 - pi[j]))
        zmax = max(zmax, abs(z1), abs(zi))
        rows.append({"id": i, "stake_gen": int(stake[j]), "weight": int(w[j]),
                     "first_seat_expected": round(N * p1[j], 2), "first_seat_observed": int(first[j]),
                     "first_seat_ci95": [round(x * N, 1) for x in wilson(first[j], N)], "first_seat_z": round(float(z1), 3),
                     "inclusion_exact": round(float(pi[j]), 6), "inclusion_mc_4M": round(float(mc_inc[j]), 6),
                     "inclusion_observed": round(inc[j] / N, 6), "inclusion_ci95": [round(x, 6) for x in wilson(inc[j], N)],
                     "inclusion_z": round(float(zi), 3), "inclusion_linear_exact": round(float(pi_lin[j]), 6),
                     "inclusion_linear_observed": round(linc[j] / N, 6)})
    with open(os.path.join(ROOT, "data", "c2_by_validator.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    bonf = stats.norm.isf(0.01 / (2 * 2 * n))          # two families of n tests, two-sided, family alpha 0.01
    out = {
        "n_epochs": N, "n_validators": n, "k": k,
        "primary_first_seat": {"x2_scipy": round(float(sc.statistic), 4), "p_scipy": float(sc.pvalue),
                               "x2_by_hand": round(x2_hand, 4), "p_by_hand_chi2_sf": p_hand, "df": n - 1,
                               "pass_p_gt_0.01": bool(sc.pvalue > 0.01)},
        "secondary_inclusion": {"x2": round(x2_inc, 4), "p_mc_null_1000": p_inc, "pass_p_gt_0.01": p_inc > 0.01,
                                "null_x2_median": round(float(np.median(null_inc)), 3)},
        "exact_vs_mc_inclusion_max_abs_diff": float(np.abs(pi - mc_inc).max()),
        "exact_vs_mc_first_seat_max_abs_diff": float(np.abs(p1 - mc_first).max()),
        "exact_inclusion_sum": float(pi.sum()),
        "power_control_linear_hash_draw": {"x2": round(float(lc.statistic), 2), "p": float(lc.pvalue),
                                           "flagged_p_lt_0.01": bool(lc.pvalue < 0.01),
                                           "inclusion_x2": round(x2_inc_lin, 2), "inclusion_p_mc_null": p_inc_lin},
        "calibration_sqrt_histories": {"n": 1000, "false_alarms_at_0.01": fa, "rate": fa / 1000,
                                       "ci95": wilson(fa, 1000)},
        "power_linear_histories": {"n": 1000, "flagged_at_0.01": pw, "rate": pw / 1000, "ci95": wilson(pw, 1000)},
        "power_by_true_beta_primary_test": sens,
        "beta_fit_first_seat_sqrt_draw": beta_fit(first, stake),
        "beta_fit_first_seat_linear_draw": beta_fit(lfirst, stake),
        "max_abs_z_per_validator": round(zmax, 3), "bonferroni_z_threshold": round(float(bonf), 3),
        "validators_flagged_bonferroni": sum(1 for r in rows if max(abs(r["first_seat_z"]), abs(r["inclusion_z"])) > bonf),
        "smallest_vs_largest": {"stake_ratio": round(float(stake.max() / stake.min()), 3),
                                "first_seat_ratio_expected": round(float(w.max() / w.min()), 3),
                                "first_seat_ratio_observed": round(float(first[np.argmax(stake)] / first[np.argmin(stake)]), 3)},
        "numpy_seed": SEED,
    }
    json.dump(out, open(os.path.join(ROOT, "data", "c2_stats.json"), "w"), indent=1)
    print(json.dumps({k2: out[k2] for k2 in ("primary_first_seat", "secondary_inclusion", "power_control_linear_hash_draw",
                                             "calibration_sqrt_histories", "power_linear_histories",
                                             "beta_fit_first_seat_sqrt_draw", "validators_flagged_bonferroni")}, indent=1))


if __name__ == "__main__":
    main()
