"""Part 1: is the jury drawn as documented? Tests on Bradbury's saved selection data.

Three roles are tested separately:
  * committee seats (all five seats of a 5-validator proposal, leader included), epoch by epoch,
    against weighted draws without replacement with weight = stake^beta;
  * leaders, conditional on seats (does a seated validator lead one time in five?);
  * activators (uniform over the active set, as documented).
Appeal committees cannot be tested per validator from saved data (only aggregates were
kept); `appeal_power` says what a per-validator test could detect once the collector's
data are in, and jury.collected runs that test when they are.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.stats import binom, chi2, norm

from .inputs import MIN_STAKE, EpochData, StableWindow
from .sampling import draw_committees, inclusion_probs
from .stats import bh, g_stat, holm, mc_p, pearson, sum_of_binomials_pmf, two_sided_p, wilson

MAIN_EPOCHS = (4, 5, 6, 7, 8, 9, 10)
MAIN_LAG = 1          # weight uses stake after the previous epoch's prime (docs: prime places
                      # stake in the selection structure for the next epoch)
K = 5                 # seats per ordinary proposal


# ----------------------------------------------------------------------------------------
# Building the per-epoch model
# ----------------------------------------------------------------------------------------

@dataclass
class EpochModel:
    epoch: int
    proposals: int
    pool: np.ndarray          # validator row indices that were selectable (incl. partial)
    tested: np.ndarray        # boolean over pool: fully eligible -> enters the tests
    weight: np.ndarray        # selection weight of each pool member (partial ones scaled)
    pi: np.ndarray            # exact inclusion probability per pool member
    seats: np.ndarray         # observed seats per pool member


def eligibility(ed: EpochData, e: int, lag: int):
    """Selectable validators in epoch e and which of them were selectable all epoch.

    Fully eligible: seated at least once, stake >= the 42,000 minimum both in the epoch's own
    snapshot and in the snapshot the weight uses, and no idleness ban starting that epoch.
    Partial (in the pool, not tested): seated, but a ban began that epoch or stake was below
    the minimum in one snapshot (e.g. a validator that served briefly before a ban)."""
    j = ed.epochs.index(e)
    st_w = ed.stake[:, j - lag]
    st_own = ed.stake[:, j]
    seated = ed.seats[:, j] > 0
    ban = np.array([ed.ban_epoch.get(a) == e for a in ed.ids])
    full = seated & (st_w >= MIN_STAKE) & (st_own >= MIN_STAKE) & ~ban
    partial = seated & ~full
    return full, partial, st_w


def build(ed: EpochData, beta: float = 0.5, lag: int = MAIN_LAG, epochs=MAIN_EPOCHS) -> list[EpochModel]:
    out = []
    for e in epochs:
        j = ed.epochs.index(e)
        full, partial, st_w = eligibility(ed, e, lag)
        pool = np.where(full | partial)[0]
        w = np.maximum(st_w[pool], 1.0) ** beta
        tested = full[pool]
        seats = ed.seats[pool, j]
        n = ed.proposals[e]
        # A partial validator was selectable only part of the epoch: scale its weight by the
        # share of the epoch it effectively served (observed / expected-if-full), so that it
        # takes roughly the seats it actually took from everyone else. It is not tested.
        if (~tested).any():
            pi_full = inclusion_probs(w, K)
            for idx in np.where(~tested)[0]:
                f = min(1.0, seats[idx] / max(n * pi_full[idx], 1e-9))
                w[idx] *= max(f, 1e-6)
        pi = inclusion_probs(w, K)
        out.append(EpochModel(e, n, pool, tested, w, pi, seats))
    return out


# ----------------------------------------------------------------------------------------
# Seats
# ----------------------------------------------------------------------------------------

def _aggregate(models: list[EpochModel], V: int, seats_override=None):
    O = np.zeros(V)
    E = np.zeros(V)
    Var = np.zeros(V)
    tested_any = np.zeros(V, bool)
    for t, m in enumerate(models):
        s = m.seats if seats_override is None else seats_override[t]
        sel = m.tested
        idx = m.pool[sel]
        O[idx] += s[sel]
        E[idx] += m.proposals * m.pi[sel]
        Var[idx] += m.proposals * m.pi[sel] * (1 - m.pi[sel])
        tested_any[idx] = True
    return O, E, Var, tested_any


def _cell_stats(models, seats_list):
    G = 0.0
    X = 0.0
    for m, s in zip(models, seats_list):
        sel = m.tested
        e = m.proposals * m.pi[sel]
        G += g_stat(s[sel], e)
        X += pearson(s[sel], e, e * (1 - m.pi[sel]))
    return G, X


def _persistence(models, seats_list, V, split_epoch=7):
    a = [i for i, m in enumerate(models) if m.epoch < split_epoch]
    b = [i for i, m in enumerate(models) if m.epoch >= split_epoch]
    def z(idx):
        O, E, Var, t = _aggregate([models[i] for i in idx], V, [seats_list[i] for i in idx])
        zz = np.full(V, np.nan)
        zz[t] = (O[t] - E[t]) / np.sqrt(Var[t])
        return zz
    za, zb = z(a), z(b)
    ok = ~np.isnan(za) & ~np.isnan(zb)
    return float(np.corrcoef(za[ok], zb[ok])[0, 1]), int(ok.sum())


def simulate_seats(models: list[EpochModel], rng, reps: int):
    """Simulated seat counts under the model: list over reps of list over epochs."""
    sims = [[None] * len(models) for _ in range(reps)]
    for t, m in enumerate(models):
        done = 0
        while done < reps:
            r = min(50, reps - done)
            comm = draw_committees(m.weight, K, r * m.proposals, rng)
            comm = comm.reshape(r, m.proposals * K)
            for q in range(r):
                sims[done + q][t] = np.bincount(comm[q], minlength=len(m.weight))
            done += r
    return sims


def seat_audit(ed: EpochData, rng, reps: int = 2000, beta: float = 0.5, lag: int = MAIN_LAG, epochs=MAIN_EPOCHS):
    models = build(ed, beta, lag, epochs)
    V = len(ed.ids)
    O, E, Var, tested = _aggregate(models, V)
    z = np.where(tested, (O - E) / np.sqrt(np.where(Var > 0, Var, 1)), np.nan)

    # exact per-validator p: O_i is a sum over epochs of Binomial(n_e, pi_ie)
    p_exact = np.full(V, np.nan)
    for i in np.where(tested)[0]:
        ns, ps = [], []
        for m in models:
            loc = np.where((m.pool == i) & m.tested)[0]
            if len(loc):
                ns.append(m.proposals)
                ps.append(m.pi[loc[0]])
        p_exact[i] = two_sided_p(sum_of_binomials_pmf(ns, ps), int(O[i]))
    ti = np.where(tested)[0]
    p_holm = np.full(V, np.nan)
    q_bh = np.full(V, np.nan)
    p_holm[ti] = holm(p_exact[ti])
    q_bh[ti] = bh(p_exact[ti])

    obs_X = float(np.nansum(z ** 2))
    obs_G, obs_Xcell = _cell_stats(models, [m.seats for m in models])
    obs_max = float(np.nanmax(np.abs(z)))
    obs_r, n_r = _persistence(models, [m.seats for m in models], V)

    sims = simulate_seats(models, rng, reps)
    null = {"X_total": [], "G_cells": [], "max_abs_z": [], "persistence_r": []}
    for s in sims:
        o, e, v, t = _aggregate(models, V, s)
        zz = (o[t] - e[t]) / np.sqrt(v[t])
        null["X_total"].append(float((zz ** 2).sum()))
        null["max_abs_z"].append(float(np.abs(zz).max()))
        null["G_cells"].append(_cell_stats(models, s)[0])
        null["persistence_r"].append(_persistence(models, s, V)[0])
    null = {k: np.array(v) for k, v in null.items()}

    n_tested = int(tested.sum())
    z_crit_holm = norm.isf(0.025 / n_tested)
    rel_sd = np.where(tested, np.sqrt(np.where(Var > 0, Var, 1)) / np.where(E > 0, E, 1), np.nan)
    mdb = (z_crit_holm + norm.isf(0.2)) * rel_sd   # relative bias detectable at 80% power

    cells = sum(int(m.tested.sum()) for m in models)
    res = {
        "lag": lag, "beta": beta, "epochs": [m.epoch for m in models],
        "proposals": int(sum(m.proposals for m in models)),
        "seats_tested": int(O[tested].sum()),
        "validators_tested": n_tested, "validator_epoch_cells": cells,
        "partial_cells_in_pool_not_tested": int(sum((~m.tested).sum() for m in models)),
        "X_total": obs_X, "X_total_p_mc": mc_p(obs_X, null["X_total"]),
        "X_total_p_chi2_df": [float(chi2.sf(obs_X, n_tested - 1)), n_tested - 1],
        "G_cells": obs_G, "G_cells_p_mc": mc_p(obs_G, null["G_cells"]),
        "G_cells_p_chi2_df": [float(chi2.sf(obs_G, cells - len(models))), cells - len(models)],
        "max_abs_z": obs_max, "max_abs_z_p_mc": mc_p(obs_max, null["max_abs_z"]),
        "persistence_r": obs_r, "persistence_validators": n_r,
        "persistence_p_mc_two_sided": float(min(1.0, 2 * min(mc_p(obs_r, null["persistence_r"]),
                                                             mc_p(-obs_r, -null["persistence_r"])))),
        "flagged_holm_0.05": int(np.nansum(p_holm < 0.05)),
        "flagged_bh_0.05": int(np.nansum(q_bh < 0.05)),
        "unadjusted_p_below_0.05": int(np.nansum(p_exact < 0.05)),
        "expected_unadjusted_below_0.05": round(0.05 * n_tested, 1),
        "largest_abs_z": float(np.nanmax(np.abs(z))),
        "min_detectable_relative_bias_80pct_power_holm": {
            "median": float(np.nanmedian(mdb)), "min": float(np.nanmin(mdb)), "max": float(np.nanmax(mdb))},
        "bootstrap_reps": reps,
    }
    table = {"O": O, "E": E, "sd": np.sqrt(Var), "z": z, "p_exact": p_exact, "p_holm": p_holm,
             "q_bh": q_bh, "tested": tested, "mdb": mdb,
             "eligible_epochs": np.array([sum(1 for m in models if ((m.pool == i) & m.tested).any())
                                          for i in range(V)])}
    return res, table, models, null


# ----------------------------------------------------------------------------------------
# Exponent profile (which beta do the seats point to?)
# ----------------------------------------------------------------------------------------

def _loglik_from_pi(models_pi, seats, ns):
    ll = 0.0
    for pi, s, n in zip(models_pi, seats, ns):
        ll += binom.logpmf(s, n, pi).sum()
    return ll


def beta_profile(ed: EpochData, betas, lag: int = MAIN_LAG, rng=None, boot_reps: int = 0):
    """Binomial-cell log-likelihood of the seats over a grid of beta (pool and partial
    handling as in `build`, re-derived at each beta). Returns grid table, MLE, LR interval,
    and (optionally) the bootstrap spread of the MLE when the truth is beta = 0.5."""
    base = build(ed, 0.5, lag)
    ns = [m.proposals for m in base]
    tested = [m.tested for m in base]
    pis = {}
    for b in betas:
        ms = build(ed, float(b), lag)
        pis[float(b)] = [m.pi[m.tested] for m in ms]
    obs = [m.seats[m.tested] for m in base]
    ll = np.array([_loglik_from_pi(pis[float(b)], obs, ns) for b in betas])
    k = int(np.argmax(ll))
    cut = ll[k] - chi2.isf(0.05, 1) / 2
    inside = np.array(betas)[ll >= cut]
    out = {"beta_hat": float(betas[k]), "lr95": [float(inside.min()), float(inside.max())],
           "loglik": ll.tolist(), "betas": [float(b) for b in betas]}
    # boundary models for the record
    for name, b in (("equal_weights", 0.0), ("linear_stake", 1.0)):
        ms = build(ed, b, lag)
        out[f"loglik_{name}"] = float(_loglik_from_pi([m.pi[m.tested] for m in ms], obs, ns))
    out["loglik_at_0.5"] = float(_loglik_from_pi(pis[0.5], obs, ns)) if 0.5 in pis else None
    if boot_reps and rng is not None:
        sims = simulate_seats(base, rng, boot_reps)
        hats = []
        for s in sims:
            so = [x[t] for x, t in zip(s, tested)]
            l = [_loglik_from_pi(pis[float(b)], so, ns) for b in betas]
            hats.append(betas[int(np.argmax(l))])
        hats = np.array(hats)
        out["bootstrap_beta_hat_if_truth_0.5"] = {
            "mean": float(hats.mean()), "p2.5": float(np.percentile(hats, 2.5)),
            "p97.5": float(np.percentile(hats, 97.5)), "reps": boot_reps}
    return out


# ----------------------------------------------------------------------------------------
# Leaders (conditional on seats) and activators
# ----------------------------------------------------------------------------------------

def leader_rates_under(stake, beta_committee: float, beta_leader: float | None, rng, reps=400_000):
    """Per-seat chance of leading, by validator, when committees are drawn with weight
    stake^beta_committee and the leader is chosen among the 5 with weight stake^beta_leader
    (None = uniformly)."""
    w = np.asarray(stake, float) ** beta_committee
    if beta_leader is None:
        return np.full(len(w), 0.2)
    wl = np.asarray(stake, float) ** beta_leader
    seat = np.zeros(len(w))
    lead = np.zeros(len(w))
    done = 0
    while done < reps:
        r = min(100_000, reps - done)
        c = draw_committees(w, K, r, rng)
        lw = wl[c]
        prob = lw / lw.sum(axis=1, keepdims=True)
        np.add.at(seat, c.ravel(), 1)
        np.add.at(lead, c.ravel(), prob.ravel())
        done += r
    return lead / seat


def leader_audit(sw: StableWindow, rng):
    S = sw.seats.astype(float)
    L = sw.leaders.astype(float)
    q = L.sum() / S.sum()      # first leaders per tx vs seats per proposal: q is about 1/5
    p_exact = np.array([2 * min(binom.cdf(l, s, q), binom.sf(l - 1, s, q)) for l, s in zip(L, S)])
    p_exact = np.minimum(p_exact, 1.0)
    z = (L - S * q) / np.sqrt(S * q * (1 - q))
    X = float((z ** 2).sum())
    # Monte Carlo calibration of X (binomial given seats)
    null = np.array([float((((rng.binomial(S.astype(int), q) - S * q) ** 2) / (S * q * (1 - q))).sum())
                     for _ in range(20_000)])
    models = {}
    for name, bl in (("uniform_within_committee", None), ("sqrt_stake_within_committee", 0.5),
                     ("linear_stake_within_committee", 1.0)):
        r = leader_rates_under(sw.stake_now, 0.5, bl, rng)
        r = r * (L.sum() / (S * r).sum())           # same total as observed
        models[name] = {"loglik": float(binom.logpmf(L, S.astype(int), r).sum()), "rates": r}
    base = models["uniform_within_committee"]["loglik"]
    # trend: per-seat leader rate against log stake (weighted least squares)
    x = np.log(sw.stake_now)
    rate = L / S
    wts = S / (q * (1 - q))
    xb = (wts * x).sum() / wts.sum()
    slope = float((wts * (x - xb) * (rate - (wts * rate).sum() / wts.sum())).sum() / (wts * (x - xb) ** 2).sum())
    se = float(np.sqrt(1 / (wts * (x - xb) ** 2).sum()))
    r_sqrt = models["sqrt_stake_within_committee"]["rates"]
    slope_sqrt = float((wts * (x - xb) * (r_sqrt - (wts * r_sqrt).sum() / wts.sum())).sum() / (wts * (x - xb) ** 2).sum())
    res = {
        "window": sw.window, "validators": int(len(S)), "seats": int(S.sum()), "first_leaders": int(L.sum()),
        "per_seat_leader_rate": float(q),
        "X": X, "df": int(len(S) - 1), "p_mc": mc_p(X, null), "p_chi2": float(chi2.sf(X, len(S) - 1)),
        "flagged_holm_0.05": int((holm(p_exact) < 0.05).sum()), "flagged_bh_0.05": int((bh(p_exact) < 0.05).sum()),
        "unadjusted_p_below_0.05": int((p_exact < 0.05).sum()),
        "loglik_ratio_vs_uniform": {k: float(v["loglik"] - base) for k, v in models.items()},
        "slope_rate_per_log_stake": slope, "slope_se": se,
        "slope_expected_if_sqrt_within_committee": slope_sqrt,
        "slope_z_vs_sqrt_model": float((slope - slope_sqrt) / se),
        "note": "activator exclusion from leading (docs) leaves the average per-seat rate at exactly 1/5 when "
                "the activator is uniform over the active set; it cannot be seen in aggregate counts",
    }
    table = {"S": S, "L": L, "z": z, "p_exact": p_exact, "p_holm": holm(p_exact), "q_bh": bh(p_exact),
             "rate_sqrt_model": r_sqrt}
    return res, table


def activator_audit(sw: StableWindow, rng, min_stake_present=100_000):
    """Activators: uniform over validators present for the whole window. Presence is
    approximated as in the full-history study (stake >= 100,000 GEN today)."""
    keep = sw.stake_now >= min_stake_present
    A = sw.activators[keep].astype(float)
    E = np.full(len(A), A.sum() / len(A))
    X = float(((A - E) ** 2 / E).sum())
    null = rng.multinomial(int(A.sum()), np.full(len(A), 1 / len(A)), size=20_000)
    nullX = ((null - E) ** 2 / E).sum(axis=1)
    w = np.sqrt(sw.stake_now[keep])
    Es = A.sum() * w / w.sum()
    Xs = float(((A - Es) ** 2 / Es).sum())
    return {"validators": int(keep.sum()), "activations": int(A.sum()), "X_uniform": X,
            "p_uniform_mc": mc_p(X, nullX), "X_sqrt_stake": Xs, "p_sqrt_stake_chi2": float(chi2.sf(Xs, len(A) - 1)),
            "presence_rule": f"stake >= {min_stake_present:,} GEN at epoch 10 (as in full-history)"}


# ----------------------------------------------------------------------------------------
# Appeals: freshness (aggregate) and what a per-validator test could detect
# ----------------------------------------------------------------------------------------

def appeal_power(stake, sizes: dict, rng, reps: int = 2000, alpha: float = 0.05):
    """Power of a per-validator G-test on appeal seats, with Bradbury's appeal counts.

    For each appeal: a first committee of 5 is drawn (sqrt weights), then the appeal
    committee from the validators not yet used. Truth in {sqrt (null), linear, equal}; the
    test compares observed appeal seats with their sqrt-model expectation."""
    stake = np.asarray(stake, float)
    w_sqrt = np.sqrt(stake)
    sizes = {int(k): int(v) for k, v in sizes.items() if int(k) >= 5}
    def one(w_truth):
        cnt = np.zeros(len(stake))
        for n_app, num in sizes.items():
            first = draw_committees(w_sqrt, K, num, rng)
            for f in first:
                ex = np.zeros(len(stake), bool)
                ex[f] = True
                c = draw_committees(w_truth, n_app, 1, rng, exclude_mask=ex)[0]
                cnt[c] += 1
        return cnt
    # expected under sqrt by simulation
    exp = np.mean([one(w_sqrt) for _ in range(400)], axis=0)
    def stat(c):
        return g_stat(c, exp)
    null = np.array([stat(one(w_sqrt)) for _ in range(reps)])
    crit = np.quantile(null, 1 - alpha)
    out = {"appeal_seats_per_run": int(sum(k * v for k, v in sizes.items())), "appeals": sum(sizes.values()),
           "sizes": sizes, "critical_G": float(crit), "reps": reps}
    for name, wt in (("linear_stake", stake), ("equal_weights", np.ones(len(stake)))):
        alt = np.array([stat(one(wt)) for _ in range(reps // 2)])
        out[f"power_if_truth_{name}"] = float((alt > crit).mean())
    # how many appeal seats a validator with average weight expects
    out["mean_expected_seats_per_validator"] = float(exp.mean())
    return out


# ----------------------------------------------------------------------------------------
# Studionet control (equal stakes; Studio's own selection)
# ----------------------------------------------------------------------------------------

def studionet_control(rounds, stakes: dict, rng, reps: int = 20_000):
    ids = sorted(stakes)
    pos = {a: i for i, a in enumerate(ids)}
    first = [r for r in rounds if r["round_index"] == 0 and r["leader"] and len(r["members"]) == 4]
    seats = np.zeros(len(ids))
    leads = np.zeros(len(ids))
    for r in first:
        leads[pos[r["leader"]]] += 1
        seats[pos[r["leader"]]] += 1
        for m in r["members"]:
            seats[pos[m]] += 1
    n = len(first)
    Es = np.full(len(ids), 5 * n / len(ids))
    Vs = n * (5 / len(ids)) * (1 - 5 / len(ids))
    Xs = float(((seats - Es) ** 2 / Vs).sum())
    # null: committees of 5 uniform without replacement
    nullXs = []
    for _ in range(reps // 10):
        c = draw_committees(np.ones(len(ids)), 5, n, rng)
        cnt = np.bincount(c.ravel(), minlength=len(ids))
        nullXs.append(((cnt - Es) ** 2 / Vs).sum())
    El = n / len(ids)
    Xl = float(((leads - El) ** 2 / El).sum())
    nullXl = ((rng.multinomial(n, np.full(len(ids), 1 / len(ids)), size=reps) - El) ** 2 / El).sum(axis=1)
    # conditional leader test
    q = leads.sum() / seats.sum()
    Xc = float(((leads - seats * q) ** 2 / (seats * q * (1 - q))).sum())
    later = [r for r in rounds if r["round_index"] > 0]
    return {"network": "studionet (control; Studio's selection code, all 20 validators stake 100)",
            "first_rounds": n, "validators": len(ids),
            "seats_X": Xs, "seats_p_mc": mc_p(Xs, np.array(nullXs)),
            "leaders_X": Xl, "leaders_p_mc": mc_p(Xl, nullXl),
            "leader_given_seat_X": Xc, "leader_given_seat_p_chi2": float(chi2.sf(Xc, len(ids) - 1)),
            "later_rounds": len(later),
            "min_max_seats": [int(seats.min()), int(seats.max())], "expected_seats": float(Es[0])}
