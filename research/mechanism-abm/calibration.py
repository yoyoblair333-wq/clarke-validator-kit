"""Calibration inputs (read from earlier studies in this repository) and the
validation checks that the simulator must pass before it is used for
counterfactuals. Nothing here reads the chain."""
from __future__ import annotations

import json
import os

import numpy as np

from abm import Model, Params, HONEST, LAZY, gumbel_committees

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(HERE)  # research/


def load(rel):
    with open(os.path.join(R, rel)) as f:
        return json.load(f)


def gini(x):
    x = np.sort(np.asarray(x, float))
    n = x.size
    if n == 0 or x.sum() == 0:
        return 0.0
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()))


# ---------------------------------------------------------------- population
def bradbury_population():
    """48 Bradbury validators: stake after the epoch-10 prime (stake-economics),
    per-validator timeout rate (validator-reliability; network 1.1% if untabled)."""
    ep = load("stake-economics/data/bradbury_epochs.json")
    rel = load("validator-reliability/data/bradbury.json")
    net = rel["network_timeout_rate_pct"] / 100
    tmap = {r[0]: r[3] / 100 for r in rel["rows"]}
    names = [r[0] for r in ep["rows"]]
    stake = np.array([r[1][-1] for r in ep["rows"]], float)
    timeout = np.array([tmap.get(n, net) for n in names])
    labs = np.array([n.startswith("GenLayer Labs ") for n in names])
    return dict(names=names, stake=stake, timeout=timeout, labs=labs, cartel=np.zeros(stake.size, bool))


