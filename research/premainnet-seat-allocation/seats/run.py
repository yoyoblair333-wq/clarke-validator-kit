"""Runs every pre-registered experiment and writes data/results.json.

    python -m seats.run            (from the study folder; about 10 minutes on 2 cores)
"""
import hashlib
import json
import math
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

from . import model as M

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREREG = json.load(open(os.path.join(HERE, "prereg.json")))
SEED = PREREG["seed_root"]
A = PREREG["assumptions"]
T = A["days_T"]
R = A["replicates"]
EARLY_FLOOR = A["early_contributor_stake_floor_gen"]
LOTTERY_SPLIT_UNIT = M.GEN_DELEGATION_MIN   # rational split: wallets of >= 42 GEN ...
LOTTERY_SPLIT_CAP = 100                     # ... at most 100 per entity
RULES = ["R1h", "R1s", "R2lin_h", "R2lin_s", "R2uni_h", "R2uni_s", "R3sqrt_h", "R3sqrt_s", "R4cap3", "R4cap10"]


def configs():
    out = []
    for n in A["entities_N"]:
        for a in [1.1, 1.3, 1.6, 2.0]:
            out.append({"name": f"pareto_a{a}_N{n}", "dist": "pareto", "alpha": a, "x_min": 500.0, "N": n, "S": 1543, "A": 514, "q": 0.3})
    for s in [1.5, 2.5]:
        out.append({"name": f"lognormal_s{s}_N50000", "dist": "lognormal", "mu": math.log(2000), "sigma": s, "N": 50000, "S": 1543, "A": 514, "q": 0.3})
    for s, a_ in [(514, 171), (3000, 1000)]:
        out.append({"name": f"pareto_a1.3_N50000_S{s}", "dist": "pareto", "alpha": 1.3, "x_min": 500.0, "N": 50000, "S": s, "A": a_, "q": 0.3})
    for q in [0.1, 1.0]:
        out.append({"name": f"pareto_a1.3_N50000_q{q}", "dist": "pareto", "alpha": 1.3, "x_min": 500.0, "N": 50000, "S": 1543, "A": 514, "q": q})
    out.append({"name": "null_equal_N50000", "dist": "equal", "x_min": 5000.0, "N": 50000, "S": 1543, "A": 514, "q": 0.3})
    for i, c in enumerate(out):
        c["index"] = i
    return out


BASELINE = "pareto_a1.3_N50000"


def hybrid(rng, x, pts, cfg, split, weight):
    S, A_ = cfg["S"], cfg["A"]
    clarke = rng.random(x.size) < cfg["q"]
    eligible = (x >= EARLY_FLOOR) & clarke
    early = np.zeros(x.size, np.int64)
    if eligible.any():
        kmax = np.floor(x[eligible] / EARLY_FLOOR) if split else np.ones(eligible.sum())
        early[eligible] = M.leaderboard_seats(pts[eligible], A_, kmax)
    pool = early == 0
    k = M.split_wallets(x[pool], LOTTERY_SPLIT_UNIT, LOTTERY_SPLIT_CAP) if split else np.ones(pool.sum(), np.int64)
    minp = M.GEN_DELEGATION_MIN * T if weight == "uniform" else 0.0
    lot = np.zeros(x.size, np.int64)
    lot[pool] = M.lottery_seats(rng, pts[pool], k, S - int(early.sum()), weight=weight, min_wallet_points=minp)
    return early + lot


