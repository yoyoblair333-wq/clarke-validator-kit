"""Run every analysis from saved data and write data/*.csv and data/summary.json.

    python3 -m jury.run            (about 4 minutes on a laptop; no network)
    python3 -m jury.run --quick    (smaller Monte Carlo, for a fast check)
"""
from __future__ import annotations

import csv
import json
import sys
import time

import numpy as np

from . import collected, corrupt, fairness
from .stats import g_stat
from .inputs import (ALPHA_ONCHAIN, BETA_ONCHAIN, HERE, MIN_STAKE, SRC, appeal_aggregates, epoch_data, registry,
                     rel, stable_window, stake_snapshot, studionet_rounds)

SEED = 20261204
DATA = HERE / "data"


def _w(name, header, rows):
    with open(DATA / name, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(header)
        for r in rows:
            wr.writerow([f"{x:.6g}" if isinstance(x, (float, np.floating)) else x for x in r])


def main(quick: bool = False):
    t0 = time.time()
    DATA.mkdir(exist_ok=True)
    reps = 400 if quick else 4000
    mc = 100_000 if quick else 1_000_000
    rng = np.random.default_rng(SEED)
    reg = registry()
    ed = epoch_data(reg)
    sw = stable_window(reg)
    summary = {"seed": SEED, "quick": quick,
               "sources": {k: rel(v) for k, v in SRC.items()},
               "parameters": {"alpha_onchain": ALPHA_ONCHAIN, "beta_onchain": BETA_ONCHAIN, "min_stake": MIN_STAKE,
                              "lag_epochs": fairness.MAIN_LAG}}

    # ---------------- Part 1: seats -------------------------------------------------
    seat, tab, models, _null = fairness.seat_audit(ed, rng, reps=reps)
    summary["seats"] = seat
    order = np.argsort(-np.nan_to_num(tab["E"]))
    _w("seat_fit_by_validator.csv",
       ["validator", "epochs_tested", "observed_seats", "expected_seats", "sd", "z", "p_exact_two_sided",
        "p_holm", "q_bh", "min_detectable_relative_bias_80pct"],
       [[ed.ids[i], int(tab["eligible_epochs"][i]), int(tab["O"][i]), tab["E"][i], tab["sd"][i], tab["z"][i],
         tab["p_exact"][i], tab["p_holm"][i], tab["q_bh"][i], tab["mdb"][i]]
        for i in order if tab["tested"][i]])
    ep_rows = []
    for m in models:
        s = m.tested
        e = m.proposals * m.pi[s]
        ep_rows.append([m.epoch, m.proposals, int(s.sum()), int((~s).sum()), int(m.seats[s].sum()), float(e.sum()),
                        g_stat(m.seats[s], e)])
    _w("seat_fit_by_epoch.csv", ["epoch", "proposals", "validators_tested", "partial_in_pool", "seats_tested",
                                 "expected_seats_tested", "G"], ep_rows)

    lag_rows = []
    for lag, eps in ((0, fairness.MAIN_EPOCHS), (1, fairness.MAIN_EPOCHS), (2, fairness.MAIN_EPOCHS[1:])):
        r, *_ = fairness.seat_audit(ed, np.random.default_rng([SEED, lag]), reps=max(200, reps // 4), lag=lag,
                                    epochs=eps)
        lag_rows.append([lag, "-".join(map(str, r["epochs"])), r["X_total"], r["X_total_p_mc"], r["G_cells"],
                         r["G_cells_p_mc"], r["flagged_holm_0.05"]])
    _w("lag_sensitivity.csv", ["lag_epochs", "epochs", "X_total", "p_mc", "G_cells", "p_mc_G", "flagged_holm"],
       lag_rows)
    summary["lag_sensitivity"] = lag_rows

    betas = np.round(np.arange(0.30, 0.8001, 0.01), 3)
    prof = fairness.beta_profile(ed, betas, rng=rng, boot_reps=200 if quick else 1000)
    summary["beta_profile"] = {k: v for k, v in prof.items() if k not in ("loglik", "betas")}
    _w("beta_profile.csv", ["beta", "loglik", "delta_from_max"],
       [[b, l, l - max(prof["loglik"])] for b, l in zip(prof["betas"], prof["loglik"])])

    # ---------------- Part 1: leaders, activators, appeals, control ------------------
    lead, ltab = fairness.leader_audit(sw, rng)
    summary["leaders"] = lead
    o = np.argsort(-sw.stake_now)
    _w("leader_fit_by_validator.csv",
       ["validator", "seats", "first_leads", "leads_per_seat", "z_vs_uniform", "p_exact", "p_holm", "q_bh",
        "leads_per_seat_if_sqrt_weighted_leader"],
       [[sw.ids[i], int(ltab["S"][i]), int(ltab["L"][i]), ltab["L"][i] / ltab["S"][i], ltab["z"][i],
         ltab["p_exact"][i], ltab["p_holm"][i], ltab["q_bh"][i], ltab["rate_sqrt_model"][i]] for i in o])
    summary["activators"] = fairness.activator_audit(sw, rng)
    ids, st10 = stake_snapshot(reg)
    agg = appeal_aggregates()
    summary["appeals_saved"] = {**agg, "power": fairness.appeal_power(st10, agg["sizes"], rng,
                                                                      reps=300 if quick else 2000)}
    rounds, _sid, stakes = studionet_rounds()
    summary["studionet_control"] = fairness.studionet_control(rounds, stakes, rng)
    summary["collected"] = collected.run(ed, reg, rng, reps=500 if quick else 2000)

    # ---------------- Part 2: security budget ---------------------------------------
    b = corrupt.Budget(st10)
    summary["stake_table"] = {"validators": len(st10), "total_GEN": float(st10.sum()), "min": float(st10.min()),
                              "median": float(np.median(st10)), "max": float(st10.max())}
    rows, checks = [], []
    for L in corrupt.LADDER:
        for p in corrupt.TARGETS:
            for leader in ([False, True] if L["kind"] == "normal" else [False]):
                r = b.cheapest(L["n"], p, leader)
                r.update({"target": p, "kind": L["kind"], "source": L["source"]})
                c = corrupt.mc_check(b, r, rng, mc)
                r.update(c)
                if leader:
                    r["mc_if_leader_weighted_sqrt"] = corrupt.mc_leader_weighted(b, r, rng, mc // 4)
                rows.append(r)
    _w("budget_ladder.csv",
       ["committee", "kind", "target_p", "leader_too", "stake_GEN_testnet", "identities", "stake_per_identity",
        "share_of_total_stake", "share_of_selection_weight", "p_exact", "p_monte_carlo", "mc_ci_lo", "mc_ci_hi",
        "exact_inside_mc_95ci", "p_if_leader_sqrt_weighted_mc", "size_source"],
       [[r["n"], r["kind"], r["target"], r["leader_too"], r["stake_GEN"], r["identities"], r["stake_per_identity"],
         r["share_of_total_stake"], r["share_of_selection_weight"], r["p_exact"], r["mc"], r["mc_lo"], r["mc_hi"],
         r["exact_inside_95ci"], r.get("mc_if_leader_weighted_sqrt", ""), r["source"]] for r in rows])
    zs = np.array([(r["mc"] - r["p_exact"]) / np.sqrt(r["p_exact"] * (1 - r["p_exact"]) / r["reps"]) for r in rows])
    from scipy.stats import chi2 as _chi2
    summary["budget_mc_agreement"] = {"checks": len(rows), "inside_95ci": int(sum(r["exact_inside_95ci"] for r in rows)),
                                      "sum_z2": float((zs ** 2).sum()), "df": len(rows),
                                      "p_chi2": float(_chi2.sf((zs ** 2).sum(), len(rows))),
                                      "max_abs_z": float(np.abs(zs).max()), "reps_each": mc}
    summary["budget"] = [{k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in r.items()} for r in rows]

    # probability curves against share of stake (maximum split)
    shares = np.round(np.arange(0.0, 0.5001, 0.0025), 4)[1:]
    curve_rows = []
    for L in corrupt.LADDER:
        pc = b.curve(L["n"], shares)
        for f, pv in zip(shares, pc):
            curve_rows.append([L["n"], L["kind"], f, pv])
    lin = corrupt.Budget(st10, beta=1.0)
    for n in (5, 23):
        for f, pv in zip(shares, lin.curve(n, shares)):
            curve_rows.append([n, "counterfactual_linear_weight", f, pv])
    _w("budget_curves.csv", ["committee", "kind", "share_of_total_stake", "p_majority"], curve_rows)

    # levers for mainnet planning: weight exponent and minimum stake (honest set held fixed)
    lever_rows = []
    for beta in (0.5, 0.75, 1.0):
        for mn in (42_000, 84_000, 156_000):
            bb = corrupt.Budget(st10, beta=beta, min_stake=mn)
            for n in (5, 23):
                for p in corrupt.TARGETS:
                    r = bb.cheapest(n, p)
                    lever_rows.append([beta, mn, n, p, r["share_of_total_stake"], r["identities"]])
    _w("budget_levers.csv", ["beta", "min_stake", "committee", "target_p", "share_of_total_stake", "identities"],
       lever_rows)
    summary["levers"] = lever_rows

    # sustaining a seat majority through the documented ladder (fresh committees each time)
    surv = []
    for target in corrupt.TARGETS:
        r5 = next(r for r in rows if r["n"] == 5 and r["target"] == target and not r["leader_too"])
        s = corrupt.ladder_survival(b, r5["identities"], r5["stake_per_identity"], [5, 7, 11, 13], rng,
                                    50_000 if quick else 400_000)
        surv.append([target, r5["share_of_total_stake"], *s])
    _w("ladder_survival.csv", ["budget_for_5_seat_p", "share_of_total_stake", "hold_5", "then_7", "then_11",
                               "then_13"], surv)
    summary["ladder_survival"] = surv
    summary["runtime_seconds"] = round(time.time() - t0, 1)
    json.dump(summary, open(DATA / "summary.json", "w"), indent=1, default=_json)
    print(f"done in {summary['runtime_seconds']} s")


def _json(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(type(o))


if __name__ == "__main__":
    main(quick="--quick" in sys.argv)
