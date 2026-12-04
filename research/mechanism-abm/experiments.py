"""Experiments: invasion thresholds, evolutionary dynamics, cartel, griefing,
bribery and the single-lever sweep. Writes data/*.csv and data/summary.json.

Run:  python3 experiments.py            (full run, a few minutes)
      python3 experiments.py --quick    (smoke run with few seeds)
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from dataclasses import replace

import numpy as np

from abm import Model, Params, HONEST, LAZY, RANDOM, FLAKY, BRIBE, CARTEL, NAMES, inclusion_probability
import calibration as cal

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SEED = 20261203
QUICK = "--quick" in sys.argv
S_INV = 6 if QUICK else 40        # seeds for invasion runs
E_INV = 10 if QUICK else 30       # epochs per invasion run
S_EVO = 4 if QUICK else 24        # seeds for evolutionary runs
E_EVO = 40 if QUICK else 150      # epochs per evolutionary run
S_STAT = 4 if QUICK else 24       # seeds for static population runs
E_STAT = 5 if QUICK else 12

POP = cal.bradbury_population()
BASE = Params()
U = BASE.inflation_pool / (BASE.tx_per_epoch * BASE.committee)  # inflation per organic seat, GEN


def write_csv(name, header, rows):
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow([f"{x:.6g}" if isinstance(x, float) else x for x in r])


def ci_mean(x):
    x = np.asarray(x, float)
    if x.size < 2:
        return float(x.mean()), float("nan"), float("nan")
    m = x.mean()
    h = 1.96 * x.std(ddof=1) / np.sqrt(x.size)
    return float(m), float(m - h), float(m + h)


def boot_ratio(num, den, rng, B=2000):
    """Ratio of sums with a percentile bootstrap over seeds."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    est = num.sum() / den.sum()
    idx = rng.integers(num.size, size=(B, num.size))
    bs = num[idx].sum(1) / den[idx].sum(1)
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return float(est), float(lo), float(hi)


def population(cartel_share=0.0):
    return cal.add_cartel(POP, cartel_share)


def base_strategies(pop, default=HONEST):
    s = np.full(pop["stake"].size, default)
    s[pop["cartel"]] = CARTEL
    return s


# ======================================================================== static runs
def run_static(params, pop, strategies, seed_tag, seeds, epochs):
    """Fixed strategies. Returns per-seed arrays of per-validator sums and stat sums."""
    N = pop["stake"].size
    out = []
    for s in range(seeds):
        rng = np.random.default_rng([SEED, seed_tag, s])
        strat = strategies(rng) if callable(strategies) else strategies
        m = Model(pop["stake"], strat, pop["timeout"], params, rng)
        acc = {k: np.zeros(N) for k in ("A", "calls", "seats", "flags", "bans")}
        st_sum = {}
        for _ in range(epochs):
            led, st = m.run_epoch()
            acc["A"] += replace_cost_zero(m, led)
            acc["calls"] += led["calls"]
            acc["seats"] += led["seats"]
            for k, v in st.items():
                st_sum[k] = st_sum.get(k, 0) + v
        out.append(dict(strat=strat, acc=acc, st=st_sum))
    return out


def replace_cost_zero(model, led):
    """Incentive payoff with the LLM cost set to zero (cost is added analytically)."""
    return (led["fee"] + led["bond"] + led["bribe"] - led["slash"]
            + (led["reward"] - led["reward_base"]))


