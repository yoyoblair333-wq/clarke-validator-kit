"""Committee capture under square-root-of-stake selection: model and numbers for README.md.

Model, not observation (except section B, which compares the model with committee
make-up counts published in ../consensus-timing).

Selection rule assumed throughout (inferred from seat frequencies in
../bradbury-consensus and ../stake-economics, not read from contract source):
a committee of n is drawn one validator at a time, without replacement, each draw
proportional to weight = stake**beta among validators not yet drawn (beta = 0.5).
Appeal committees are drawn the same way from validators not yet used for the
transaction. This is "successive sampling" (a Plackett-Luce ranking): the first
5 ranks are the first committee, the next 7 the appeal committee, and so on.

Monte Carlo uses the exponential-race identity: give validator i the key
E_i / w_i with E_i ~ Exp(1); the n smallest keys are a successive weighted sample
without replacement. Exact checks: hypergeometric (equal weights) and a
two-weight-class dynamic programme.

Usage: python3 capture.py            (stdlib + numpy; about two minutes)
Outputs: data/*.csv and data/summary.json
"""
import csv
import json
import math
import os
from math import comb

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(HERE)
OUT = os.path.join(HERE, "data")
os.makedirs(OUT, exist_ok=True)

SEED = 20261203
DRAWS = 200_000          # Monte Carlo draws per point (minimum used anywhere)
DRAWS_BIG = 1_000_000    # used for the headline operator rows
BETA = 0.5
MIN_STAKE = 42_000       # GEN, validator minimum per the staking docs
CHUNK = 50_000
_seed_counter = [0]
SUMMARY = {"seed_base": SEED, "draws_per_point": DRAWS, "draws_headline": DRAWS_BIG,
           "beta": BETA, "min_stake_GEN": MIN_STAKE}


def rng_next():
    """A fresh, reproducible generator per Monte Carlo point: seed = [SEED, index]."""
    _seed_counter[0] += 1
    return np.random.default_rng([SEED, _seed_counter[0]]), _seed_counter[0]