def one_replicate(args):
    cfg, r = args
    x, rng = M.draw_stakes(SEED, cfg["index"], r, cfg)
    pts = x * T
    S = cfg["S"]
    alloc = {
        "R1h": M.leaderboard_seats(pts, S, 1),
        "R1s": M.leaderboard_seats(pts, S, S),
        "R2lin_h": hybrid(rng, x, pts, cfg, False, "linear"),
        "R2lin_s": hybrid(rng, x, pts, cfg, True, "linear"),
        "R2uni_h": hybrid(rng, x, pts, cfg, False, "uniform"),
        "R2uni_s": hybrid(rng, x, pts, cfg, True, "uniform"),
        "R3sqrt_h": M.lottery_seats(rng, pts, np.ones(x.size, np.int64), S, "sqrt"),
        "R3sqrt_s": M.lottery_seats(rng, pts, M.split_wallets(x, LOTTERY_SPLIT_UNIT, LOTTERY_SPLIT_CAP), S, "sqrt"),
        "R4cap3": M.leaderboard_seats(pts, S, 3),
        "R4cap10": M.leaderboard_seats(pts, S, 10),
    }
    out = {}
    for k, v in alloc.items():
        assert int(v.sum()) == S, (k, int(v.sum()))
        out[k] = M.summarize(v, S)
    srt = np.sort(x)[::-1]
    out["_stake"] = {"total": float(x.sum()), "top10_stake_share": float(srt[:10].sum() / x.sum()),
                     "n_ge_42k": int((x >= EARLY_FLOOR).sum()),
                     "cutoff_points_R1h": float(np.sort(pts)[::-1][S - 1]),
                     "gen_per_seat_R1s": float((pts[alloc["R1s"] > 0] / alloc["R1s"][alloc["R1s"] > 0]).min() / T)}
    return cfg["name"], r, out


def agg(vals):
    v = np.asarray(vals, float)
    return {"median": float(np.median(v)), "lo": float(np.percentile(v, 2.5)), "hi": float(np.percentile(v, 97.5)), "mean": float(v.mean())}


# ------------------------------------------------------------ special experiments
def exact_lottery_wins(rng, others_w, holder_w, m, draws):
    """Seats won by a holder with wallet weights holder_w in a weighted lottery
    without replacement (Efraimidis-Spirakis), exact per draw."""
    k = len(holder_w)
    wins = np.empty(draws, np.int64)
    ow = np.asarray(others_w, float)
    hw = np.asarray(holder_w, float)
    for d in range(draws):
        ko = rng.exponential(1.0, ow.size) / ow
        t = np.sort(np.partition(ko, m - 1)[:m])          # m smallest other keys
        h = np.sort(rng.exponential(1.0, k) / hw)
        j = 0
        while j < k and h[j] < t[m - 1 - j]:               # holder's (j+1)-th key beats the remaining slot
            j += 1
        wins[d] = j
    return wins


def exp_split_lottery(cfg):
    """P2 (linear) and P3 (uniform) split controls at baseline."""
    rng = np.random.default_rng([SEED, 9001])
    res = {"linear": [], "uniform": []}
    m = cfg["S"] - cfg["A"]
    pools, draws = 8, 2500
    for share in [1e-5, 1e-4, 1e-3]:
        rows = {1: [], 10: []}
        for p in range(pools):
            x, _ = M.draw_stakes(SEED, cfg["index"], p, cfg)
            pts = x * T
            hp = share * pts.sum()
            for k in (1, 10):
                w = exact_lottery_wins(rng, pts, [hp / k] * k, m, draws)
                rows[k].append(w)
        e1 = np.concatenate(rows[1]); e10 = np.concatenate(rows[10])
        # bootstrap CI of the ratio of means
        b = []
        brng = np.random.default_rng([SEED, 9002, int(share * 1e6)])
        for _ in range(2000):
            a1 = e1[brng.integers(0, e1.size, e1.size)].mean()
            a10 = e10[brng.integers(0, e10.size, e10.size)].mean()
            b.append(a10 / a1 if a1 > 0 else np.nan)
        b = np.asarray(b)
        res["linear"].append({"holder_points_share": share, "draws_per_arm": int(e1.size),
                              "mean_seats_k1": float(e1.mean()), "mean_seats_k10": float(e10.mean()),
                              "ratio": float(e10.mean() / e1.mean()),
                              "ratio_lo": float(np.nanpercentile(b, 2.5)), "ratio_hi": float(np.nanpercentile(b, 97.5))})
    # uniform: exact hypergeometric (holder's k wallets among n others + k)
    for n_wallets in [cfg["N"], 10 * cfg["N"]]:
        def p_any(k):
            # P(none of the holder's k wallets among m seats drawn from n_wallets + k) = C(n, m) / C(n + k, m)
            log_none = math.fsum(math.log1p(-m / (n_wallets + j)) for j in range(1, k + 1))
            return -math.expm1(log_none)
        res["uniform"].append({"other_wallets": n_wallets, "seats": m, "p_k1": p_any(1), "p_k10": p_any(10),
                               "ratio": p_any(10) / p_any(1), "expected_seats_ratio": 10.0})
    return res