def invasion(params, mutant, base=HONEST, n_mut=8, cartel_share=0.0, tag=1, seeds=None, epochs=None):
    """Break-even LLM cost for `mutant` against `base`, holding everyone else fixed.
    Paired runs (same seed): population all `base`, and the same with n_mut
    randomly chosen validators switched to `mutant`.
    c* = sum over mutants of (A_base - A_mutant) / (calls_base - calls_mutant):
    the mutant earns more than it would as `base` whenever c > c*."""
    seeds = seeds or S_INV
    epochs = epochs or E_INV
    pop = population(cartel_share)
    N = pop["stake"].size
    nonc = np.flatnonzero(~pop["cartel"])
    dA, dC, dSeat = [], [], []
    for s in range(seeds):
        rng0 = np.random.default_rng([SEED, 9000 + tag, s])
        M = rng0.choice(nonc, size=n_mut, replace=False)
        sb = base_strategies(pop, base)
        sm = sb.copy()
        sm[M] = mutant
        rb = run_static(params, pop, sb, 100 + tag * 1000 + s, 1, epochs)[0]
        rm = run_static(params, pop, sm, 100 + tag * 1000 + s, 1, epochs)[0]
        dA.append((rb["acc"]["A"][M] - rm["acc"]["A"][M]).sum())
        dC.append((rb["acc"]["calls"][M] - rm["acc"]["calls"][M]).sum())
        dSeat.append(rb["acc"]["seats"][M].sum())
    rng = np.random.default_rng([SEED, 77, tag])
    est, lo, hi = boot_ratio(dA, dC, rng)
    return dict(c_star=est, lo=lo, hi=hi, calls_saved_per_seat=float(np.sum(dC) / np.sum(dSeat)),
                advantage_per_seat_at_c0=float(np.sum(dA) / np.sum(dSeat)))


# ======================================================================== evolution
def evolve(params, pop=None, seeds=None, epochs=None, pool=(HONEST, LAZY, RANDOM, FLAKY),
           start=HONEST, kappa_rel=0.01, mu=0.1, eps=0.02, tag=0, record=True):
    """Pairwise-comparison (Fermi) imitation: each epoch every non-cartel validator
    revises with probability mu; with probability eps it mutates to a random strategy
    of the pool, otherwise it compares its smoothed payoff per expected seat with a
    random peer's and copies the peer with probability 1/(1+exp(-(pi_j-pi_i)/kappa)),
    kappa = kappa_rel x (inflation per organic seat). kappa -> 0 is imitate-the-better."""
    pop = pop or population(0.0)
    seeds = seeds or S_EVO
    epochs = epochs or E_EVO
    N = pop["stake"].size
    pool = np.array(pool)
    kappa = kappa_rel * U
    nonc = np.flatnonzero(~pop["cartel"])
    shares = np.zeros((seeds, epochs, 6))
    wrong = np.zeros((seeds, epochs))
    capt = np.zeros((seeds, epochs))
    for s in range(seeds):
        rng = np.random.default_rng([SEED, 5000 + tag, s])
        strat = base_strategies(pop, start)
        m = Model(pop["stake"], strat, pop["timeout"], params, rng)
        incl = inclusion_probability(m.w, params.committee, rng, 20000)
        rounds = params.tx_per_epoch * 1.0 + params.canaries + params.n_positive
        exp_seats = np.maximum(incl * rounds, 1e-9)
        ema = np.zeros(N)
        for e in range(epochs):
            led, st = m.run_epoch()
            pi = m.incentive_payoff(led) / exp_seats
            ema = pi if e == 0 else 0.5 * ema + 0.5 * pi
            shares[s, e] = np.bincount(m.strategy[nonc], minlength=6) / nonc.size
            wrong[s, e] = st["wrong_final"] / max(st["organic_tx"], 1)
            capt[s, e] = st["cartel_captured"] / max(st["cartel_target"], 1)
            rev = nonc[rng.random(nonc.size) < mu]
            if rev.size == 0:
                continue
            mut = rng.random(rev.size) < eps
            peers = rng.choice(nonc, size=rev.size)
            d = ema[peers] - ema[rev]
            pswitch = 1 / (1 + np.exp(-np.clip(d / kappa, -50, 50)))
            sw = (~mut) & (rng.random(rev.size) < pswitch) & (peers != rev)
            new = m.strategy.copy()
            new[rev[sw]] = m.strategy[peers[sw]]
            new[rev[mut]] = rng.choice(pool, size=int(mut.sum()))
            m.strategy = new
    return dict(shares=shares, wrong=wrong, capture=capt)


def tail_summary(res, last=30):
    sh = res["shares"][:, -last:, :].mean(1)  # (seeds, 6)
    w = res["wrong"][:, -last:].mean(1)
    out = {}
    for k in (HONEST, LAZY, RANDOM, FLAKY, BRIBE):
        out[NAMES[k]] = ci_mean(sh[:, k])
    out["wrong_final_rate"] = ci_mean(w)
    return out