def add_cartel(pop, share, min_stake=42_000.0):
    """Entrant with `share` of total stake after joining, split into the
    largest number of validators at or above the minimum (committee-capture)."""
    if share <= 0:
        return dict(pop, cartel=np.zeros(pop["stake"].size, bool), cartel_k=0, cartel_stake=0.0)
    S = pop["stake"].sum()
    A = share / (1 - share) * S
    k = max(1, int(A // min_stake))
    st = np.concatenate([pop["stake"], np.full(k, A / k)])
    to = np.concatenate([pop["timeout"], np.full(k, 0.0)])
    cartel = np.concatenate([np.zeros(pop["stake"].size, bool), np.ones(k, bool)])
    labs = np.concatenate([pop["labs"], np.zeros(k, bool)])
    names = pop["names"] + [f"cartel-{i}" for i in range(k)]
    return dict(names=names, stake=st, timeout=to, labs=labs, cartel=cartel, cartel_k=k, cartel_stake=A)


# ---------------------------------------------------------------- validation 1: selection
def validate_selection(rng, draws=200_000):
    ep = load("stake-economics/data/bradbury_epochs.json")
    ct = load("consensus-timing/data/stats.json")
    obs_tab = ct["epochs_4_to_10_by_outside_validators_in_committee"]
    obs = np.array([obs_tab[str(5 - L)]["rounds"] for L in range(6)], float)
    ordw = ct["ordinary_by_epoch"]
    epochs = ep["epochs"]
    labs = np.array([r[0].startswith("GenLayer Labs ") for r in ep["rows"]])
    tot = np.zeros(6)
    wsum = 0.0
    for e in range(4, 11):
        i, il = epochs.index(e), epochs.index(e - 1)
        st = np.array([r[1][il] for r in ep["rows"]], float)
        active = np.array([r[2][i] > 0 for r in ep["rows"]]) & (st > 0)
        w = np.sqrt(st[active])
        m = gumbel_committees(rng, w, np.ones(w.size, bool), draws // 7, 5)
        s = labs[active][m].sum(1)
        d = np.bincount(s, minlength=6) / s.size
        tot += ordw[str(e)] * d
        wsum += ordw[str(e)]
    pred = tot / wsum
    n = obs.sum()
    chi2 = float(((obs - n * pred) ** 2 / (n * pred)).sum())
    from scipy.stats import chi2 as C
    return dict(observed=obs.tolist(), predicted_share=pred.tolist(), observed_share=(obs / n).tolist(),
                chi2=chi2, df=5, p=float(C.sf(chi2, 5)),
                labs_majority_observed=float(obs[3:].sum() / n), labs_majority_model=float(pred[3:].sum()))


# ---------------------------------------------------------------- validation 2: rewards
def validate_rewards():
    """Apply flat + sqrt(stake two epochs earlier) to the earners of epochs 5-10,
    then run the same rule forward from the epoch-4 stakes with compounding."""
    ep = load("stake-economics/data/bradbury_epochs.json")
    ineq = {}
    import csv
    with open(os.path.join(R, "validator-earnings/data/inequality_by_epoch.csv")) as f:
        for row in csv.DictReader(f):
            ineq[int(row["epoch"])] = row
    rew = {}
    with open(os.path.join(R, "validator-earnings/data/rewards_by_validator_epoch.csv")) as f:
        for row in csv.DictReader(f):
            rew[(row["validator"], int(row["epoch"]))] = float(row["reward_gen"])
    stake_pool = load("stake-economics/data/stats.json")["bradbury"]["validator_reward_pool_per_epoch"]
    epochs = ep["epochs"]
    names = [r[0] for r in ep["rows"]]
    S = np.array([r[1] for r in ep["rows"]], float)  # (48, 8) stake after prime of epochs 3..10
    flat = 1 / 6
    out = []
    # static: rule on observed lagged stakes, earners as observed
    sim = S[:, epochs.index(4)].copy()
    hist = {3: S[:, 0].copy(), 4: S[:, 1].copy()}
    for e in range(5, 11):
        earners = np.array([rew.get((n, e), 0) > 0 for n in names])
        lag = S[:, epochs.index(e - 2)]
        pool = stake_pool[str(e)]
        w = np.sqrt(lag[earners])
        pred = np.zeros(len(names))
        pred[earners] = pool * flat / earners.sum() + pool * (1 - flat) * w / w.sum()
        obs = np.array([rew.get((n, e), 0) for n in names])
        err = np.abs(pred[earners] - obs[earners]) / obs[earners]
        # forward: compounding with the simulator's own stakes; new joiners enter at their first stake
        prev = S[:, epochs.index(e - 1)]
        first = (hist[e - 1] == 0) & (prev > 0)
        cur = hist[e - 1].copy()
        cur[first] = prev[first]
        lagsim = hist[e - 2].copy()
        lagsim[(lagsim == 0) & (S[:, epochs.index(e - 2)] > 0)] = S[(lagsim == 0) & (S[:, epochs.index(e - 2)] > 0), epochs.index(e - 2)]
        ws = np.sqrt(lagsim[earners])
        fr = np.zeros(len(names))
        fr[earners] = pool * flat / earners.sum() + pool * (1 - flat) * ws / ws.sum()
        hist[e] = cur + fr
        out.append(dict(epoch=e, earners=int(earners.sum()),
                        gini_observed=float(ineq[e]["gini_earners"]),
                        gini_rule_on_observed_stakes=gini(pred[earners]),
                        gini_forward_sim=gini(fr[earners]),
                        max_rel_error_rule=float(err.max()),
                        median_rel_error_rule=float(np.median(err))))
    stake_gini_obs = float(ineq[10]["gini_stake_all_registered"])
    stake_gini_sim = gini(hist[10][hist[10] > 0])
    return dict(by_epoch=out, stake_gini_epoch10_observed=stake_gini_obs,
                stake_gini_epoch10_forward_sim=stake_gini_sim)


# ---------------------------------------------------------------- validation 3: votes, timeouts, appeals
def validate_votes(seeds=20, epochs=8):
    """All-honest Bradbury population. Compares split counts (fitted, so
    in-sample), timeout rate, minority share of disagree votes, appeals and
    overturns per 4,988 transactions."""
    vi = load("vote-independence/data/stats.json")["bradbury"]
    va = load("validator-accuracy/data/summary.json")["deployments"]["bradbury"]
    obs_split = np.array(va["complete_split_counts_0_to_5_disagree"], float)
    pop = bradbury_population()
    split = np.zeros(6)
    appeals = overturns = tx = 0
    for s in range(seeds):
        rng = np.random.default_rng([20261203, 7000 + s])
        m = Model(pop["stake"], np.full(48, HONEST), pop["timeout"], Params(), rng)
        for _ in range(epochs):
            led, st = m.run_epoch()
            split += st["split_counts"]
            appeals += st["appeals"]
            overturns += st["overturns"]
            tx += st["tx"]
    share = split / split.sum()
    k = np.arange(6)
    dis_votes = (split * k).sum()
    minority = (split[1] * 1 + split[2] * 2) / dis_votes
    obs_min = (obs_split[1] + 2 * obs_split[2]) / (obs_split * k).sum()
    scale = 4988 / tx
    return dict(split_model_share=share.tolist(), split_observed_share=(obs_split / obs_split.sum()).tolist(),
                unanimous_agree_model=float(share[0]), unanimous_agree_observed=float(va["unanimous_agree_share"]),
                minority_share_of_disagree_model=float(minority),
                minority_share_of_disagree_observed_complete_rounds=float(obs_min),
                minority_share_of_disagree_observed_all_five_seat=102 / 241,
                appeals_per_4988_model=appeals * scale, appeals_per_4988_observed=33,
                overturns_per_4988_model=overturns * scale, overturns_observed=0,
                timeout_rate_observed=vi["timeout"]["rate"], tx_simulated=int(tx))


def validate_committee_capture(rng, draws=400_000):
    """Cross-check against committee-capture: Labs group 17.4% majority of 5 on
    the epoch-10 table; entrant with 10% split in 24 validators 5.3%."""
    pop = bradbury_population()
    w = np.sqrt(pop["stake"])
    m = gumbel_committees(rng, w, np.ones(48, bool), draws, 5)
    labs_maj = float((pop["labs"][m].sum(1) >= 3).mean())
    c = add_cartel(pop, 0.10)
    w2 = np.sqrt(c["stake"])
    m2 = gumbel_committees(rng, w2, np.ones(w2.size, bool), draws, 5)
    ent_maj = float((c["cartel"][m2].sum(1) >= 3).mean())
    return dict(labs_majority_model=labs_maj, labs_majority_committee_capture=0.174,
                entrant10_k=int(c["cartel_k"]), entrant10_majority_model=ent_maj,
                entrant10_majority_committee_capture=0.053)