def maj(n):
    return n // 2 + 1


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def write_csv(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote data/{name} ({len(rows)} rows)")


def fmt(x, nd=6):
    if isinstance(x, float):
        if x != 0 and abs(x) < 1e-4:
            return f"{x:.3e}"
        return round(x, nd)
    return x


# ---------------------------------------------------------------- sampling
def ranked_attacker(weights, is_att, sizes, draws, rng):
    """Successive weighted sampling without replacement.

    Returns an int array (draws, len(sizes)): attacker seats in each successive
    committee, where committee j takes the next sizes[j] ranks.
    """
    w = np.asarray(weights, dtype=np.float64)
    att = np.asarray(is_att, dtype=bool)
    M = int(sum(sizes))
    assert M <= len(w), "committees need more validators than exist"
    out = np.empty((draws, len(sizes)), dtype=np.int16)
    done = 0
    while done < draws:
        m = min(CHUNK, draws - done)
        keys = rng.standard_exponential((m, len(w))) / w
        if M < len(w):
            idx = np.argpartition(keys, M - 1, axis=1)[:, :M]
            sub = np.take_along_axis(keys, idx, axis=1)
            order = np.take_along_axis(idx, np.argsort(sub, axis=1), axis=1)
        else:
            order = np.argsort(keys, axis=1)
        a = att[order]
        start = 0
        for j, s in enumerate(sizes):
            out[done:done + m, j] = a[:, start:start + s].sum(axis=1)
            start += s
        done += m
    return out


def summarise_first(seats, n):
    """Majority probability, majority-and-leader probability, seat share for committee 0."""
    s = seats[:, 0].astype(np.float64)
    win = s >= maj(n)
    k = int(win.sum())
    return {"p_majority": k / len(s), "wins": k, "ci": wilson(k, len(s)),
            "p_majority_and_leader": float((win * s / n).mean()),
            "seat_share": float(s.mean() / n)}


# ---------------------------------------------------------------- exact
def hypergeom_tail(N, K, n, m):
    """P(X >= m), X ~ Hypergeometric(population N, K attackers, n drawn)."""
    return sum(comb(K, x) * comb(N - K, n - x) for x in range(m, min(n, K) + 1)) / comb(N, n)


def binom_tail(n, p, m):
    """P(X >= m), X ~ Binomial(n, p); log-space terms so large n does not overflow."""
    lp, lq = math.log(p), math.log1p(-p)
    return sum(math.exp(math.lgamma(n + 1) - math.lgamma(x + 1) - math.lgamma(n - x + 1) + x * lp + (n - x) * lq)
               for x in range(m, n + 1))


def two_class_dist(k, wa, H, wh, n, a0=0, h0=0):
    """Exact distribution of attacker seats among the next n successive weighted
    draws, with k attacker validators of weight wa and H honest of weight wh,
    a0 attackers and h0 honest already removed."""
    dist = {0: 1.0}
    for t in range(n):
        nxt = {}
        for a, p in dist.items():
            ra, rh = k - a0 - a, H - h0 - (t - a)
            tot = ra * wa + rh * wh
            if tot <= 0:
                continue
            pa = ra * wa / tot
            if pa > 0:
                nxt[a + 1] = nxt.get(a + 1, 0.0) + p * pa
            if rh > 0:
                nxt[a] = nxt.get(a, 0.0) + p * (1 - pa)
        dist = nxt
    return dist


def two_class_ladder(k, wa, H, wh, sizes):
    """Exact P(attacker majority in every one of the first j committees), j = 1.."""
    states = {(0, 0): 1.0}   # (attackers used, honest used) -> prob, all rounds so far won
    out = []
    for n in sizes:
        nxt = {}
        for (a0, h0), p in states.items():
            if (k - a0) + (H - h0) < n:
                continue
            for a, q in two_class_dist(k, wa, H, wh, n, a0, h0).items():
                if a >= maj(n):
                    key = (a0 + a, h0 + n - a)
                    nxt[key] = nxt.get(key, 0.0) + p * q
        states = nxt
        out.append(sum(states.values()))
    return out


def chi2_sf(x, df):
    """Upper tail of chi-square (regularised incomplete gamma), stdlib only."""
    a, x2 = df / 2.0, x / 2.0
    if x2 <= 0:
        return 1.0
    if x2 < a + 1:
        term = s = 1.0 / a
        n = a
        while abs(term) > abs(s) * 1e-15:
            n += 1
            term *= x2 / n
            s += term
        return 1.0 - s * math.exp(-x2 + a * math.log(x2) - math.lgamma(a))
    b = x2 + 1 - a
    c = 1e300
    d = 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return h * math.exp(-x2 + a * math.log(x2) - math.lgamma(a))


# ---------------------------------------------------------------- data
vals = json.load(open(os.path.join(R, "bradbury-consensus/data/validators.json")))
vals = [(r[0], float(r[1])) for r in vals if r[1] > 0]          # drop the 0-stake "test"
NAMES = [v[0] for v in vals]
STAKE = np.array([v[1] for v in vals])
IS_LABS = np.array([n.startswith("GenLayer Labs ") for n in NAMES])
TOTAL = float(STAKE.sum())
W = STAKE ** BETA
SUMMARY["bradbury"] = {
    "source": "../bradbury-consensus/data/validators.json (getValidators at epoch 10)",
    "validators_with_stake": len(vals), "total_stake_GEN": TOTAL,
    "mean_stake_GEN": TOTAL / len(vals), "median_stake_GEN": float(np.median(STAKE)),
    "min_stake_GEN": float(STAKE.min()), "max_stake_GEN": float(STAKE.max()),
    "labs_validators": int(IS_LABS.sum()), "labs_stake_share": float(STAKE[IS_LABS].sum() / TOTAL),
    "labs_sqrt_weight_share": float(W[IS_LABS].sum() / W.sum()),
    "weight_per_GEN_existing": float(W.sum() / TOTAL),
    "weight_per_GEN_at_min_stake": MIN_STAKE ** BETA / MIN_STAKE,
}
b = SUMMARY["bradbury"]
b["weight_per_GEN_ratio_min_stake_vs_existing"] = b["weight_per_GEN_at_min_stake"] / b["weight_per_GEN_existing"]
# identity size at which a new identity has the same weight per GEN as the existing set
b["break_even_identity_stake_GEN"] = (TOTAL / W.sum()) ** 2
# stake share at which min-stake identities hold half of all selection weight
b["stake_share_for_half_the_weight_at_min_stake"] = 1 / (1 + b["weight_per_GEN_ratio_min_stake_vs_existing"])
# minimum identity stake that holds the weight-per-GEN advantage of a new identity to a factor g
b["min_stake_for_advantage_factor"] = {str(g): b["break_even_identity_stake_GEN"] / g ** 2 for g in (1.0, 1.25, 1.5, 2.0)}
b["validators_below_min_stake_for_factor"] = {str(g): int((STAKE < b["break_even_identity_stake_GEN"] / g ** 2).sum())
                                              for g in (1.0, 1.25, 1.5, 2.0)}
b["validators_below_break_even"] = int((STAKE < b["break_even_identity_stake_GEN"]).sum())

# ================================================================ A. validation
rows = []
# A0. reproduce four cells of the Sharding FAQ table. The published values match a binomial tail
# counting "at least half of N" (>= N/2), not a strict majority; both are written out.
faq = []
# The FAQ's "0.33" row is reproduced with p = 1/3 (the ethresear.ch thread states p = 0.333333 for the same cell).
for p, N, pub in [(0.4, 50, 0.0978), (1 / 3, 150, 1.83e-5), (0.25, 100, 6.63e-8), (0.2, 50, 2.09e-6)]:
    v = binom_tail(N, p, N // 2)
    rows.append(["binomial_at_least_half_vs_sharding_faq", f"p={p:.4g}", N, "", "", N // 2, fmt(v), pub, "", "", ""])
    rows.append(["binomial_strict_majority(not the FAQ convention)", f"p={p:.4g}", N, "", "", N // 2 + 1,
                 fmt(binom_tail(N, p, N // 2 + 1)), "", "", "", ""])
    faq.append(abs(v - pub) / pub)
SUMMARY["sharding_faq_reproduction_max_relative_error"] = max(faq)
# A1. equal weights: hypergeometric vs two-class DP vs Monte Carlo
for (k, H, n) in [(11, 37, 5), (11, 37, 7), (11, 37, 11), (20, 80, 5), (33, 67, 11)]:
    ex = hypergeom_tail(k + H, k, n, maj(n))
    dp = sum(p for a, p in two_class_dist(k, 1.0, H, 1.0, n).items() if a >= maj(n))
    rng, sid = rng_next()
    s = ranked_attacker([1.0] * (k + H), [True] * k + [False] * H, [n], DRAWS, rng)
    r = summarise_first(s, n)
    rows.append(["equal_weights", f"k={k}", k + H, 1.0, 1.0, maj(n), fmt(ex), fmt(dp),
                 fmt(r["p_majority"]), f"{r['ci'][0]:.6f}-{r['ci'][1]:.6f}", sid])
# A2. two weight classes: DP vs Monte Carlo
for (k, wa, H, wh, n) in [(30, 1.0, 48, 2.0, 5), (30, 1.0, 48, 2.0, 7), (10, 3.0, 40, 1.0, 5), (60, 1.0, 48, 2.16, 11)]:
    dp = sum(p for a, p in two_class_dist(k, wa, H, wh, n).items() if a >= maj(n))
    rng, sid = rng_next()
    s = ranked_attacker([wa] * k + [wh] * H, [True] * k + [False] * H, [n], DRAWS, rng)
    r = summarise_first(s, n)
    rows.append(["two_weight_classes", f"k={k}", k + H, wa, wh, maj(n), "", fmt(dp),
                 fmt(r["p_majority"]), f"{r['ci'][0]:.6f}-{r['ci'][1]:.6f}", sid])
# A3. ladder: DP vs Monte Carlo
k, wa, H, wh, sizes = 40, 1.0, 48, 2.0, [5, 7, 11]
dpl = two_class_ladder(k, wa, H, wh, sizes)
rng, sid = rng_next()
s = ranked_attacker([wa] * k + [wh] * H, [True] * k + [False] * H, sizes, DRAWS, rng)
winall = np.ones(len(s), bool)
for j, n in enumerate(sizes):
    winall &= s[:, j] >= maj(n)
    kk = int(winall.sum())
    ci = wilson(kk, len(s))
    rows.append([f"ladder_through_{n}", f"k={k}", k + H, wa, wh, "all rounds", "", fmt(dpl[j]),
                 fmt(kk / len(s)), f"{ci[0]:.6f}-{ci[1]:.6f}", sid])
write_csv("validation.csv",
          ["check", "attacker", "population_or_N", "attacker_weight", "honest_weight", "seats_needed",
           "exact_closed_form", "exact_dp_or_published", "monte_carlo", "mc_95ci", "seed_index"], rows)
SUMMARY["validation_max_abs_mc_minus_exact"] = max(
    abs(float(r[8]) - float(r[7])) for r in rows if r[8] != "" and r[7] != "")
SUMMARY["validation_mc_points_inside_95ci"] = "%d of %d" % (
    sum(1 for r in rows if r[8] != "" and float(r[9].split("-")[0]) <= float(r[7]) <= float(r[9].split("-")[1])),
    sum(1 for r in rows if r[8] != ""))

# ================================================================ B. model vs observed committee make-up
ep = json.load(open(os.path.join(R, "stake-economics/data/bradbury_epochs.json")))
ct = json.load(open(os.path.join(R, "consensus-timing/data/stats.json")))
obs_tab = ct["epochs_4_to_10_by_outside_validators_in_committee"]
obs = np.array([obs_tab[str(5 - L)]["rounds"] for L in range(6)], dtype=float)   # index = Labs seats
OBS_N = obs.sum()
ord_by_epoch = ct["ordinary_by_epoch"]
epochs = ep["epochs"]
ep_names = [r[0] for r in ep["rows"]]
ep_labs = np.array([n.startswith("GenLayer Labs ") for n in ep_names])


def predicted_labs_dist(beta, lag):
    tot = np.zeros(6)
    wsum = 0.0
    for e in range(4, 11):
        i, il = epochs.index(e), epochs.index(e - lag)
        st = np.array([r[1][il] for r in ep["rows"]], dtype=float)
        active = np.array([r[2][i] > 0 for r in ep["rows"]]) & (st > 0)
        w = st[active] ** beta if beta > 0 else np.ones(int(active.sum()))
        rng, _ = rng_next()
        s = ranked_attacker(w, ep_labs[active], [5], DRAWS, rng)[:, 0]
        d = np.bincount(s, minlength=6) / len(s)
        wt = ord_by_epoch[str(e)]
        tot += wt * d
        wsum += wt
    return tot / wsum


rows = []
models = [("sqrt_stake_lag1", 0.5, 1), ("sqrt_stake_lag0", 0.5, 0), ("linear_stake_lag1", 1.0, 1), ("equal_weights", 0.0, 1)]
fits = {}
for name, beta, lag in models:
    d = predicted_labs_dist(beta, lag)
    E = d * OBS_N
    chi = float(((obs - E) ** 2 / E).sum())
    fits[name] = {"labs_majority_share": float(d[3:].sum()), "chi2_df5": chi, "p": chi2_sf(chi, 5),
                  "dist": [float(x) for x in d]}
for L in range(6):
    rows.append([L, int(obs[L]), fmt(obs[L] / OBS_N)] + [fmt(fits[m[0]]["dist"][L]) for m in models])
rows.append(["labs_majority_3plus", int(obs[3:].sum()), fmt(obs[3:].sum() / OBS_N)]
            + [fmt(fits[m[0]]["labs_majority_share"]) for m in models])
rows.append(["chi2_df5", "", ""] + [fmt(fits[m[0]]["chi2_df5"], 2) for m in models])
rows.append(["p_value", "", ""] + [fmt(fits[m[0]]["p"]) for m in models])
write_csv("labs_committee_makeup_observed_vs_model.csv",
          ["labs_seats_of_5", "observed_rounds", "observed_share"] + ["model_" + m[0] for m in models], rows)
lo, hi = wilson(int(obs[3:].sum()), int(OBS_N))
SUMMARY["observed_labs_makeup"] = {
    "source": "../consensus-timing/data/stats.json, epochs 4-10, 5-seat rounds by number of outside validators",
    "rounds": int(OBS_N), "labs_majority_rounds": int(obs[3:].sum()),
    "labs_majority_share": float(obs[3:].sum() / OBS_N), "labs_majority_ci95": [lo, hi],
    "all_labs_rounds": int(obs[5]), "models": {k: {kk: vv for kk, vv in v.items() if kk != "dist"} for k, v in fits.items()},
    "note": "Model: per epoch e, weights = stake after the prime of epoch e-lag, validators with at least one seat in e; "
            "epochs weighted by ordinary rounds. 200,000 draws per epoch per model.",
}

# ================================================================ C. the largest operator on the current snapshot
LADDER_DOC = [5, 7, 11]                 # sizes the docs give
LADDER_EXT = [5, 7, 11, 13]             # 13 = N + 2 applied to 11 (assumption); 36 seats of 48
rows = []
op = {}
for label, w in [("sqrt_stake", W), ("linear_stake", STAKE), ("equal_weights", np.ones(len(W)))]:
    rng, sid = rng_next()
    s = ranked_attacker(w, IS_LABS, LADDER_EXT, DRAWS_BIG, rng)
    r = summarise_first(s, 5)
    winall = np.ones(len(s), bool)
    cum = []
    for j, n in enumerate(LADDER_EXT):
        winall &= s[:, j] >= maj(n)
        cum.append(int(winall.sum()))
    # second-chance route: lose the 7-seat appeal, then hold a majority and the leader of the 11-seat round
    w5 = s[:, 0] >= 3
    lose7 = s[:, 1] < 4
    second = float((w5 * lose7 * (s[:, 2] >= 6) * s[:, 2] / 11).mean())
    op[label] = {"p_majority_5": r["p_majority"], "ci95": r["ci"], "p_majority_and_leader_5": r["p_majority_and_leader"],
                 "seat_share": r["seat_share"], "p_5_and_7": cum[1] / len(s), "p_5_7_11": cum[2] / len(s),
                 "p_5_7_11_13": cum[3] / len(s), "p_7_given_5": cum[1] / cum[0] if cum[0] else float("nan"),
                 "p_all5": float((s[:, 0] == 5).mean()),
                 "p_win5_lose7_then_majority_and_leader_11": second, "draws": len(s), "seed_index": sid}
    rows.append([label, 11, fmt(float(w[IS_LABS].sum() / w.sum())), fmt(r["seat_share"]), fmt(r["p_majority"]),
                 f"{r['ci'][0]:.5f}-{r['ci'][1]:.5f}", fmt(r["p_majority_and_leader"]), fmt(op[label]["p_all5"]),
                 fmt(cum[1] / len(s)), fmt(op[label]["p_7_given_5"]), fmt(cum[2] / len(s)), fmt(cum[3] / len(s)),
                 fmt(second), len(s), sid])
write_csv("largest_operator.csv",
          ["weighting", "operator_validators", "weight_share", "expected_seat_share", "p_majority_of_5", "ci95",
           "p_majority_and_leader_of_5", "p_all_5_seats", "p_majority_of_5_then_7", "p_7_given_5",
           "p_majority_5_7_11", "p_majority_5_7_11_13", "p_win5_lose7_then_majority_and_leader_of_11",
           "draws", "seed_index"], rows)
SUMMARY["largest_operator"] = op
# model check on marginal seat share: stable-window seats from ../full-history
fh = json.load(open(os.path.join(R, "full-history/data/bradbury_stable.json")))
ls = sum(r[2] for r in fh["rows"] if r[0].startswith("GenLayer Labs "))
ts = sum(r[2] for r in fh["rows"])
SUMMARY["largest_operator"]["observed_seat_share_stable_window"] = {"labs_seats": ls, "all_seats": ts, "share": ls / ts}

# ================================================================ D/E. an entrant with stake share f split into k validators
rows = []
ent = {}
exact3 = []   # of the committees the max-split entrant wins, how many it wins with exactly 3 seats (a 3-2 result at most)
for f in (0.05, 0.10, 0.20, 0.33, 0.50):
    A = f / (1 - f) * TOTAL
    kmax = int(A // MIN_STAKE)
    ks = sorted(set([1, 2, 3, 5, 10, 20, 40, kmax]))
    for k in ks:
        if k > kmax:
            continue
        per = A / k
        wts = np.concatenate([np.full(k, per ** BETA), W])
        att = np.array([True] * k + [False] * len(W))
        wshare = k * per ** BETA / (k * per ** BETA + W.sum())
        rng, sid = rng_next()
        s = ranked_attacker(wts, att, [5, 7], DRAWS, rng)
        r = summarise_first(s, 5)
        both = int(((s[:, 0] >= 3) & (s[:, 1] >= 4)).sum())
        rng2, sid2 = rng_next()
        sl = ranked_attacker(np.concatenate([np.full(k, per), STAKE]), att, [5], DRAWS, rng2)
        rl = summarise_first(sl, 5)
        rows.append([f, round(A), k, "yes" if k == kmax else "", round(per), fmt(math.sqrt(k)), fmt(wshare),
                     fmt(r["seat_share"]), fmt(r["seat_share"] / f), fmt(r["p_majority"]),
                     f"{r['ci'][0]:.6f}-{r['ci'][1]:.6f}", fmt(r["p_majority_and_leader"]), fmt(both / DRAWS),
                     fmt(rl["seat_share"]), fmt(rl["p_majority"]), DRAWS, f"{sid};{sid2}"])
        if k == kmax:
            c5 = np.bincount(s[:, 0], minlength=6)
            exact3.append([f, k, int(c5[3]), int(c5[4]), int(c5[5]), int(c5[3:].sum()),
                           fmt(float(c5[3] / c5[3:].sum())), DRAWS, sid])
            ent[f"{f:.2f}"] = {"attacker_stake_GEN": A, "k_max": kmax, "weight_share": wshare,
                               "share_of_majorities_with_exactly_3_seats": float(c5[3] / c5[3:].sum()),
                               "seat_share": r["seat_share"], "p_majority_5": r["p_majority"], "ci95": r["ci"],
                               "p_majority_and_leader_5": r["p_majority_and_leader"], "p_5_and_7": both / DRAWS,
                               "linear_p_majority_5": rl["p_majority"], "linear_seat_share": rl["seat_share"]}
        if k == 3:
            ent.setdefault("k3", {})[f"{f:.2f}"] = {"p_majority_5": r["p_majority"], "seat_share": r["seat_share"]}
        if k == 10:
            ent.setdefault("k10", {})[f"{f:.2f}"] = {"p_majority_5": r["p_majority"], "seat_share": r["seat_share"]}
write_csv("entrant_capture_bradbury.csv",
          ["stake_share_f", "attacker_stake_GEN", "validators_k", "is_max_split_at_42000", "stake_per_validator_GEN",
           "raw_weight_gain_sqrt_k", "sqrt_weight_share", "expected_seat_share", "seat_share_over_stake_share",
           "p_majority_of_5", "ci95", "p_majority_and_leader_of_5", "p_majority_of_5_then_7",
           "linear_weighting_seat_share", "linear_weighting_p_majority_of_5", "draws", "seed_indices"], rows)
SUMMARY["entrant"] = ent
write_csv("majority_seat_counts_max_split.csv",
          ["stake_share_f", "validators_k_max_split", "draws_with_3_seats", "draws_with_4_seats", "draws_with_5_seats",
           "draws_with_majority", "share_of_majorities_with_exactly_3_seats", "draws", "seed_index"], exact3)

# ================================================================ H. cost curve: k validators at the 42,000 GEN minimum
rows = []
curve = []
ks = list(range(3, 31)) + list(range(32, 61, 2)) + list(range(65, 201, 5))
for k in ks:
    A = k * MIN_STAKE
    wts = np.concatenate([np.full(k, MIN_STAKE ** BETA), W])
    att = np.array([True] * k + [False] * len(W))
    rng, sid = rng_next()
    s = ranked_attacker(wts, att, [5, 7], DRAWS, rng)
    r = summarise_first(s, 5)
    both = int(((s[:, 0] >= 3) & (s[:, 1] >= 4)).sum()) if k >= 7 else 0
    rec = {"k": k, "stake": A, "f": A / (A + TOTAL), "wshare": k * MIN_STAKE ** BETA / (k * MIN_STAKE ** BETA + W.sum()),
           "seat": r["seat_share"], "p5": r["p_majority"], "p5l": r["p_majority_and_leader"], "p57": both / DRAWS}
    curve.append(rec)
    rows.append([k, A, fmt(rec["f"]), fmt(rec["wshare"]), fmt(rec["seat"]), fmt(rec["p5"]),
                 f"{r['ci'][0]:.6f}-{r['ci'][1]:.6f}", fmt(rec["p5l"]), fmt(rec["p57"]), DRAWS, sid])
write_csv("cost_curve_min_stake_identities.csv",
          ["validators_k", "attacker_stake_GEN", "stake_share_f", "sqrt_weight_share", "expected_seat_share",
           "p_majority_of_5", "ci95", "p_majority_and_leader_of_5", "p_majority_of_5_then_7", "draws", "seed_index"], rows)

st = json.load(open(os.path.join(R, "bradbury-consensus/data/stats.json")))
from datetime import datetime
t0, t1 = [datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ") for x in st["window_utc"]]
TX_PER_DAY = st["genlayer_txs"] / ((t1 - t0).total_seconds() / 86400)
SUMMARY["traffic"] = {"source": "../bradbury-consensus/data/stats.json: 238 transactions in the window_utc span",
                      "tx_per_day": TX_PER_DAY, "hours": (t1 - t0).total_seconds() / 3600}
rows = []
cost = {}
for crit, key in [("majority of 5", "p5"), ("majority of 5 and the leader", "p5l"), ("majority of 5, then of the 7-seat appeal", "p57")]:
    for target in (0.01, 0.10, 0.50):
        hit = next((c for c in curve if c[key] >= target), None)
        if hit is None:
            rows.append([crit, target, "not reached by k=200", "", "", "", "", "", ""])
            continue
        rows.append([crit, target, hit["k"], hit["stake"], fmt(hit["f"]), fmt(hit["wshare"]), fmt(hit[key]),
                     fmt(1 / hit[key], 1), fmt(1 / hit[key] / TX_PER_DAY, 3)])
        cost[f"{key}_{target}"] = {"k": hit["k"], "stake_GEN": hit["stake"], "stake_share": hit["f"], "p": hit[key],
                                   "tx_for_one_expected_capture": 1 / hit[key],
                                   "days_at_bradbury_rate": 1 / hit[key] / TX_PER_DAY}
write_csv("cost_thresholds.csv",
          ["criterion", "target_probability", "validators_k_at_42000", "attacker_stake_GEN", "stake_share_f",
           "sqrt_weight_share", "probability_at_k", "transactions_for_one_expected_capture",
           "days_at_bradbury_tx_rate"], rows)
SUMMARY["cost"] = cost
c3 = curve[0]
SUMMARY["cost"]["minimum_three_identities"] = {"stake_GEN": c3["stake"], "stake_share": c3["f"], "p5": c3["p5"],
                                               "tx_for_one_expected_capture": (1 / c3["p5"]) if c3["p5"] else None}
# expected captures per day at stake shares of interest (max split)
rows = []
for f in ("0.05", "0.10", "0.20", "0.33", "0.50"):
    e = ent[f]
    rows.append([f, round(e["attacker_stake_GEN"]), e["k_max"], fmt(e["p_majority_5"]), fmt(e["p_majority_and_leader_5"]),
                 fmt(e["p_5_and_7"]), fmt(TX_PER_DAY * e["p_majority_5"], 2), fmt(TX_PER_DAY * e["p_majority_and_leader_5"], 2),
                 fmt(1 / e["p_majority_5"], 1) if e["p_majority_5"] else "", fmt(e["linear_p_majority_5"])])
    e["captured_committees_per_day"] = TX_PER_DAY * e["p_majority_5"]
    e["tx_for_one_expected_capture"] = 1 / e["p_majority_5"] if e["p_majority_5"] else None
write_csv("expected_captures_per_day.csv",
          ["stake_share_f", "attacker_stake_GEN", "validators_k_max_split", "p_majority_of_5",
           "p_majority_and_leader_of_5", "p_majority_of_5_then_7", "expected_majority_committees_per_day",
           "expected_majority_and_leader_per_day", "transactions_per_expected_capture",
           "linear_weighting_p_majority_of_5"], rows)

# ================================================================ F. appeal ladder
# Sizes 5, 7, 11 are in the docs. 13 = N+2 applied to 11 and 23 = 2N+1 applied to 11 are ASSUMPTIONS.
rows = []
lad = {}
ladders = {"documented_5_7_11": [5, 7, 11], "assumed_N_plus_2_then_double_5_7_11_13_23": [5, 7, 11, 13, 23],
           "assumed_plus_two_each_5_7_9_11_13": [5, 7, 9, 11, 13]}
cases = [("labs_11_existing", W, IS_LABS, None)]
for f in (0.10, 0.20, 0.33, 0.50):
    A = f / (1 - f) * TOTAL
    k = int(A // MIN_STAKE)
    cases.append((f"entrant_f={f:.2f}_k={k}", np.concatenate([np.full(k, (A / k) ** BETA), W]),
                  np.array([True] * k + [False] * len(W)), f))
for lname, sizes in ladders.items():
    for cname, w, att, f in cases:
        if sum(sizes) > len(w):
            rows.append([lname, cname, len(w), int(att.sum()), "", "", "", "", "pool too small: needs %d validators, has %d" % (sum(sizes), len(w)), "", ""])
            continue
        rng, sid = rng_next()
        s = ranked_attacker(w, att, sizes, DRAWS, rng)
        winall = np.ones(len(s), bool)
        prev = len(s)
        for j, n in enumerate(sizes):
            winall &= s[:, j] >= maj(n)
            kk = int(winall.sum())
            ci = wilson(kk, len(s))
            rows.append([lname, cname, len(w), int(att.sum()), j + 1, n, maj(n), sum(sizes[:j + 1]),
                         fmt(kk / len(s)), f"{ci[0]:.6f}-{ci[1]:.6f}", fmt(kk / prev) if prev else "", ])
            lad.setdefault(lname, {}).setdefault(cname, []).append(kk / len(s))
            prev = kk
write_csv("appeal_ladder.csv",
          ["ladder", "case", "validators_in_pool", "attacker_validators", "round", "committee_size", "seats_needed",
           "validators_used_so_far", "p_attacker_majority_in_every_round_so_far", "ci95", "conditional_on_previous"], rows)
SUMMARY["ladder"] = lad
SUMMARY["ladder_note"] = "5, 7 and 11 are documented sizes; 9, 13 and 23 are assumptions. 200,000 draws per case."

# stake needed to get through the documented ladder (two-class exact, honest = 48 at Bradbury mean weight)
# kept simple: use the Monte Carlo cost curve for 5 then 7, already in cost_thresholds.csv.

# ================================================================ G. committee size needed
rows = []
size_need = {}
ratio = b["weight_per_GEN_ratio_min_stake_vs_existing"]         # weight-per-GEN advantage of min-stake identities
targets = (1e-2, 1e-3, 1e-6)
for f in (0.10, 0.20, 0.33):
    p_split = f * ratio / (f * ratio + (1 - f))
    for label, p in [("no_splitting_gain(seat share = stake share)", f), ("split_to_42000_GEN(Bradbury ratio)", p_split)]:
        need = []
        for t in targets:
            n = 1
            while n < 4001 and binom_tail(n, p, maj(n)) > t:
                n += 2
            need.append(n if n < 4001 else "more than 3999")
        rows.append(["binomial_large_pool", f, label, fmt(p), fmt(binom_tail(5, p, 3)), fmt(binom_tail(7, p, 4)),
                     fmt(binom_tail(11, p, 6)), fmt(binom_tail(23, p, 12))] + need)
        size_need[f"{f:.2f}|{label.split('(')[0]}"] = {"seat_prob": p, "p5": binom_tail(5, p, 3), "p7": binom_tail(7, p, 4),
                                                       "p11": binom_tail(11, p, 6), "p23": binom_tail(23, p, 12),
                                                       "n_for_1e-2": need[0], "n_for_1e-3": need[1], "n_for_1e-6": need[2]}
write_csv("committee_size_needed.csv",
          ["model", "stake_share_f", "attacker_strategy", "per_seat_probability", "p_majority_n5", "p_majority_n7",
           "p_majority_n11", "p_majority_n23", "min_odd_n_for_1e-2", "min_odd_n_for_1e-3", "min_odd_n_for_1e-6"], rows)
SUMMARY["committee_size"] = size_need
# finite pool: 48 honest validators at the Bradbury mean weight, attacker split to the minimum (two-class exact)
rows = []
wh = float(W.mean())
fin = {}
for f in (0.10, 0.20, 0.33):
    A = f / (1 - f) * TOTAL
    k = int(A // MIN_STAKE)
    for n in (5, 7, 11, 15, 21, 31, 41):
        if n > k + len(W):
            continue
        p = sum(q for a, q in two_class_dist(k, MIN_STAKE ** BETA, len(W), wh, n).items() if a >= maj(n))
        rows.append([f, k, len(W), n, maj(n), fmt(p)])
        fin[f"{f:.2f}|{n}"] = p
write_csv("committee_size_finite_pool_exact.csv",
          ["stake_share_f", "attacker_validators_at_42000", "honest_validators_at_mean_weight", "committee_size",
           "seats_needed", "p_attacker_majority_exact"], rows)
SUMMARY["committee_size_finite_pool"] = fin

# ================================================================ I. per-operator seat cap
# If no operator may hold a majority, the single-operator capture probability is 0 by construction.
# What a cap costs the operator in seats: expected seats lost when seats above the cap are redrawn.
rng, sid = rng_next()
s = ranked_attacker(W, IS_LABS, [5], DRAWS_BIG, rng)[:, 0]
cap_rows = []
for cap in (1, 2):
    lost = float(np.clip(s - cap, 0, None).mean())
    cap_rows.append([cap, fmt(float((s > cap).mean())), fmt(float(s.mean())), fmt(lost), fmt(lost / float(s.mean())), len(s), sid])
write_csv("operator_cap.csv",
          ["max_seats_per_operator_in_5", "share_of_committees_affected", "operator_mean_seats_uncapped",
           "mean_seats_removed_by_cap", "share_of_operator_seats_removed", "draws", "seed_index"], cap_rows)
SUMMARY["operator_cap"] = {str(r[0]): {"affected": r[1], "seats_removed_share": r[4]} for r in cap_rows}

# ================================================================ J. honest validators that agree anyway (sensitivity)
# q = chance an honest validator votes with a wrong leader result. q is NOT measured for hostile results;
# 0.058 is the agree-against-the-committee rate reported in ../speed-vs-dissent for the retired deployment.
rows = []
hon = {}
for cname, w, att in [("labs_11_existing", W, IS_LABS)] + [(c[0], c[1], c[2]) for c in cases[1:3]]:
    rng, sid = rng_next()
    s = ranked_attacker(w, att, [5], DRAWS, rng)[:, 0].astype(int)
    for q in (0.0, 0.058, 0.20):
        rng2 = np.random.default_rng([SEED, 900000 + sid, int(q * 1000)])
        extra = rng2.binomial(5 - s, q)
        # the attacker must hold the leader seat to propose the wrong result
        p = float((((s + extra) >= 3) * (s / 5)).mean())
        rows.append([cname, q, fmt(p), DRAWS, sid])
        hon[f"{cname}|{q}"] = p
write_csv("honest_agreement_sensitivity.csv",
          ["case", "q_honest_validator_agrees_with_wrong_result", "p_attacker_leads_and_result_gets_3_of_5", "draws", "seed_index"], rows)
SUMMARY["honest_agreement_sensitivity"] = hon

# ================================================================ K. make-up test at other exponents
# Run last so that the seed indices of every earlier point are unchanged. Same scheme, same active set and
# lag as section B; only the exponent differs. beta = 0.5 is repeated here with fresh seeds as a second run.
rows = []
expo = {}
for beta in (0.4, 0.5, 0.6):
    d = predicted_labs_dist(beta, 1)
    E = d * OBS_N
    chi = float(((obs - E) ** 2 / E).sum())
    pm = float(d[3:].sum())
    z = float((obs[3:].sum() / OBS_N - pm) / math.sqrt(pm * (1 - pm) / OBS_N))
    expo[str(beta)] = {"labs_majority_share": pm, "chi2_df5": chi, "p_df5": chi2_sf(chi, 5), "p_df4": chi2_sf(chi, 4),
                       "z_on_3plus_cell": z}
    rows.append([beta, 1, fmt(pm), fmt(chi, 2), fmt(chi2_sf(chi, 5)), fmt(chi2_sf(chi, 4)), fmt(z, 2)])
write_csv("makeup_exponent_sensitivity.csv",
          ["exponent_beta", "stake_lag_epochs", "model_labs_majority_share", "chi2_df5", "p_value_df5", "p_value_df4",
           "z_observed_minus_model_on_3plus_cell"], rows)
SUMMARY["makeup_exponent_sensitivity"] = expo
# the headline fit (section B) with one degree of freedom removed, and its one-cell z statistic
hf = fits["sqrt_stake_lag1"]
SUMMARY["observed_labs_makeup"]["sqrt_stake_lag1_p_df4"] = chi2_sf(hf["chi2_df5"], 4)
SUMMARY["observed_labs_makeup"]["sqrt_stake_lag0_p_df4"] = chi2_sf(fits["sqrt_stake_lag0"]["chi2_df5"], 4)
SUMMARY["observed_labs_makeup"]["sqrt_stake_lag1_z_on_3plus_cell"] = float(
    (obs[3:].sum() / OBS_N - hf["labs_majority_share"]) / math.sqrt(hf["labs_majority_share"] * (1 - hf["labs_majority_share"]) / OBS_N))
SUMMARY["observed_labs_makeup"]["ordinary_rounds_epochs_4_to_10"] = int(sum(ord_by_epoch[str(e)] for e in range(4, 11)))
# like-for-like figures quoted in the README
SUMMARY["readme_extras"] = {
    "binomial_strict_majority_50_seats_p0.2": binom_tail(50, 0.2, 26),
    "foundation_stake_GEN": float(STAKE[NAMES.index("GenLayer Foundation")]),
    "foundation_stake_share": float(STAKE[NAMES.index("GenLayer Foundation")] / TOTAL),
    "two_class_p5_10pct": fin["0.10|5"], "two_class_p7_10pct": fin["0.10|7"], "two_class_p7_20pct": fin["0.20|7"],
    "appeal_factor_20pct": ent["0.20"]["p_5_and_7"] / ent["0.20"]["p_majority_5"],
    "appeal_factor_33pct": ent["0.33"]["p_5_and_7"] / ent["0.33"]["p_majority_5"],
    "appeal_factor_10pct": ent["0.10"]["p_5_and_7"] / ent["0.10"]["p_majority_5"],
}

SUMMARY["monte_carlo_points"] = _seed_counter[0]
json.dump(SUMMARY, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
print("wrote data/summary.json;", _seed_counter[0], "Monte Carlo points")
