#!/usr/bin/env python3
"""What validators actually earn on Bradbury: realised per-validator rewards,
inequality measures and a unit-free break-even ratio (no price is used).

No chain access. Inputs are files already in this repository:
  ../stake-economics/data/bradbury_epochs.json   stake and seats per validator per epoch
  ../stake-economics/data/stats.json             reward pool per epoch, slashes, formula fit
  ../fee-split/data/stats.json                   fee totals
  ../three-deployments/data/snapshot.json        epoch minimum duration, validator count

Python standard library only. Seed fixed. Runs in a few seconds.
Outputs: data/*.csv and data/summary.json.

Provenance note: the stake series in bradbury_epochs.json was itself rebuilt by the
earlier study from deposit, reward (ValidatorPrime) and slash events, and the reward
pool per epoch is the sum of the same reward events. The reconciliation below is
therefore a check on this script's differencing and classification, not an
independent measurement of the rewards. The deposit check uses a separate total.
"""
import csv
import json
import math
import os
import random
import re as _re
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data")
SEED = 20261203
BOOT = 10000
DEPLOYMENT = "Bradbury"

# ---- assumptions, all repeated in the README -------------------------------
LABS_DEPOSIT = 100000        # 42,000 + 58,000, from stats.json labs_reward_history
SMALL_CHANGE_GEN = 1500      # a stake change below this is not a reward (see README)
EPOCHS_PER_MONTH = 30.44     # one epoch per day: the contract minimum is 86,400 s


def load(rel):
    with open(os.path.join(HERE, rel)) as f:
        return json.load(f)


def gini(xs):
    """Mean absolute difference over twice the mean: sum|xi-xj| / (2 n^2 mu)."""
    xs = sorted(xs)
    n = len(xs)
    tot = sum(xs)
    if n == 0 or tot == 0:
        return float("nan")
    cum = sum((i + 1) * x for i, x in enumerate(xs))
    return (2.0 * cum) / (n * tot) - (n + 1.0) / n


def top_share(xs, k):
    xs = sorted(xs, reverse=True)
    tot = sum(xs)
    return sum(xs[:k]) / tot if tot else float("nan")


def hhi(xs):
    tot = sum(xs)
    return sum((x / tot) ** 2 for x in xs) if tot else float("nan")


def nakamoto(xs):
    """Smallest number of recipients whose combined share exceeds one half."""
    xs = sorted(xs, reverse=True)
    tot = sum(xs)
    acc = 0.0
    for k, x in enumerate(xs, 1):
        acc += x
        if acc > tot / 2.0:
            return k
    return len(xs)


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def group_of(name):
    return "Labs-named" if name.startswith("GenLayer Labs") else "outside"