# ======================================================================== review sensitivity
FEE_SIZED_BOND = 1e-8  # GEN: a 4,200-unit Bradbury bond at the GEN-per-unit implied by fee-split (~4e-12)


def sensitivity():
    """Review checks (Dec 3): does the headline depend on the assumed 500 GEN bond,
    on copiers never timing out, or on the assumed 5% honest canary miss rate?
    Writes data/sensitivity.csv. Seeds are tag-based, so this block gives the
    same numbers whether run alone (--sensitivity) or inside the full run."""
    cases = [
        ("baseline, bond fee-sized (1e-8 GEN)", dict(bond=FEE_SIZED_BOND)),
        ("baseline, copiers also time out", dict(copier_timeouts=True)),
        ("baseline, bond fee-sized, copiers also time out", dict(bond=FEE_SIZED_BOND, copier_timeouts=True)),
        ("canaries 6/epoch, bond fee-sized, copiers also time out",
         dict(canaries=6, bond=FEE_SIZED_BOND, copier_timeouts=True)),
        ("canaries 60/epoch, bond fee-sized, copiers also time out",
         dict(canaries=60, bond=FEE_SIZED_BOND, copier_timeouts=True)),
        ("canaries 6/epoch, honest miss 10%", dict(canaries=6, honest_canary_miss=0.10)),
        ("canaries 60/epoch, honest miss 10%", dict(canaries=60, honest_canary_miss=0.10)),
        ("canaries 6/epoch, honest miss 25%", dict(canaries=6, honest_canary_miss=0.25)),
        ("canaries 60/epoch, honest miss 25%", dict(canaries=60, honest_canary_miss=0.25)),
    ]
    rows_ = []
    out = {}
    for i, (name, kw) in enumerate(cases):
        pp = replace(BASE, **kw)
        lz = invasion(pp, LAZY, HONEST, tag=800 + i)
        rd = invasion(pp, RANDOM, HONEST, tag=850 + i)
        stat = run_static(pp, POP, np.full(48, HONEST), 8800 + i, S_STAT, E_STAT)
        hflags = ci_mean([r["st"]["flags"] / E_STAT for r in stat])
        out[name] = dict(lazy_c_star=lz, random_c_star=rd, honest_flags_per_epoch_all_honest=hflags)
        rows_.append([name, lz["c_star"], lz["lo"], lz["hi"], rd["c_star"], rd["lo"], rd["hi"], hflags[0]])
        print(f"sensitivity {name}: lazy c*={lz['c_star']:.4g} [{lz['lo']:.3g},{lz['hi']:.3g}] "
              f"random c*={rd['c_star']:.4g} honest flags/epoch={hflags[0]:.3g}", flush=True)
    write_csv("sensitivity.csv", ["case", "lazy_c_star_gen", "lazy_lo", "lazy_hi", "random_c_star_gen",
                                  "random_lo", "random_hi", "honest_flags_per_epoch_all_honest"], rows_)
    return out