def exp_fairness(cfg):
    """Q3: chance of >= 1 seat for a single-wallet small staker in the linear lottery."""
    rng = np.random.default_rng([SEED, 9100])
    m = cfg["S"] - cfg["A"]
    levels = [100, 500, 1000, 5000, 10000, 42000, 100000, 250000]
    pools, draws = 8, 2500
    out = []
    for g in levels:
        wins = []
        for p in range(pools):
            x, _ = M.draw_stakes(SEED, cfg["index"], p, cfg)
            pts = x * T
            wins.append(exact_lottery_wins(rng, pts, [g * T], m, draws))
        w = np.concatenate(wins)
        k = int((w >= 1).sum())
        lo, hi = M.wilson(k, w.size)
        out.append({"stake_gen": g, "draws": int(w.size), "p_seat": k / w.size, "lo": lo, "hi": hi})
    # analytic approximation with the median pool: P ~ 1 - exp(-w * tau), tau from m / W
    pools_tot = [float(M.draw_stakes(SEED, cfg["index"], p, cfg)[0].sum() * T) for p in range(pools)]
    W = float(np.median(pools_tot))
    def gen_for(pr):
        # solve 1-exp(-g T m / W') = pr; W' = W adjusted for saturated large wallets is ignored (upper bound on g)
        return -math.log(1 - pr) * W / (T * m)
    approx = {f"gen_for_{int(p*100)}pct_naive": gen_for(p) for p in (0.01, 0.10, 0.50)}
    return {"levels": out, "median_pool_points": W, "naive_proportional": approx,
            "uniform_lottery_p_per_wallet_honest": m / cfg["N"]}


def exp_attacker(cfg):
    """Outside coalition with a fraction f of all baseline stake, under each rule."""
    rng = np.random.default_rng([SEED, 9200])
    fs = [0.005, 0.01, 0.02, 0.05, 0.10, 0.20]
    reps = 50
    S, A_ = cfg["S"], cfg["A"]
    rows = []
    for f in fs:
        acc = {k: [] for k in ["R1s_attacker_split", "R2lin_attacker_split", "R4cap3_enforced", "R3sqrt_attacker_split"]}
        for r in range(reps):
            x, _ = M.draw_stakes(SEED, cfg["index"], r, cfg)
            B = f * x.sum() / (1 - f)                       # attacker holds f of the combined stake
            xa = np.append(x, B)
            pts = xa * T
            att = xa.size - 1
            # R1: others one wallet, attacker splits freely
            kmax = np.ones(xa.size); kmax[att] = S
            acc["R1s_attacker_split"].append(int(M.leaderboard_seats(pts, S, kmax)[att]))
            # R2lin: early pool one node per 42K for attacker (always runs Clarke), others honest
            clarke = rng.random(xa.size) < cfg["q"]; clarke[att] = True
            elig = (xa >= EARLY_FLOOR) & clarke
            ke = np.ones(elig.sum()); ke[-1] = math.floor(B / EARLY_FLOOR)
            early = np.zeros(xa.size, np.int64)
            early[elig] = M.leaderboard_seats(pts[elig], A_, ke)
            pool = early == 0
            k = np.ones(pool.sum(), np.int64)
            if pool[att]:
                k[-1] = LOTTERY_SPLIT_CAP
            lot = np.zeros(xa.size, np.int64)
            lot[pool] = M.lottery_seats(rng, pts[pool], k, S - int(early.sum()), "linear")
            acc["R2lin_attacker_split"].append(int(early[att] + lot[att]))
            # R4 cap 3 enforced: attacker is one entity
            acc["R4cap3_enforced"].append(int(M.leaderboard_seats(pts, S, 3)[att]))
            # R3 sqrt lottery, attacker splits into 1,543 wallets
            kk = np.ones(xa.size, np.int64); kk[att] = S
            acc["R3sqrt_attacker_split"].append(int(M.lottery_seats(rng, pts, kk, S, "sqrt")[att]))
        row = {"stake_fraction": f}
        for k, v in acc.items():
            med = int(np.median(v))
            row[k] = {"seats_median": med, "seats_lo": float(np.percentile(v, 2.5)), "seats_hi": float(np.percentile(v, 97.5)),
                      "seat_share": med / S, "p_maj5": M.p_majority(S, med, 5),
                      "p_maj5then7": M.p_majority_then_appeal(S, med)}
        rows.append(row)
    return rows