def write_csv(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def r4(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, 4)


def main():
    os.makedirs(OUT, exist_ok=True)
    ep = load("../stake-economics/data/bradbury_epochs.json")
    st = load("../stake-economics/data/stats.json")["bradbury"]
    fee = load("../fee-split/data/stats.json")
    snap = load("../three-deployments/data/snapshot.json")["deployments"]["bradbury"]

    epochs = ep["epochs"]                               # 3..10
    names = [r[0] for r in ep["rows"]]
    stake = {r[0]: dict(zip(epochs, r[1])) for r in ep["rows"]}
    seats = {r[0]: dict(zip(epochs, r[2])) for r in ep["rows"]}
    pool = {int(k): v for k, v in st["validator_reward_pool_per_epoch"].items()}
    starts = {int(k): v for k, v in st["epochs_start_block"].items()}

    # slashes: (validator, epoch in which the slash was applied) -> GEN
    def epoch_of_block(b):
        return max(e for e, s in starts.items() if s <= b)
    slash = {}
    for s in st["slashes"]:
        e = epoch_of_block(s["block"])
        for v in s["validators"]:
            slash[(v, e)] = slash.get((v, e), 0.0) + s["amount"]

    # ---- 1. realised reward per validator per epoch -------------------------
    reward = {v: {} for v in names}
    kind = {v: {} for v in names}
    small = []
    decreases = []
    for v in names:
        # epoch 3: no earlier stake in the file. The seven Labs-named validators
        # at 181,690 hold the 100,000 deposit plus one reward of 81,690.
        s3 = stake[v][3]
        if v.startswith("GenLayer Labs") and s3 > LABS_DEPOSIT:
            reward[v][3] = s3 - LABS_DEPOSIT
            kind[v][3] = "reward (deposit of 100,000 assumed)"
        else:
            reward[v][3] = 0
            kind[v][3] = "not registered" if s3 == 0 else "no reward"
        for e in epochs[1:]:
            prev, cur = stake[v][e - 1], stake[v][e]
            sl = slash.get((v, e), 0.0)
            if cur == 0:
                reward[v][e], kind[v][e] = 0, "not registered"
                continue
            if prev == 0:
                reward[v][e], kind[v][e] = 0, "join deposit"
                continue
            raw = cur - prev + sl
            if abs(raw) < 1.5:
                reward[v][e], kind[v][e] = 0, "no reward"
            elif raw < 0:
                # a withdrawal or an unrecorded slash; none occurs in this data
                reward[v][e], kind[v][e] = 0, "unexplained decrease"
                decreases.append([DEPLOYMENT, v, e, prev, cur, round(sl, 4), round(raw, 2)])
            elif raw < SMALL_CHANGE_GEN:
                reward[v][e], kind[v][e] = 0, "small change, read as a deposit"
                small.append([DEPLOYMENT, v, e, prev, cur, round(sl, 4), round(raw, 2)])
            else:
                reward[v][e], kind[v][e] = int(round(raw)), "reward"

    rows = []
    for v in names:
        for e in epochs:
            rows.append([DEPLOYMENT, v, group_of(v), e, stake[v][e], seats[v][e],
                         reward[v][e], round(slash.get((v, e), 0.0), 4), kind[v][e]])
    write_csv("rewards_by_validator_epoch.csv",
              ["deployment", "validator", "group", "epoch", "stake_after_prime_gen",
               "seats_5_validator_proposals", "reward_gen", "slash_applied_gen", "classification"], rows)
    write_csv("small_changes_not_counted.csv",
              ["deployment", "validator", "epoch", "stake_before", "stake_after", "slash_applied_gen",
               "unexplained_change_gen"], small)

    # ---- 2. reconciliation against the reward pool from events --------------
    recon = []
    for e in epochs:
        tot = sum(reward[v][e] for v in names)
        recon.append([DEPLOYMENT, e, pool[e], tot, tot - pool[e], round((tot - pool[e]) / pool[e], 6),
                      sum(1 for v in names if stake[v][e] > 0),
                      sum(1 for v in names if reward[v][e] > 0)])
    write_csv("reconciliation.csv",
              ["deployment", "epoch", "reward_pool_from_events_gen", "sum_of_derived_rewards_gen",
               "difference_gen", "difference_share", "validators_with_stake", "validators_with_reward"], recon)
    max_recon = max(abs(r[5]) for r in recon)

    # ---- 2b. deposit check: an input this script does not otherwise use --------
    # The earlier study's total of deposit events should equal the deposits this
    # script implies: 100,000 per Labs-named validator, the first recorded stake of
    # every other validator, the small changes read as deposits, and the one exit.
    implied_labs = sum(LABS_DEPOSIT for v in names if v.startswith("GenLayer Labs"))
    implied_first = sum(next(stake[v][e] for e in epochs if stake[v][e] > 0)
                        for v in names if not v.startswith("GenLayer Labs"))
    implied_small = int(round(sum(r[6] for r in small)))
    implied_total = implied_labs + implied_first + implied_small + st["exited_GEN"]
    deposit_check = {
        "deposit_events_total_gen_from_stake_economics": st["deposits_GEN"],
        "implied_labs_named_100000_each_gen": implied_labs,
        "implied_first_recorded_stake_of_other_validators_gen": implied_first,
        "implied_small_changes_read_as_deposits_gen": implied_small,
        "exited_gen_from_stake_economics_validator_not_in_file": st["exited_GEN"],
        "implied_total_gen": implied_total,
        "difference_gen": implied_total - st["deposits_GEN"],
    }
    write_csv("deposit_check.csv", ["deployment", "item", "gen"],
              [[DEPLOYMENT, k, v] for k, v in deposit_check.items()])

    # bans recorded by the earlier study: "epochs a-b" = banned in epochs a..b-1.
    # In every case in this data a validator banned in epoch e has no reward at the prime of e+1.
    ban_reward_epochs = {}
    for s in st["slashes"]:
        b = s.get("ban")
        if b:
            m = _re.search(r"epochs (\d+)-(\d+)", b)
            for v in s["validators"]:
                ban_reward_epochs.setdefault(v, set()).update(range(int(m.group(1)) + 1, int(m.group(2)) + 1))

    # ---- 3. inequality per epoch ---------------------------------------------
    ineq = []
    ineq_by_epoch = {}
    for e in epochs:
        earners = [v for v in names if reward[v][e] > 0]
        registered = [v for v in names if stake[v][e] > 0]
        xs = [reward[v][e] for v in earners]
        xs_all = [reward[v][e] for v in registered]
        n = len(xs)
        k10 = max(1, int(math.ceil(n / 10.0)))
        labs = sum(reward[v][e] for v in earners if group_of(v) == "Labs-named")
        # counterfactual rules applied to the same earners, stake two epochs back
        lag = [stake[v][e - 2] for v in earners] if e - 2 in epochs else None
        lag_ok = lag is not None and all(x > 0 for x in lag)
        row = {
            "deployment": DEPLOYMENT, "epoch": e, "pool_gen": sum(xs),
            "validators_with_stake": len(registered), "validators_with_reward": n,
            "gini_earners": gini(xs), "gini_all_registered": gini(xs_all),
            "top_decile_n": k10, "top_decile_share": top_share(xs, k10),
            "top_decile_equal_split_share": k10 / n,
            "top10_share": top_share(xs, 10) if n >= 10 else float("nan"),
            "hhi": hhi(xs), "equal_split_hhi": 1.0 / n, "nakamoto_gt_half": nakamoto(xs),
            "labs_named_earners": sum(1 for v in earners if group_of(v) == "Labs-named"),
            "labs_named_share": labs / sum(xs),
            "min_reward": min(xs), "median_reward": statistics.median(xs), "max_reward": max(xs),
            "max_over_min": max(xs) / min(xs),
            "gini_stake_all_registered": gini([stake[v][e] for v in registered]),
            "gini_if_linear_in_lagged_stake": gini(lag) if lag_ok else float("nan"),
            "gini_if_sqrt_lagged_stake_only": gini([math.sqrt(x) for x in lag]) if lag_ok else float("nan"),
        }
        ineq_by_epoch[e] = row
        ineq.append(row)
    # fixed population: validators with a reward in every epoch from 5 to the last
    panel = [v for v in names if all(reward[v][e] > 0 for e in epochs if e >= 5)]
    for r in ineq:
        e = r["epoch"]
        r["fixed_panel_validators"] = len(panel) if e >= 5 else 0
        r["gini_fixed_panel"] = gini([reward[v][e] for v in panel]) if e >= 5 else float("nan")
    cols = list(ineq[0].keys())
    write_csv("inequality_by_epoch.csv", cols,
              [[(round(r[c], 4) if isinstance(r[c], float) else r[c]) for c in cols] for r in ineq])

    # ---- 4. check of the derived rewards against flat + c*sqrt(lagged stake) -
    fit_rows = []
    for e in epochs:
        if e - 2 not in epochs:
            continue
        pts = [(math.sqrt(stake[v][e - 2]), reward[v][e]) for v in names
               if reward[v][e] > 0 and stake[v][e - 2] > 0]
        n = len(pts)
        mx = sum(p[0] for p in pts) / n
        my = sum(p[1] for p in pts) / n
        b = sum((p[0] - mx) * (p[1] - my) for p in pts) / sum((p[0] - mx) ** 2 for p in pts)
        a = my - b * mx
        rel = sorted(abs(a + b * p[0] - p[1]) / p[1] for p in pts)
        fit_rows.append([DEPLOYMENT, e, n, round(a, 1), round(b, 4), round(a * n / sum(p[1] for p in pts), 4),
                         round(statistics.median(rel), 5), round(rel[-1], 5)])
    write_csv("formula_check.csv",
              ["deployment", "epoch", "validators", "flat_gen_per_validator", "coefficient_on_sqrt_stake_two_epochs_back",
               "flat_share_of_pool", "median_relative_error", "max_relative_error"], fit_rows)

    # ---- 5. cumulative rewards, epochs 3-10 ----------------------------------
    cum = {v: sum(reward[v][e] for e in epochs) for v in names}
    first_earn = {v: next((e for e in epochs if reward[v][e] > 0), None) for v in names}
    first_stake = {v: next((e for e in epochs if stake[v][e] > 0), None) for v in names}
    total = sum(cum.values())
    order = sorted(names, key=lambda v: -cum[v])
    write_csv("cumulative_by_validator.csv",
              ["deployment", "validator", "group", "first_epoch_with_stake_in_file", "first_epoch_with_reward",
               "epochs_with_reward", "cumulative_reward_gen", "share_of_all_rewards", "stake_at_epoch_10_gen",
               "reward_share_of_final_stake", "seats_epochs_3_to_10"],
              [[DEPLOYMENT, v, group_of(v), first_stake[v], first_earn[v],
                sum(1 for e in epochs if reward[v][e] > 0), cum[v], round(cum[v] / total, 5), stake[v][10],
                round(cum[v] / stake[v][10], 4), sum(seats[v].values())] for v in order])
    cum_xs = [cum[v] for v in names if cum[v] > 0]
    k10c = int(math.ceil(len(cum_xs) / 10.0))
    cohort = {}
    for v in names:
        cohort.setdefault(first_earn[v], []).append(v)
    cohort_rows = []
    for c in sorted(cohort, key=lambda x: (x is None, x)):
        vs = cohort[c]
        tot_c = sum(cum[v] for v in vs)
        cohort_rows.append([DEPLOYMENT, c, len(vs), sum(1 for v in vs if group_of(v) == "Labs-named"),
                            tot_c, round(tot_c / total, 4), round(len(vs) / len(names), 4),
                            int(statistics.median([cum[v] for v in vs])),
                            int(statistics.median([stake[v][10] for v in vs]))])
    write_csv("cohorts_by_first_reward_epoch.csv",
              ["deployment", "first_epoch_with_reward", "validators", "of_which_labs_named", "cumulative_reward_gen",
               "share_of_all_rewards", "share_of_validators", "median_cumulative_reward_gen",
               "median_stake_at_epoch_10_gen"], cohort_rows)

    def lorenz(xs, label):
        xs = sorted(xs)
        tot = float(sum(xs))
        acc = 0.0
        out = [[DEPLOYMENT, label, 0, 0.0, 0.0]]
        for i, x in enumerate(xs, 1):
            acc += x
            out.append([DEPLOYMENT, label, i, round(i / len(xs), 4), round(acc / tot, 4)])
        return out
    last = epochs[-1]
    lz = lorenz([reward[v][last] for v in names if reward[v][last] > 0], "reward credited at epoch %d" % last)
    lz += lorenz(cum_xs, "cumulative reward, epochs 3-10")
    lz += lorenz([stake[v][last] for v in names if stake[v][last] > 0], "stake at epoch %d" % last)
    write_csv("lorenz.csv", ["deployment", "series", "validators_from_smallest", "cumulative_share_of_validators",
                             "cumulative_share_of_quantity"], lz)

    # ---- 5b. waiting for a first reward, and epochs with stake but no reward ---
    first_seat = {v: next((e for e in epochs if seats[v][e] > 0), None) for v in names}
    wait_rows = []
    for v in order:
        wait_rows.append([DEPLOYMENT, v, group_of(v), first_stake[v], first_seat[v], first_earn[v],
                          (first_earn[v] - first_seat[v]) if first_seat[v] and first_earn[v] else "",
                          (first_earn[v] - first_stake[v]) if first_earn[v] else "",
                          "yes" if first_stake[v] == epochs[0] else "no"])
    write_csv("first_reward_wait.csv",
              ["deployment", "validator", "group", "first_epoch_with_stake_in_file", "first_epoch_with_seats",
               "first_epoch_with_reward", "epochs_from_first_seats_to_first_reward",
               "epochs_from_first_stake_in_file_to_first_reward", "stake_already_present_at_first_epoch_in_file"],
              wait_rows)
    # validators whose join is visible inside the file (stake 0 at epoch 3)
    seen_join = [v for v in names if first_stake[v] > epochs[0] and first_earn[v]]
    wait_hist = {}
    for v in seen_join:
        k = first_earn[v] - first_stake[v]
        wait_hist[k] = wait_hist.get(k, 0) + 1
    seat_to_reward = {}
    for v in names:
        # the seven that earned at epoch 3 are left out: their first seats predate the file
        if first_seat[v] and first_earn[v] and first_earn[v] > epochs[0]:
            k = first_earn[v] - first_seat[v]
            seat_to_reward[k] = seat_to_reward.get(k, 0) + 1
    zero_rows = []
    for v in names:
        for e in epochs:
            if e >= 5 and stake[v][e] > 0 and reward[v][e] == 0:
                why = "before first reward" if (first_earn[v] is None or e < first_earn[v]) else "after first reward"
                zero_rows.append([DEPLOYMENT, v, e, stake[v][e], seats[v][e], why,
                                  round(slash.get((v, e), 0.0), 4),
                                  "yes" if e in ban_reward_epochs.get(v, ()) else "no"])
    write_csv("stake_without_reward.csv",
              ["deployment", "validator", "epoch", "stake_after_prime_gen", "seats_5_validator_proposals",
               "timing", "slash_applied_gen", "prime_follows_an_epoch_in_which_it_was_banned"], zero_rows)

    # ---- 6. return on stake ---------------------------------------------------
    yrows = []
    ysum = {}
    for e in epochs:
        if e - 2 not in epochs:
            continue
        for g in ("Labs-named", "outside", "all"):
            vs = [v for v in names if reward[v][e] > 0 and stake[v][e - 2] > 0 and (g == "all" or group_of(v) == g)]
            if not vs:
                continue
            y2 = [reward[v][e] / stake[v][e - 2] for v in vs]
            y1 = [reward[v][e] / stake[v][e - 1] for v in vs]
            row = [DEPLOYMENT, e, g, len(vs), int(statistics.median([stake[v][e - 2] for v in vs])),
                   int(statistics.median([reward[v][e] for v in vs])),
                   round(min(y2), 4), round(statistics.median(y2), 4), round(max(y2), 4),
                   round(statistics.median(y1), 4)]
            yrows.append(row)
            ysum[(e, g)] = row
    write_csv("yield_by_epoch_group.csv",
              ["deployment", "epoch", "group", "validators", "median_stake_two_epochs_back_gen", "median_reward_gen",
               "min_reward_over_stake_two_epochs_back", "median_reward_over_stake_two_epochs_back",
               "max_reward_over_stake_two_epochs_back", "median_reward_over_stake_one_epoch_back"], yrows)

    # ---- 7. break-even --------------------------------------------------------
    last_earn = {v: reward[v][last] for v in names if reward[v][last] > 0}
    pool_last = sum(last_earn.values())
    profiles = [
        ("smallest reward", min(last_earn, key=last_earn.get)),
        ("median reward", sorted(last_earn, key=last_earn.get)[len(last_earn) // 2]),
        ("largest reward", max(last_earn, key=last_earn.get)),
    ]
    # Unit-free: a validator with share s of the pool covers a cost C when the pool is
    # worth C / s over the same period. No price and no cost figure is used.
    be = []
    be_summary = {}
    for label, v in profiles:
        r = last_earn[v]
        share = r / pool_last
        be.append([DEPLOYMENT, last, label, v, r, round(share, 5), round(1.0 / share, 1)])
        be_summary[label] = {"validator": v, "reward_gen_per_epoch": r, "share_of_pool": round(share, 5),
                             "pool_value_over_this_validators_cost_at_break_even": round(1.0 / share, 1)}
    write_csv("breakeven.csv",
              ["deployment", "epoch", "profile", "validator", "reward_gen_per_epoch", "share_of_validator_pool",
               "pool_value_over_this_validators_cost_at_break_even"], be)

    # reward and return at the last epoch by first-reward cohort (launch cohort = first reward at epoch 3)
    def cohort_label(v):
        fe = first_earn[v]
        return ("launch cohort (first reward at epoch 3)" if fe == 3 else
                "first reward at epoch 5" if fe == 5 else "first reward at epoch 6 or later")
    co_rows = []
    co_summary = {}
    for lab in ("launch cohort (first reward at epoch 3)", "first reward at epoch 5", "first reward at epoch 6 or later"):
        vs = [v for v in last_earn if cohort_label(v) == lab]
        lagst = [stake[v][last - 2] for v in vs if stake[v][last - 2] > 0]
        ys = [reward[v][last] / stake[v][last - 2] for v in vs if stake[v][last - 2] > 0]
        row = [DEPLOYMENT, last, lab, len(vs), sum(1 for v in vs if group_of(v) == "Labs-named"),
               int(statistics.median(lagst)), int(statistics.median([last_earn[v] for v in vs])),
               round(statistics.median(ys), 4), round(sum(last_earn[v] for v in vs) / pool_last, 4),
               round(len(vs) / len(last_earn), 4)]
        # per eligible epoch: an epoch counts for a validator from its first reward on
        n_el = [sum(1 for e in epochs if e >= first_earn[v]) for v in vs]
        per_el = [cum[v] / n for v, n in zip(vs, n_el)]
        n_el5 = [sum(1 for e in epochs if e >= max(5, first_earn[v])) for v in vs]
        per_el5 = [sum(reward[v][e] for e in epochs if e >= 5) / n for v, n in zip(vs, n_el5)]
        row += [statistics.median(n_el), int(statistics.median(per_el)), int(statistics.median(per_el5)),
                int(statistics.median([cum[v] for v in vs])), round(sum(cum[v] for v in vs) / total, 4)]
        co_rows.append(row)
        co_summary[lab] = {"validators": row[3], "labs_named": row[4], "median_stake_two_epochs_back": row[5],
                           "median_reward": row[6], "median_return": row[7], "share_of_pool": row[8],
                           "share_of_earners": row[9], "median_eligible_epochs": row[10],
                           "median_reward_per_eligible_epoch": row[11],
                           "median_reward_per_eligible_epoch_from_epoch_5": row[12],
                           "median_cumulative_reward": row[13], "share_of_cumulative_rewards": row[14]}
    write_csv("cohorts_at_latest_epoch.csv",
              ["deployment", "epoch", "cohort", "validators", "of_which_labs_named", "median_stake_two_epochs_back_gen",
               "median_reward_gen", "median_reward_over_stake_two_epochs_back", "share_of_pool", "share_of_earners",
               "median_eligible_epochs_from_first_reward", "median_reward_per_eligible_epoch_gen",
               "median_reward_per_eligible_epoch_epochs_5_to_10_gen", "median_cumulative_reward_gen",
               "share_of_cumulative_rewards"],
              co_rows)

    # workload behind the cost: seats per epoch for outside validators, full epochs 5-9
    seat_obs = [seats[v][e] for v in names for e in (5, 6, 7, 8, 9)
                if group_of(v) == "outside" and reward[v][e] > 0 and seats[v][e] > 0]
    seat_obs_l = [seats[v][e] for v in names for e in (5, 6, 7, 8, 9)
                  if group_of(v) == "Labs-named" and seats[v][e] > 0]

    # ---- 8. bootstrap of the Gini (validators resampled with replacement) ----
    rng = random.Random(SEED)
    boot_rows = []
    boot = {}
    for label, xs in (("reward credited at epoch %d" % last, list(last_earn.values())),
                      ("cumulative reward, epochs 3-10", cum_xs),
                      ("stake at epoch %d" % last, [stake[v][last] for v in names if stake[v][last] > 0])):
        n = len(xs)
        gs = sorted(gini([xs[rng.randrange(n)] for _ in range(n)]) for _ in range(BOOT))
        lo, hi = gs[int(0.025 * BOOT)], gs[int(0.975 * BOOT) - 1]
        boot_rows.append([DEPLOYMENT, label, n, round(gini(xs), 4), round(lo, 4), round(hi, 4), BOOT, SEED])
        boot[label] = [round(gini(xs), 4), round(lo, 4), round(hi, 4)]
    write_csv("gini_bootstrap.csv",
              ["deployment", "series", "validators", "gini", "bootstrap_2.5pct", "bootstrap_97.5pct", "resamples", "seed"],
              boot_rows)

    # ---- 9. fees next to inflation --------------------------------------------
    fee_total_gen = fee["settlement"]["total_GEN"]
    rewards_total = sum(pool.values())
    seats_last_full = {v: seats[v][9] for v in names if seats[v][9] > 0}

    # ---- summary ---------------------------------------------------------------
    e10 = ineq_by_epoch[last]
    summary = {
        "deployment": DEPLOYMENT,
        "note": "Every figure is Bradbury only. Derived from ../stake-economics/data (stake per validator per epoch, "
                "reward pool per epoch, slashes), ../fee-split/data and ../three-deployments/data. No chain access.",
        "inputs": {
            "validators_in_stake_file": len(names),
            "validators_registered_per_three_deployments_snapshot": snap["validators"],
            "epochs": epochs,
            "validator_epochs_with_stake": sum(1 for v in names for e in epochs if stake[v][e] > 0),
            "validator_epochs_with_reward": sum(1 for v in names for e in epochs if reward[v][e] > 0),
            "epoch_min_duration_s": snap["epochMinDuration_s"],
            "delegated_gen": snap["delegated_GEN"],
        },
        "assumptions": {
            "labs_deposit_gen": LABS_DEPOSIT, "small_change_threshold_gen": SMALL_CHANGE_GEN,
            "epochs_per_month_if_one_epoch_a_day": EPOCHS_PER_MONTH,
            "bootstrap_resamples": BOOT, "seed": SEED,
        },
        "reconciliation": {
            "max_abs_difference_share": max_recon,
            "by_epoch": {str(r[1]): {"pool_from_events": r[2], "sum_derived": r[3], "difference": r[4]} for r in recon},
            "total_pool_from_events": rewards_total,
            "total_derived": total,
            "small_changes_not_counted": len(small),
            "small_changes_not_counted_total_gen": int(round(sum(r[6] for r in small))),
            "unexplained_decreases": len(decreases),
            "deposit_check": deposit_check,
        },
        "inequality_by_epoch": {str(r["epoch"]): {k: r4(v) if isinstance(v, float) else v
                                                  for k, v in r.items() if k not in ("deployment", "epoch")}
                                for r in ineq},
        "formula_check": {str(r[1]): {"validators": r[2], "flat_gen": r[3], "flat_share_of_pool": r[5],
                                      "median_rel_error": r[6], "max_rel_error": r[7]} for r in fit_rows},
        "latest_epoch": {
            "epoch": last, "earners": e10["validators_with_reward"], "pool_gen": e10["pool_gen"],
            "min": {"validator": min(last_earn, key=last_earn.get), "reward_gen": min(last_earn.values())},
            "median_reward_gen": statistics.median(last_earn.values()),
            "max": {"validator": max(last_earn, key=last_earn.get), "reward_gen": max(last_earn.values())},
            "p10_reward_gen": round(pct(list(last_earn.values()), 0.10)),
            "p90_reward_gen": round(pct(list(last_earn.values()), 0.90)),
            "gini": r4(e10["gini_earners"]), "gini_all_staked": r4(e10["gini_all_registered"]),
            "gini_fixed_panel": r4(e10["gini_fixed_panel"]), "fixed_panel_validators": len(panel),
            "top_decile_n": e10["top_decile_n"],
            "top_decile_share": r4(e10["top_decile_share"]),
            "top_decile_equal_split_share": r4(e10["top_decile_equal_split_share"]),
            "labs_named_share": r4(e10["labs_named_share"]),
            "labs_named_share_of_earners": r4(e10["labs_named_earners"] / e10["validators_with_reward"]),
            "labs_named_share_of_stake": r4(sum(stake[v][last] for v in names if group_of(v) == "Labs-named")
                                           / sum(stake[v][last] for v in names)),
            "validators_registered_without_reward": sorted(v for v in names if stake[v][last] > 0 and reward[v][last] == 0),
        },
        "cumulative_epochs_3_to_10": {
            "total_gen": total, "recipients": len(cum_xs), "gini": r4(gini(cum_xs)),
            "top_decile_n": k10c, "top_decile_share": r4(top_share(cum_xs, k10c)),
            "top_decile_equal_split_share": r4(k10c / len(cum_xs)),
            "top_7_share": r4(top_share(cum_xs, 7)),
            "labs_named_share": r4(sum(cum[v] for v in names if group_of(v) == "Labs-named") / total),
            "labs_named_validators": sum(1 for v in names if group_of(v) == "Labs-named"),
            "epochs_3_and_4_total_gen": sum(reward[v][3] + reward[v][4] for v in names),
            "epochs_3_and_4_share_of_total": r4((sum(reward[v][3] + reward[v][4] for v in names)) / total),
            "epochs_3_and_4_recipients": sum(1 for v in names if reward[v][3] + reward[v][4] > 0),
            "max_gen": max(cum_xs), "median_gen": statistics.median(cum_xs), "min_gen": min(cum_xs),
            "max_over_median": r4(max(cum_xs) / statistics.median(cum_xs)),
            "cohorts": {str(r[1]): {"validators": r[2], "labs_named": r[3], "share_of_all_rewards": r[5],
                                    "share_of_validators": r[6], "median_cumulative_gen": r[7]} for r in cohort_rows},
        },
        "waiting": {
            "validators_whose_first_stake_is_after_epoch_3": len(seen_join),
            "epochs_from_first_stake_to_first_reward": {str(k): wait_hist[k] for k in sorted(wait_hist)},
            "epochs_from_first_seats_to_first_reward_excluding_epoch_3_earners":
                {str(k): seat_to_reward[k] for k in sorted(seat_to_reward)},
            "validator_epochs_with_stake_and_no_reward_epochs_5_to_10": len(zero_rows),
            "of_which_before_first_reward": sum(1 for r in zero_rows if r[5] == "before first reward"),
            "of_which_after_first_reward": [[r[1], r[2]] for r in zero_rows if r[5] == "after first reward"],
            "validator_epochs_with_stake_epochs_5_to_10": sum(1 for v in names for e in epochs if e >= 5 and stake[v][e] > 0),
        },
        "minimum_stake_case": (lambda v, peers: {
            "validator": v, "stake_by_epoch": {str(e): stake[v][e] for e in epochs},
            "validator_minimum_gen": snap["validatorMinStake_GEN"],
            "epochs_below_minimum": [e for e in epochs if 0 < stake[v][e] < snap["validatorMinStake_GEN"]],
            "slash_gen": round(sum(a for (n, _), a in slash.items() if n == v), 3),
            "cumulative_reward_gen": cum[v],
            "peers_with_42000_at_epoch_3": {p: cum[p] for p in peers},
            "stake_that_stays_at_minimum_after_three_strikes_gen":
                int(math.ceil(snap["validatorMinStake_GEN"] / (1 - 3 * 0.008))),
            "shortfall_against_peers_gen": int(statistics.median([cum[p] for p in peers])) - cum[v],
            "shortfall_over_slash": round((statistics.median([cum[p] for p in peers]) - cum[v])
                                          / sum(a for (n, _), a in slash.items() if n == v), 1),
            # split of the shortfall by the epoch of the missed reward (peer median reward in that epoch)
            "reward_epochs_following_a_banned_epoch": sorted(ban_reward_epochs.get(v, ())),
            "peer_reward_in_reward_epochs_following_a_banned_epoch_gen":
                int(sum(statistics.median([reward[p][e] for p in peers]) for e in ban_reward_epochs.get(v, ()))),
            "unrewarded_epochs_after_the_ban": [e for e in epochs if e >= 5 and reward[v][e] == 0
                                                and e not in ban_reward_epochs.get(v, ())],
            "peer_reward_in_unrewarded_epochs_after_the_ban_gen":
                int(sum(statistics.median([reward[p][e] for p in peers]) for e in epochs
                        if e >= 5 and reward[v][e] == 0 and e not in ban_reward_epochs.get(v, ()))),
            "peer_reward_minus_own_in_epochs_it_earned_gen":
                int(sum(statistics.median([reward[p][e] for p in peers]) - reward[v][e]
                        for e in epochs if reward[v][e] > 0)),
            "after_ban_part_over_slash": round(
                sum(statistics.median([reward[p][e] for p in peers]) for e in epochs
                    if e >= 5 and reward[v][e] == 0 and e not in ban_reward_epochs.get(v, ()))
                / sum(a for (n, _), a in slash.items() if n == v), 1),
            "seats_by_epoch": {str(e): seats[v][e] for e in epochs},
            "banned_validators_that_stayed_above_minimum_first_reward_epoch":
                {p: first_earn[p] for p in names if p != v and ban_reward_epochs.get(p)
                 and all(stake[p][e] >= snap["validatorMinStake_GEN"] for e in epochs if stake[p][e] > 0)
                 and max(ban_reward_epochs[p]) < epochs[-1]},
        })("Nodes.Guru", [n for n in names if stake[n][3] == 42000]),
        "yield": {"%d|%s" % k: {"validators": r[3], "median_stake_two_epochs_back": r[4], "median_reward": r[5],
                                "min": r[6], "median": r[7], "max": r[8], "median_on_stake_one_epoch_back": r[9]}
                  for k, r in ysum.items()},
        "breakeven": be_summary,
        "cohorts_at_latest_epoch": co_summary,
        "breakeven_median_validators_equivalent": round(pool_last / statistics.median(last_earn.values()), 1),
        "workload": {
            "outside_seats_per_epoch_epochs_5_to_9": {"validator_epochs": len(seat_obs),
                                                      "median": statistics.median(seat_obs),
                                                      "p10": round(pct(seat_obs, 0.1)), "p90": round(pct(seat_obs, 0.9))},
            "labs_named_seats_per_epoch_epochs_5_to_9": {"validator_epochs": len(seat_obs_l),
                                                         "median": statistics.median(seat_obs_l)},
            "median_outside_seats_per_month_if_one_epoch_a_day": round(statistics.median(seat_obs) * EPOCHS_PER_MONTH),
        },
        "gini_bootstrap": boot,
        "fees": {
            "all_fee_buckets_settled_gen": fee_total_gen,
            "settled_transactions": fee["settlement"]["txs"],
            "validator_fee_units": fee["units"]["validators"],
            "inflation_rewards_gen_epochs_3_to_10": rewards_total,
            "fees_over_inflation_rewards_upper_bound": float("%.3g" % (fee_total_gen / rewards_total)),
            "seat_gini_epoch_9_proxy_for_fee_income": r4(gini(list(seats_last_full.values()))),
            "seat_gini_epoch_9_validators": len(seats_last_full),
        },
    }
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, ensure_ascii=False)

    # ---- console ----------------------------------------------------------------
    print("Reconciliation (pool from events vs sum of derived rewards):")
    for r in recon:
        print("  epoch %2d  pool %7d  derived %7d  diff %+d  registered %d  earning %d" % (r[1], r[2], r[3], r[4], r[6], r[7]))
    print("Inequality by epoch (earners): epoch, n, gini, top-decile share, Labs-named share, max/min")
    for r in ineq:
        print("  %2d  %2d  %.3f  %.3f  %.3f  %.2f   | gini stake %.3f  linear %s  sqrt-only %s" % (
            r["epoch"], r["validators_with_reward"], r["gini_earners"], r["top_decile_share"], r["labs_named_share"],
            r["max_over_min"], r["gini_stake_all_registered"],
            r4(r["gini_if_linear_in_lagged_stake"]), r4(r["gini_if_sqrt_lagged_stake_only"])))
    print("Cumulative:", json.dumps(summary["cumulative_epochs_3_to_10"])[:900])
    print("Latest:", json.dumps(summary["latest_epoch"]))
    print("Break-even:", json.dumps(be_summary, indent=0))
    print("Bootstrap:", boot)
    print("Small changes not counted:", small, "Unexplained decreases:", decreases)
    print("Deposit check:", deposit_check)
    print("Minimum-stake case:", json.dumps(summary["minimum_stake_case"]))
    print("Formula check:", fit_rows)
    print("Waiting:", json.dumps(summary["waiting"]))
    print("Workload:", summary["workload"], "Fees:", summary["fees"])


if __name__ == "__main__":
    main()