# ======================================================================== main
def main():
    t0 = time.time()
    summary = dict(seed=SEED, quick=QUICK, inflation_per_organic_seat_gen=U,
                   runs=dict(S_INV=S_INV, E_INV=E_INV, S_EVO=S_EVO, E_EVO=E_EVO, S_STAT=S_STAT, E_STAT=E_STAT))

    # ---------------- validation
    rng = np.random.default_rng([SEED, 1])
    v_sel = cal.validate_selection(rng)
    v_rew = cal.validate_rewards()
    v_vote = cal.validate_votes(seeds=S_STAT, epochs=E_STAT)
    v_cc = cal.validate_committee_capture(np.random.default_rng([SEED, 2]))
    summary["validation"] = dict(selection=v_sel, rewards=v_rew, votes=v_vote, committee_capture=v_cc)
    rows = []
    for L in range(6):
        rows.append(["labs_seats_of_5", L, v_sel["observed_share"][L], v_sel["predicted_share"][L]])
    for k in range(6):
        rows.append(["disagree_votes_of_5", k, v_vote["split_observed_share"][k], v_vote["split_model_share"][k]])
    for r in v_rew["by_epoch"]:
        rows.append(["reward_gini_epoch", r["epoch"], r["gini_observed"], r["gini_forward_sim"]])
    write_csv("validation.csv", ["check", "x", "observed", "model"], rows)
    print("validation done", round(time.time() - t0, 1))

    # canary detection cross-check: analytic binomial (canary-transactions method) vs this simulator
    from scipy.stats import binom
    p60 = replace(BASE, canaries=60)
    pop0 = population(0.0)
    incl = inclusion_probability(np.sqrt(pop0["stake"]), 5, np.random.default_rng([SEED, 3]), 200000)
    det_rows = []
    nonlabs = np.flatnonzero(~pop0["labs"])
    med = nonlabs[np.argsort(incl[nonlabs])[nonlabs.size // 2]]
    for n_c in (6, 30, 60):
        pp = replace(BASE, canaries=n_c)
        flagged = 0
        reps = 400 if not QUICK else 60
        for s in range(reps):
            r_ = np.random.default_rng([SEED, 31, n_c, s])
            st = np.full(48, HONEST)
            st[med] = LAZY
            m = Model(pop0["stake"], st, pop0["timeout"], pp, r_)
            f = False
            for _ in range(3):
                _, stt = m.run_epoch()
                if stt["flags_by_strategy"][LAZY] > 0:
                    f = True
                    break
            flagged += f
        analytic = float(binom.sf(2, 3 * n_c, 0.8 * incl[med]))
        det_rows.append([n_c, float(incl[med]), analytic, flagged / reps, reps])
    summary["canary_study_reproduction"] = dict(
        median_outside_60_per_epoch=float(binom.sf(2, 180, 0.8 * 0.069363)),
        median_outside_6_per_epoch=float(binom.sf(2, 18, 0.8 * 0.069363)),
        canary_study_reports=[0.998, 0.075])
    write_csv("canary_detection_crosscheck.csv",
              ["canaries_per_epoch", "seat_probability_median_outside", "analytic_flag_within_3_epochs",
               "simulated_flag_within_3_epochs", "replications"], det_rows)
    summary["canary_crosscheck"] = det_rows
    print("canary crosscheck", round(time.time() - t0, 1))

    # ---------------- Q1: lazy copying at current parameters, and the lever sweep
    levers = [
        ("baseline (Bradbury rules)", {}),
        ("fees = inflation per seat (fee-dominated)", dict(fee=U)),
        ("pay minority voters", dict(pay_minority=True)),
        ("appeal bond 50 GEN", dict(bond=50.0)),
        ("appeal bond 50,000 GEN", dict(bond=50_000.0)),
        ("failed bond shared by all appeal voters", dict(bond_to_all=True)),
        ("failed bond shared by all, canaries 6/epoch", dict(bond_to_all=True, canaries=6)),
        ("every dissent appealed", dict(appeal_p_dissent=1.0)),
        ("dissent reward 10,000 GEN", dict(dissent_reward=1e4)),
        ("dissent reward 100,000 GEN", dict(dissent_reward=1e5)),
        ("dissent reward 100,000 GEN, every dissent appealed", dict(dissent_reward=1e5, appeal_p_dissent=1.0)),
        ("overturn slash 1% of stake", dict(overturn_slash=0.01)),
        ("overturn slash 5% of stake", dict(overturn_slash=0.05)),
        ("canaries 6/epoch (1%)", dict(canaries=6)),
        ("canaries 30/epoch (5%)", dict(canaries=30)),
        ("canaries 60/epoch (10%)", dict(canaries=60)),
        ("canaries 60/epoch, slash only, no ban", dict(canaries=60, canary_ban=False)),
        ("canaries 6/epoch, slash only, no ban", dict(canaries=6, canary_ban=False)),
        ("committee of 7", dict(committee=7)),
    ]
    lever_rows = []
    summary["levers"] = {}
    for i, (name, kw) in enumerate(levers):
        pp = replace(BASE, **kw)
        lz = invasion(pp, LAZY, HONEST, tag=10 + i)
        rd = invasion(pp, RANDOM, HONEST, tag=40 + i)
        back = invasion(pp, HONEST, LAZY, tag=70 + i)  # can honest re-enter an all-lazy population?
        # honest collateral and correctness in an all-honest population
        stat = run_static(pp, POP, np.full(48, HONEST), 300 + i, S_STAT, E_STAT)
        wr = [r["st"]["wrong_final"] / r["st"]["organic_tx"] for r in stat]
        hflags = [r["st"]["flags"] / E_STAT for r in stat]
        statl = run_static(pp, POP, np.full(48, LAZY), 600 + i, S_STAT, E_STAT)
        wl = [r["st"]["wrong_final"] / r["st"]["organic_tx"] for r in statl]
        rec = dict(lazy_c_star=lz, random_c_star=rd, honest_reentry_c_star=back,
                   wrong_final_all_honest=ci_mean(wr), wrong_final_all_lazy=ci_mean(wl),
                   honest_false_flags_per_epoch=ci_mean(hflags))
        summary["levers"][name] = rec
        # a lazy mutant beats honest when c > c*; an honest mutant beats an all-lazy population when c < c*(re-entry)
        lever_rows.append([name, lz["c_star"], lz["lo"], lz["hi"], lz["c_star"] / U,
                           rd["c_star"], rd["lo"], rd["hi"],
                           back["c_star"], back["lo"], back["hi"],
                           rec["wrong_final_all_honest"][0], rec["wrong_final_all_lazy"][0],
                           rec["honest_false_flags_per_epoch"][0]])
        print(f"lever {name}: lazy c*={lz['c_star']:.4g} [{lz['lo']:.3g},{lz['hi']:.3g}]  "
              f"random c*={rd['c_star']:.4g}  reentry={back['c_star']:.4g}", round(time.time() - t0, 1))
    write_csv("levers.csv", ["lever", "lazy_c_star_gen", "lazy_lo", "lazy_hi", "lazy_c_star_over_seat_inflation",
                             "random_c_star_gen", "random_lo", "random_hi",
                             "honest_reentry_c_star_gen", "reentry_lo", "reentry_hi",
                             "wrong_final_rate_all_honest", "wrong_final_rate_all_lazy",
                             "honest_flags_per_epoch_all_honest"], lever_rows)

    # flaky vs honest at baseline
    fl = invasion(BASE, FLAKY, HONEST, tag=200)
    summary["flaky_vs_honest_c_star"] = fl

    # ---------------- Q1b: evolutionary dynamics, c grid x canary grid
    cgrid = [0.0, 0.001, 0.01, 0.1, 0.5, 1.0, 2.0]          # x U, GEN per call
    cangrid = [0, 6, 30, 60]
    heat = []
    traj = {}
    for ci, cr in enumerate(cgrid):
        for ki, nc in enumerate(cangrid):
            pp = replace(BASE, llm_cost=cr * U, canaries=nc)
            res = evolve(pp, tag=1000 + ci * 10 + ki)
            ts = tail_summary(res)
            heat.append([cr, cr * U, nc, *ts["honest"], *ts["lazy"], *ts["random"], *ts["flaky"],
                         *ts["wrong_final_rate"]])
            if cr in (0.01, 0.5) and nc in (0, 60):
                traj[f"c={cr}u,canaries={nc}"] = dict(
                    honest=res["shares"][:, :, HONEST].mean(0).tolist(),
                    lazy=res["shares"][:, :, LAZY].mean(0).tolist(),
                    random=res["shares"][:, :, RANDOM].mean(0).tolist(),
                    flaky=res["shares"][:, :, FLAKY].mean(0).tolist(),
                    wrong=res["wrong"].mean(0).tolist())
            print(f"evo c={cr}u canaries={nc}: honest {ts['honest'][0]:.2f} lazy {ts['lazy'][0]:.2f} "
                  f"random {ts['random'][0]:.2f} wrong {ts['wrong_final_rate'][0]:.4f}", round(time.time() - t0, 1))
    write_csv("evolution_grid.csv", ["llm_cost_over_seat_inflation", "llm_cost_gen", "canaries_per_epoch",
                                     "honest", "honest_lo", "honest_hi", "lazy", "lazy_lo", "lazy_hi",
                                     "random", "random_lo", "random_hi", "flaky", "flaky_lo", "flaky_hi",
                                     "wrong_final", "wrong_lo", "wrong_hi"], heat)
    with open(os.path.join(DATA, "trajectories.json"), "w") as f:
        json.dump(traj, f)
    # robustness of the dynamics rule
    rob = []
    for kr in (0.001, 0.01, 0.1):
        for mu, eps in ((0.1, 0.02), (0.05, 0.005)):
            pp = replace(BASE, llm_cost=0.01 * U)
            ts = tail_summary(evolve(pp, kappa_rel=kr, mu=mu, eps=eps, tag=3000 + int(kr * 1000) + int(mu * 100)))
            rob.append([kr, mu, eps, *ts["honest"], *ts["lazy"], *ts["random"]])
    write_csv("evolution_robustness.csv", ["kappa_over_seat_inflation", "revision_rate", "mutation_rate",
                                           "honest", "honest_lo", "honest_hi", "lazy", "lazy_lo", "lazy_hi",
                                           "random", "random_lo", "random_hi"], rob)
    extra = []
    for name, kw, pop_, pool in [
        ("briber 1 GEN per vote", dict(bribe=1.0), None, (HONEST, LAZY, RANDOM, FLAKY, BRIBE)),
        ("briber 100 GEN per vote", dict(bribe=100.0), None, (HONEST, LAZY, RANDOM, FLAKY, BRIBE)),
        ("briber 100 GEN per vote, canaries 60", dict(bribe=100.0, canaries=60), None,
         (HONEST, LAZY, RANDOM, FLAKY, BRIBE)),
        ("briber 100 GEN per vote, overturn slash 5%, every dissent appealed",
         dict(bribe=100.0, overturn_slash=0.05, appeal_p_dissent=1.0), None, (HONEST, LAZY, RANDOM, FLAKY, BRIBE)),
        ("cartel 10%, gross manipulation", dict(cartel_p_dis=0.95), population(0.10), (HONEST, LAZY, RANDOM, FLAKY)),
        ("cartel 10%, gross manipulation, canaries 60", dict(cartel_p_dis=0.95, canaries=60), population(0.10),
         (HONEST, LAZY, RANDOM, FLAKY)),
    ]:
        pp = replace(BASE, llm_cost=0.01 * U, **kw)
        res = evolve(pp, pop=pop_, pool=pool, tag=4000 + len(extra))
        ts = tail_summary(res)
        cap0 = ci_mean(res["capture"][:, :10].mean(1))
        cap1 = ci_mean(res["capture"][:, -30:].mean(1))
        extra.append([name, *ts["honest"], *ts["lazy"], *ts["random"], *ts["bribe-taker"],
                      *ts["wrong_final_rate"], cap0[0], *cap1])
        traj[name] = dict(honest=res["shares"][:, :, HONEST].mean(0).tolist(),
                          lazy=res["shares"][:, :, LAZY].mean(0).tolist(),
                          bribe=res["shares"][:, :, BRIBE].mean(0).tolist(),
                          capture=res["capture"].mean(0).tolist())
        print("extra", name, ts["honest"][0], ts["lazy"][0], ts["bribe-taker"][0], cap1[0], round(time.time() - t0, 1))
    write_csv("evolution_adversaries.csv", ["scenario", "honest", "honest_lo", "honest_hi", "lazy", "lazy_lo", "lazy_hi",
                                            "random", "random_lo", "random_hi", "bribe_taker", "bt_lo", "bt_hi",
                                            "wrong_final", "wrong_lo", "wrong_hi", "cartel_capture_first10",
                                            "cartel_capture_last30", "cap_lo", "cap_hi"], extra)
    with open(os.path.join(DATA, "trajectories.json"), "w") as f:
        json.dump(traj, f)
    print("evolution done", round(time.time() - t0, 1))

    # ---------------- Q2: cartel
    crow = []
    for x in (0.025, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40):
        pop = population(x)
        for lz in (0.0, 0.25, 0.5, 1.0):
            for cls_name, pdis in (("subtle", BASE.cartel_p_dis), ("gross", 0.95)):
                pp = replace(BASE, cartel_p_dis=pdis, overturn_slash=0.0)
                nonc = np.flatnonzero(~pop["cartel"])

                def strat(rng, pop=pop, lz=lz, nonc=nonc):
                    s = base_strategies(pop, HONEST)
                    k = int(round(lz * nonc.size))
                    s[rng.choice(nonc, size=k, replace=False)] = LAZY
                    return s
                runs = run_static(pp, pop, strat, int(4000 + x * 1000 + lz * 100 + (pdis > 0.9)), S_STAT, E_STAT)
                tgt = np.array([r["st"]["cartel_target"] for r in runs], float)
                led_ = np.array([r["st"]["cartel_led"] for r in runs], float)
                cap = np.array([r["st"]["cartel_captured"] for r in runs], float)
                capture = boot_ratio(cap, tgt, np.random.default_rng([SEED, 88]))
                given_led = boot_ratio(cap, np.maximum(led_, 1e-9), np.random.default_rng([SEED, 89]))
                crow.append([x, pop["cartel_k"], lz, cls_name, *capture, *given_led,
                             float(cap.sum() / (S_STAT * E_STAT))])
        print("cartel", x, round(time.time() - t0, 1))
    write_csv("cartel.csv", ["cartel_stake_share", "cartel_validators", "lazy_share_of_others", "manipulation",
                             "captured_per_target_tx", "lo", "hi", "captured_per_cartel_led_target_tx", "lo2", "hi2",
                             "captured_per_epoch"], crow)
    # cartel penalty under an overturn slash: expected slash paid per captured tx
    pen = []
    for x in (0.05, 0.10, 0.20):
        pop = population(x)
        for s_a in (0.0, 0.01, 0.05):
            for ap in (0.25, 1.0):
                pp = replace(BASE, overturn_slash=s_a, appeal_p_dissent=ap)
                runs = run_static(pp, pop, base_strategies(pop, HONEST), int(4500 + x * 100 + s_a * 1000 + ap * 10),
                                  S_STAT, E_STAT)
                cart = pop["cartel"]
                A = np.array([r["acc"]["A"][cart].sum() for r in runs])
                cap = np.array([r["st"]["cartel_captured"] for r in runs], float)
                # cartel inflation is strategy-independent; A holds fees, bonds and slashes
                loss = -A
                pen.append([x, s_a, ap, float(loss.sum() / max(cap.sum(), 1)), float(cap.sum() / (S_STAT * E_STAT))])
    write_csv("cartel_penalty.csv", ["cartel_stake_share", "overturn_slash", "appeal_p_dissent",
                                     "cartel_penalty_gen_per_captured_tx", "captured_per_epoch"], pen)
    print("cartel done", round(time.time() - t0, 1))

    # ---------------- Q3: griefing
    grow = []
    for mix_name, mix in (("all honest", {}), ("random 25%", {RANDOM: 0.25}), ("random 50%", {RANDOM: 0.5}),
                          ("random 75%", {RANDOM: 0.75}), ("random 85%", {RANDOM: 0.85}),
                          ("random 90%", {RANDOM: 0.9}), ("random 100%", {RANDOM: 1.0}),
                          ("lazy 25%", {LAZY: 0.25}), ("lazy 50%", {LAZY: 0.5}), ("lazy 75%", {LAZY: 0.75}),
                          ("lazy 100%", {LAZY: 1.0})):
        for bond in (500.0,):
            pp = replace(BASE, griefer_rate=0.05, bond=bond)

            def strat(rng, mix=mix):
                s = np.full(48, HONEST)
                perm = rng.permutation(48)
                i0 = 0
                for k, sh in mix.items():
                    n = int(round(sh * 48))
                    s[perm[i0:i0 + n]] = k
                    i0 += n
                return s
            runs = run_static(pp, POP, strat, int(5000 + len(grow)), S_STAT, E_STAT)
            ga = np.array([r["st"]["grief_appeals"] for r in runs], float)
            go = np.array([r["st"]["grief_overturns"] for r in runs], float)
            ia = np.array([r["st"]["informed_appeals"] for r in runs], float)
            io = np.array([r["st"]["informed_overturns"] for r in runs], float)
            aw = np.array([r["st"]["appeals_on_wrong"] for r in runs], float)
            ow = np.array([r["st"]["overturns_on_wrong"] for r in runs], float)
            pw = boot_ratio(ow, np.maximum(aw, 1e-9), np.random.default_rng([SEED, 93]))
            pg = boot_ratio(go, ga, np.random.default_rng([SEED, 90]))
            pi_ = boot_ratio(io, np.maximum(ia, 1e-9), np.random.default_rng([SEED, 91]))
            ev = lambda p: 2.5 * p - 1.0  # EV per appeal in bonds: 1.5B p - B (1-p)
            grow.append([mix_name, bond, *pg, ev(pg[0]), *pi_, ev(pi_[0]), *pw, ev(pw[0]),
                         float(ga.sum()), float(ia.sum()), float(aw.sum())])
    write_csv("griefing.csv", ["population", "bond_gen", "p_overturn_indiscriminate", "lo", "hi",
                               "ev_per_appeal_in_bonds_indiscriminate", "p_overturn_informed", "lo2", "hi2",
                               "ev_per_appeal_in_bonds_informed", "p_overturn_when_result_wrong", "lo3", "hi3",
                               "ev_per_appeal_in_bonds_when_result_wrong",
                               "indiscriminate_appeals", "informed_appeals", "appeals_on_wrong_results"], grow)
    # griefer + cartel in appeal committees (cartel votes to uphold only its own results; here it votes honestly)
    print("griefing done", round(time.time() - t0, 1))

    # ---------------- Q2b: bribery: reservation bribe per vote under each lever (c = 0)
    brow = []
    for name, kw in [("baseline", {}), ("every dissent appealed", dict(appeal_p_dissent=1.0)),
                     ("overturn slash 1%", dict(overturn_slash=0.01)),
                     ("overturn slash 5%, every dissent appealed", dict(overturn_slash=0.05, appeal_p_dissent=1.0)),
                     ("canaries 60/epoch", dict(canaries=60))]:
        pp = replace(BASE, bribe=1.0, **kw)
        N = 48
        nb, pen_b, pen_h = [], [], []
        for s in range(S_INV):
            M = np.random.default_rng([SEED, 9500, s]).choice(N, size=8, replace=False)
            for who in (BRIBE, HONEST):
                st_ = np.full(N, HONEST)
                st_[M] = who
                m = Model(POP["stake"], st_, POP["timeout"], pp, np.random.default_rng([SEED, 9700, s]))
                bsum = other = 0.0
                for _ in range(E_INV):
                    led, _st = m.run_epoch()
                    bsum += led["bribe"][M].sum()
                    other += (led["fee"] + led["bond"] - led["slash"] + led["reward"] - led["reward_base"])[M].sum()
                if who == BRIBE:
                    nb.append(bsum)
                    pen_b.append(-other)
                else:
                    pen_h.append(-other)
        pen_ = pen_b
        honest_other = pen_h
        extra_pen = np.array(pen_) - np.array(honest_other)
        res = boot_ratio(extra_pen, np.maximum(np.array(nb), 1e-9), np.random.default_rng([SEED, 92]))
        brow.append([name, *res, float(np.sum(nb))])
    write_csv("bribery.csv", ["lever", "reservation_bribe_gen_per_vote_at_c0", "lo", "hi", "bribed_votes"], brow)
    print("bribery done", round(time.time() - t0, 1))

    summary["sensitivity"] = sensitivity()
    summary["elapsed_s"] = round(time.time() - t0, 1)
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, default=float)
    print("done", summary["elapsed_s"])


def sensitivity_only():
    """Run the review sensitivity block alone and merge it into summary.json."""
    res = sensitivity()
    path = os.path.join(DATA, "summary.json")
    s = json.load(open(path)) if os.path.exists(path) else {}
    s["sensitivity"] = res
    with open(path, "w") as f:
        json.dump(s, f, indent=1, default=float)


if __name__ == "__main__":
    if "--sensitivity" in sys.argv:
        sensitivity_only()
    else:
        main()