def exp_accrual():
    """P4 / P5: flash deposits and late entry under three accrual modes."""
    days = 30
    flash = np.zeros(days * 24); flash[-1] = 1.0                    # 1 GEN held only in the final hour of day 30
    steady = np.ones(days * 24)                                    # 1 GEN held all 30 days
    out = {"flash_1h_points": {m: M.accrue(flash, m) for m in ("continuous", "snapshot", "daily_min")},
           "steady_points": {m: M.accrue(steady, m) for m in ("continuous", "snapshot", "daily_min")}}
    gen_hours_flash, gen_hours_steady = 1.0, days * 24.0
    out["points_per_gen_hour"] = {m: {"flash": out["flash_1h_points"][m] / gen_hours_flash,
                                      "steady": out["steady_points"][m] / gen_hours_steady}
                                  for m in ("continuous", "snapshot", "daily_min")}
    out["flash_efficiency_vs_continuous"] = {m: out["points_per_gen_hour"][m]["flash"] / (1 / 24.0)
                                             for m in ("continuous", "snapshot", "daily_min")}
    # late whale: GEN-days needed to reach a cutoff C under continuous accrual, entering on day d
    C = 1.0e6
    late = []
    for d in [0, 15, 29]:
        path = np.zeros(days * 24); path[d * 24:] = 1.0
        per_gen = M.accrue(path, "continuous")
        need = C / per_gen
        late.append({"entry_day": d, "gen_needed": need, "gen_days": need * per_gen})
    out["late_entry_continuous"] = late
    return out


def main():
    t0 = time.time()
    cfgs = configs()
    jobs = [(c, r) for c in cfgs for r in range(R)]
    with Pool(os.cpu_count()) as pool:
        res = pool.map(one_replicate, jobs, chunksize=4)
    by = {}
    for name, r, out in res:
        by.setdefault(name, {})[r] = out
    summary = {}
    per_rep_baseline = {}
    for c in cfgs:
        reps = [by[c["name"]][r] for r in range(R)]
        s = {"config": c, "stake": {k: agg([x["_stake"][k] for x in reps]) for k in reps[0]["_stake"]}}
        for rule in RULES:
            s[rule] = {m: agg([x[rule][m] for x in reps]) for m in reps[0][rule]}
        summary[c["name"]] = s
        if c["name"] == BASELINE:
            per_rep_baseline = {rule: {m: [x[rule][m] for x in reps] for m in ("top10_share", "nakamoto_third", "gini_holders")}
                                for rule in ("R1h", "R1s", "R4cap3")}
            per_rep_baseline["stake_top10_share"] = [x["_stake"]["top10_stake_share"] for x in reps]
    base = [c for c in cfgs if c["name"] == BASELINE][0]
    results = {
        "prereg_sha256": hashlib.sha256(open(os.path.join(HERE, "prereg.json"), "rb").read()).hexdigest(),
        "numpy": np.__version__,
        "replicates": R,
        "summary": summary,
        "baseline_per_replicate": per_rep_baseline,
        "split_controls": exp_split_lottery(base),
        "fairness": exp_fairness(base),
        "attacker": exp_attacker(base),
        "accrual": exp_accrual(),
    }
    json.dump(results, open(os.path.join(HERE, "data", "results.json"), "w"), indent=1, sort_keys=True)
    print(f"results.json written in {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
