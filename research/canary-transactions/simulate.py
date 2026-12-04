#!/usr/bin/env python3
"""Canary-transaction detection model for GenLayer (Bradbury figures).

Reads only files already in this repository, computes exact binomial
detection and false-positive probabilities, and writes data/*.csv and
data/summary.json. No chain access. Deterministic: the only random numbers
are in the Monte Carlo cross-check and the longitudinal simulation, both
seeded with SEED.

Run:  python3 simulate.py
"""
import csv
import json
import math
import os
import statistics

try:
    import numpy as np
except ImportError:  # the exact results do not need numpy
    np = None

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
OUT = os.path.join(HERE, "data")
SEED = 20261203

# ----------------------------------------------------------------------------
# Proposed defaults (the specification's named parameters)
# ----------------------------------------------------------------------------
CANARY_WINDOW_EPOCHS = 3      # W: scoring window
CANARY_MISS_THRESHOLD = 3     # K: misses needed for a flag (same count as the idleness ban)
CANARY_MISS_RATE_MIN = 0.5    # R: misses / scored canary seats needed for a flag
TESTED_SEATS = 4              # committee of 5 minus the leader, who is not tested

# ----------------------------------------------------------------------------
# Inputs
# ----------------------------------------------------------------------------
def load_json(*parts):
    with open(os.path.join(RESEARCH, *parts)) as f:
        return json.load(f)


def load_csv(*parts):
    with open(os.path.join(RESEARCH, *parts)) as f:
        return list(csv.DictReader(f))


vi = load_json("vote-independence", "data", "stats.json")
rel = load_json("validator-reliability", "data", "bradbury.json")
fee = load_json("fee-split", "data", "stats.json")
am_ret = load_csv("speed-vs-dissent", "data", "against_majority_retired.csv")
am_bra = load_csv("speed-vs-dissent", "data", "against_majority_bradbury.csv")

ROUNDS_5 = vi["bradbury"]["rounds"]             # 4,945 five-validator rounds
SEATS_5 = vi["bradbury"]["seats"]               # 24,725
TIMEOUT_RATE = vi["bradbury"]["timeout"]["rate"]
DISAGREE_RATE_5 = vi["bradbury"]["disagree"]["rate"]

# Full epochs only (epoch 10 is partial). Second number of each pair is the
# count of transactions with a validator payout in that epoch.
tx_by_epoch = {int(e): v for e, v in fee["rule_exact_by_epoch"].items()}
full_epochs = [e for e in sorted(tx_by_epoch) if e != 10]
tx_full = [tx_by_epoch[e][1] for e in full_epochs]
TX_PER_EPOCH = sum(tx_full) / len(tx_full)
# the second numbers must add up to the study's count of paying transactions
assert sum(v[1] for v in tx_by_epoch.values()) == fee["txs_with_payouts"]
# Disagree votes per five-seat Bradbury round: rounds with 0, 1, ..., 5 disagree votes
DISAGREE_ROUNDS_BY_COUNT = vi["bradbury"]["disagree"]["rounds_by_count_0_to_5"]
assert sum(DISAGREE_ROUNDS_BY_COUNT) == ROUNDS_5

# Numbers that exist only in README text, not in a data file.
README_FACTS = {
    "svd_complete_rounds_bradbury": (4975, "speed-vs-dissent/README.md TL;DR table"),
    "svd_seats_bradbury": (24957, "speed-vs-dissent/README.md TL;DR table"),
    "svd_disagree_votes_bradbury": (262, "speed-vs-dissent/README.md TL;DR table"),
    "svd_majority_disagree_rounds_bradbury": (37, "speed-vs-dissent/README.md TL;DR item 5"),
    "svd_five_seat_rounds_bradbury": (4944, "speed-vs-dissent/README.md, 'Dissent arrives late'"),
    "svd_single_round_disagree_votes": (74, "speed-vs-dissent/README.md, 'Where GenLayer differs'"),
    "svd_single_round_disagree_votes_in_minority": (65, "speed-vs-dissent/README.md payment table"),
    "svd_always_agree_votes": (806, "speed-vs-dissent/README.md, 'A validator that never disagreed'"),
    "validators_bradbury": (48, "committee-capture/README.md 'Stake table'; staking-events/README.md"),
    "min_stake_gen": (42000, "committee-capture/README.md (documented validator minimum)"),
    "idleness_slash_share_of_self_stake": (0.008, "three-strikes/README.md section 4 (1% of stake, 80% from self-stake)"),
    "labs_group_expected_seat_share_model": (0.318, "committee-capture/README.md TL;DR table (sqrt-stake model, 11 'GenLayer Labs N' validators)"),
}
F = {k: v[0] for k, v in README_FACTS.items()}

ALWAYS_AGREE = "6d3fc241dbb3a8f1b467f2dfde57a7d227803a58"


# ----------------------------------------------------------------------------
# Exact binomial helpers
# ----------------------------------------------------------------------------
def log_pmf(n, k, p):
    if p <= 0.0:
        return 0.0 if k == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if k == n else -math.inf
    return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
            + k * math.log(p) + (n - k) * math.log1p(-p))


def pmf(n, k, p):
    return math.exp(log_pmf(n, k, p))


def sf(n, k, p):
    """P(X >= k), X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return max(0.0, 1.0 - sum(pmf(n, j, p) for j in range(k)))


def flag_prob(n_canaries, seat_p, miss_q, k=CANARY_MISS_THRESHOLD, rate_min=None):
    """P(flag) for one validator over a window.

    n_canaries : canary rounds in the window
    seat_p     : P(the validator holds a scored canary seat in a given canary)
    miss_q     : P(it votes agree | it holds a scored canary seat)
    Rule A (rate_min None): misses >= k.
    Rule B: misses >= k and misses / scored seats >= rate_min.
    """
    if rate_min is None:
        # thinning: misses ~ Binomial(n_canaries, seat_p * miss_q)
        return sf(n_canaries, k, seat_p * miss_q)
    total = 0.0
    mean = n_canaries * seat_p
    sd = math.sqrt(max(mean * (1 - seat_p), 1e-12))
    n_hi = min(n_canaries, int(mean + 14 * sd + 40))
    for n in range(k, n_hi + 1):
        pn = pmf(n_canaries, n, seat_p)
        if pn < 1e-18:
            continue
        need = max(k, math.ceil(rate_min * n - 1e-12))
        total += pn * sf(n, need, miss_q)
    return total


def canaries_needed(seat_p, target, window, k):
    """Smallest whole number of canaries per epoch so that an always-agree
    validator collects >= k scored canary seats within `window` epochs with
    probability >= target."""
    c = 1
    while sf(c * window, k, seat_p) < target:
        c += 1
        if c > 100000:
            return None
    return c


def write_csv(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def r6(x):
    return float(f"{x:.6g}")


# ----------------------------------------------------------------------------
def main():
    os.makedirs(OUT, exist_ok=True)
    summary = {
        "note": "All figures are outputs of simulate.py. Model, not measurement.",
        "seed": SEED,
        "defaults": {
            "CANARY_WINDOW_EPOCHS": CANARY_WINDOW_EPOCHS,
            "CANARY_MISS_THRESHOLD": CANARY_MISS_THRESHOLD,
            "CANARY_MISS_RATE_MIN": CANARY_MISS_RATE_MIN,
            "tested_seats_per_canary": TESTED_SEATS,
        },
    }

    # ---- inputs -------------------------------------------------------------
    inputs = [
        ("five_validator_rounds_bradbury", ROUNDS_5, "vote-independence/data/stats.json"),
        ("five_validator_seats_bradbury", SEATS_5, "vote-independence/data/stats.json"),
        ("timeout_share_of_seats_bradbury", TIMEOUT_RATE, "vote-independence/data/stats.json"),
        ("disagree_share_of_seats_bradbury_5seat", DISAGREE_RATE_5, "vote-independence/data/stats.json"),
        ("transactions_per_full_epoch_mean_epochs_2_to_9", round(TX_PER_EPOCH, 3),
         "fee-split/data/stats.json rule_exact_by_epoch"),
        ("transactions_per_full_epoch_min", min(tx_full), "fee-split/data/stats.json"),
        ("transactions_per_full_epoch_max", max(tx_full), "fee-split/data/stats.json"),
        ("validator_fee_units_paid", fee["units"]["validators"], "fee-split/data/stats.json"),
        ("fee_units_burned", fee["units"]["burned"], "fee-split/data/stats.json"),
        ("time_unit_fees_wei_all_settled_txs", fee["settlement"]["time_unit_fees_wei"], "fee-split/data/stats.json"),
        ("settled_txs", fee["settlement"]["txs"], "fee-split/data/stats.json"),
        ("total_sender_cost_gen", fee["settlement"]["total_GEN"], "fee-split/data/stats.json"),
        ("five_seat_rounds_with_0_to_5_disagree_votes_bradbury",
         " ".join(str(x) for x in DISAGREE_ROUNDS_BY_COUNT),
         "vote-independence/data/stats.json bradbury.disagree.rounds_by_count_0_to_5"),
    ] + [(k, v[0], v[1]) for k, v in README_FACTS.items()]
    write_csv("inputs.csv", ["name", "value", "source"], inputs)

    # ---- per-validator seat probabilities (Bradbury) -------------------------
    rows = rel["rows"]  # name, seats, timeouts, raw %, solo, expected, excess, z
    vals = []
    for name, seats, timeouts, *_ in rows:
        vals.append({
            "name": name,
            "seats": seats,
            "timeouts": timeouts,
            "p_round": seats / ROUNDS_5,                       # P(seated in a given round)
            "timeout_rate": timeouts / seats,
            "labs": name.startswith("GenLayer Labs"),
        })
    outside = [v for v in vals if not v["labs"]]
    labs = [v for v in vals if v["labs"]]
    committee = SEATS_5 / ROUNDS_5
    tested_frac = TESTED_SEATS / committee                      # 4 of 5 seats are scored
    uniform_p = committee / F["validators_bradbury"]

    def med(xs):
        return statistics.median(xs)

    profiles = [
        ("least-seated tabled validator", min(v["p_round"] for v in vals)),
        ("median outside validator", med([v["p_round"] for v in outside])),
        ("equal-chance validator (5 of 48)", uniform_p),
        ("median GenLayer Labs validator", med([v["p_round"] for v in labs])),
    ]
    write_csv(
        "validator_seat_rates.csv",
        ["validator", "seats_5seat_rounds", "timeouts", "p_seated_per_round",
         "p_scored_canary_seat_per_canary", "timeout_rate", "name_group"],
        [[v["name"], v["seats"], v["timeouts"], r6(v["p_round"]),
          r6(v["p_round"] * tested_frac), r6(v["timeout_rate"]),
          "labs" if v["labs"] else "outside"] for v in vals])
    summary["traffic"] = {
        "transactions_per_full_epoch_mean": round(TX_PER_EPOCH, 1),
        "transactions_per_full_epoch_range": [min(tx_full), max(tx_full)],
        "full_epochs_used": full_epochs,
        "committee_size": committee,
        "scored_seats_per_canary": TESTED_SEATS,
        "tabled_validators": len(vals),
        "outside_validators": len(outside),
        "labs_validators": len(labs),
        "profiles_p_seated_per_round": {n: r6(p) for n, p in profiles},
        "profiles_p_scored_seat_per_canary": {n: r6(p * tested_frac) for n, p in profiles},
        "tabled_seats_total": sum(v["seats"] for v in vals),
        # committee-capture README: every committee in epochs 2 and 3 was all-Labs,
        # so outside validators earned their seats in the remaining rounds only
        "share_of_paying_txs_in_epochs_2_and_3": r6((tx_by_epoch[2][1] + tx_by_epoch[3][1]) / fee["txs_with_payouts"]),
        "outside_seat_rate_scale_if_epochs_2_and_3_excluded": r6(
            fee["txs_with_payouts"] / (fee["txs_with_payouts"] - tx_by_epoch[2][1] - tx_by_epoch[3][1])),
    }

    T = TX_PER_EPOCH

    # ---- (a) detection of an always-agree validator --------------------------
    rates = [0.005, 0.01, 0.02, 0.03, 0.05, 0.10, 0.20]
    windows = [1, 3, 5, 10]
    det_rows = []
    det = {}
    for pname, p_round in profiles:
        sp = p_round * tested_frac
        for r in rates:
            c = round(r * T)
            for w in windows:
                n = c * w
                d1 = sf(n, 1, sp)
                d3 = sf(n, CANARY_MISS_THRESHOLD, sp)
                det_rows.append([pname, r6(p_round), r, c, w, r6(n * sp), r6(d1), r6(d3)])
                det[(pname, r, w)] = (d1, d3)
    write_csv("detection_always_agree.csv",
              ["profile", "p_seated_per_round", "canary_rate_of_organic_rounds",
               "canaries_per_epoch", "window_epochs", "expected_scored_canary_seats",
               "p_at_least_1_miss", "p_flag_3_misses"], det_rows)
    mo = "median outside validator"
    summary["detection_always_agree"] = {
        f"{pn} | rate {r} | window {w}": {"p_at_least_1_miss": r6(det[(pn, r, w)][0]),
                                          "p_flag_3_misses": r6(det[(pn, r, w)][1])}
        for pn, _ in profiles for r in (0.01, 0.05, 0.10) for w in (1, 3)
    }

    # all-validator view at the default window: share of tabled validators with
    # detection >= 95 %
    cover_rows = []
    for r in rates:
        c = round(r * T)
        for w in windows:
            ps = [sf(c * w, CANARY_MISS_THRESHOLD, v["p_round"] * tested_frac) for v in vals]
            cover_rows.append([r, c, w, r6(min(ps)), r6(med(ps)), r6(max(ps)),
                               sum(p >= 0.95 for p in ps), len(ps)])
    write_csv("detection_coverage.csv",
              ["canary_rate", "canaries_per_epoch", "window_epochs", "min_p_flag",
               "median_p_flag", "max_p_flag", "validators_with_p_flag_ge_0.95",
               "validators"], cover_rows)
    summary["detection_coverage"] = {
        f"rate {r[0]} | window {r[2]}": {"min": r[3], "median": r[4], "max": r[5],
                                          "validators_ge_95pct": r[6], "of": r[7]}
        for r in cover_rows if r[0] in (0.01, 0.05, 0.10) and r[2] in (1, 3)
    }

    # partial laziness: validator checks a share of canaries, misses the rest
    lazy_rows = []
    sp_mo = dict(profiles)[mo] * tested_frac
    for lazy in (1.0, 0.75, 0.5, 0.25):
        for r in (0.05, 0.10):
            c = round(r * T)
            for w in (1, 3, 10):
                a = flag_prob(c * w, sp_mo, lazy, rate_min=None)
                b = flag_prob(c * w, sp_mo, lazy, rate_min=CANARY_MISS_RATE_MIN)
                lazy_rows.append([lazy, r, c, w, r6(a), r6(b)])
    write_csv("partial_laziness.csv",
              ["share_of_canaries_not_checked", "canary_rate", "canaries_per_epoch",
               "window_epochs", "p_flag_count_rule", "p_flag_count_and_rate_rule"], lazy_rows)
    summary["partial_laziness_median_outside"] = {
        f"lazy {x[0]} | rate {x[1]} | window {x[3]}": {"count_rule": x[4], "count_and_rate_rule": x[5]}
        for x in lazy_rows
    }

    # ---- (b) false positives for honest validators ---------------------------
    # empirical proxies for the honest miss rate, from speed-vs-dissent data
    def pooled(rows_, min_seats, exclude=()):
        a = d = 0
        for x in rows_:
            if x["validator"] in exclude:
                continue
            if int(x["seats_where_majority_of_others_dissent"]) < min_seats:
                continue
            a += int(x["agreed"])
            d += int(x["dissented"])
        return a, a + d

    ra, rn = pooled(am_ret, 15, exclude=(ALWAYS_AGREE,))
    ba, bn = pooled(am_bra, 0)
    q_ret = ra / rn
    q_bra = ba / bn
    aa = [x for x in am_ret if x["validator"] == ALWAYS_AGREE][0]
    per_val_q = []
    for x in am_ret:
        if x["validator"] == ALWAYS_AGREE:
            continue
        if int(x["seats_where_majority_of_others_dissent"]) < 15:
            continue
        cast = int(x["agreed"]) + int(x["dissented"])
        per_val_q.append((x["validator"], int(x["agreed"]), cast, int(x["agreed"]) / cast,
                          int(x["timeout_or_other"])))
    summary["honest_miss_proxies"] = {
        "retired_pooled_agree_when_majority_of_others_dissent": [ra, rn, r6(q_ret)],
        "retired_validators_in_pool": len(per_val_q),
        "retired_per_validator_range": [r6(min(p[3] for p in per_val_q)), r6(max(p[3] for p in per_val_q))],
        "retired_per_validator_median": r6(med([p[3] for p in per_val_q])),
        "bradbury_pooled_agree_when_majority_of_others_dissent": [ba, bn, r6(q_bra)],
        "bradbury_validators_in_pool": len(am_bra),
        "bradbury_max_such_seats_for_one_validator": max(int(x["seats_where_majority_of_others_dissent"]) for x in am_bra),
        "always_agree_validator_such_seats": [int(aa["agreed"]), int(aa["seats_where_majority_of_others_dissent"])],
        "source": "speed-vs-dissent/data/against_majority_*.csv",
        "caveat": "Organic disagreement rounds are not canaries; these are proxies, treated as upper-range values.",
    }

    q_grid = [("assumed 1%", 0.01), ("assumed 5%", 0.05), ("assumed 10%", 0.10),
              ("retired-network proxy", q_ret), ("Bradbury proxy", q_bra)]
    fp_rows, fp_sum_rows = [], []
    fp_sum = {}
    for r in (0.01, 0.03, 0.05, 0.10, 0.20):
        c = round(r * T)
        for w in (1, 3, 10):
            for qname, q in q_grid:
                pa, pb = [], []
                for v in vals:
                    sp = v["p_round"] * tested_frac * (1 - v["timeout_rate"])  # timeouts are not scored
                    a = flag_prob(c * w, sp, q, rate_min=None)
                    b = flag_prob(c * w, sp, q, rate_min=CANARY_MISS_RATE_MIN)
                    pa.append(a)
                    pb.append(b)
                    fp_rows.append([v["name"], r, c, w, qname, r6(q), r6(c * w * sp), r6(a), r6(b)])
                row = [r, c, w, qname, r6(q), r6(med(pa)), r6(max(pa)), r6(sum(pa)),
                       r6(med(pb)), r6(max(pb)), r6(sum(pb)), len(vals)]
                fp_sum_rows.append(row)
                fp_sum[(r, w, qname)] = row
    write_csv("false_positive_by_validator.csv",
              ["validator", "canary_rate", "canaries_per_epoch", "window_epochs",
               "honest_miss_rate_label", "honest_miss_rate", "expected_scored_canary_seats",
               "p_false_flag_count_rule", "p_false_flag_count_and_rate_rule"], fp_rows)
    write_csv("false_positive_summary.csv",
              ["canary_rate", "canaries_per_epoch", "window_epochs", "honest_miss_rate_label",
               "honest_miss_rate", "count_rule_median", "count_rule_max",
               "count_rule_expected_false_flags_per_window",
               "count_and_rate_rule_median", "count_and_rate_rule_max",
               "count_and_rate_rule_expected_false_flags_per_window", "validators"], fp_sum_rows)
    summary["false_positives"] = {
        f"rate {r} | window {w} | {qn}": {
            "honest_miss_rate": fp_sum[(r, w, qn)][4],
            "count_rule": {"median": fp_sum[(r, w, qn)][5], "max": fp_sum[(r, w, qn)][6],
                           "expected_false_flags": fp_sum[(r, w, qn)][7]},
            "count_and_rate_rule": {"median": fp_sum[(r, w, qn)][8], "max": fp_sum[(r, w, qn)][9],
                                    "expected_false_flags": fp_sum[(r, w, qn)][10]},
            "validators": fp_sum[(r, w, qn)][11]}
        for r in (0.05, 0.10) for w in (1, 3, 10) for qn, _ in q_grid
    }

    # each retired-network validator's own proxy rate, at the median outside
    # Bradbury seat rate (the two networks cannot be matched validator by validator)
    emp_rows = []
    for r in (0.05, 0.10):
        c = round(r * T)
        for addr, agreed, cast, q, to in per_val_q:
            b = flag_prob(c * CANARY_WINDOW_EPOCHS, sp_mo, q, rate_min=CANARY_MISS_RATE_MIN)
            a = flag_prob(c * CANARY_WINDOW_EPOCHS, sp_mo, q, rate_min=None)
            emp_rows.append([addr, agreed, cast, r6(q), r, c, CANARY_WINDOW_EPOCHS, r6(a), r6(b)])
    write_csv("false_positive_empirical_proxy.csv",
              ["retired_validator", "agreed_when_majority_of_others_dissent", "votes_cast",
               "proxy_miss_rate", "canary_rate", "canaries_per_epoch", "window_epochs",
               "p_false_flag_count_rule", "p_false_flag_count_and_rate_rule"], emp_rows)
    for r in (0.05, 0.10):
        sub = [e for e in emp_rows if e[4] == r]
        summary.setdefault("false_positive_empirical_proxy", {})[f"rate {r} | window {CANARY_WINDOW_EPOCHS}"] = {
            "validators": len(sub),
            "count_and_rate_rule_max": max(e[8] for e in sub),
            "count_and_rate_rule_expected_false_flags": r6(sum(e[8] for e in sub)),
            "count_rule_max": max(e[7] for e in sub),
            "count_rule_expected_false_flags": r6(sum(e[7] for e in sub)),
        }

    # sensitivity of the rate threshold R (median outside validator, default window)
    rs_rows = []
    for r in (0.05, 0.10):
        c = round(r * T)
        n_c = c * CANARY_WINDOW_EPOCHS
        for rmin in (0.0, 0.25, 0.34, 0.5, 0.75):   # 0.0 = count rule only
            row = [r, c, CANARY_WINDOW_EPOCHS, rmin]
            for q in (1.0, 0.75, 0.5, 0.25, q_bra, 0.10, q_ret, 0.05, 0.01):
                row.append(r6(flag_prob(n_c, sp_mo, q, rate_min=rmin if rmin > 0 else None)))
            rs_rows.append(row)
    write_csv("rate_threshold_sensitivity.csv",
              ["canary_rate", "canaries_per_epoch", "window_epochs", "miss_rate_min_R",
               "p_flag_always_agree", "p_flag_misses_75pct", "p_flag_misses_50pct",
               "p_flag_misses_25pct", "p_flag_honest_bradbury_proxy", "p_flag_honest_10pct",
               "p_flag_honest_retired_proxy", "p_flag_honest_5pct", "p_flag_honest_1pct"], rs_rows)
    summary["rate_threshold_sensitivity_median_outside"] = {
        f"rate {x[0]} | R={x[3]}": {
            "always_agree": x[4], "misses_75pct": x[5], "misses_50pct": x[6], "misses_25pct": x[7],
            "honest_bradbury_proxy": x[8], "honest_10pct": x[9], "honest_retired_proxy": x[10],
            "honest_5pct": x[11], "honest_1pct": x[12]} for x in rs_rows}

    # ---- (c) canaries per epoch needed --------------------------------------
    need_rows = []
    need = {}
    for pname, p_round in profiles:
        sp = p_round * tested_frac
        for k in (1, CANARY_MISS_THRESHOLD):
            for target in (0.95, 0.99):
                for w in (1, 3):
                    c = canaries_needed(sp, target, w, k)
                    need_rows.append([pname, r6(sp), k, target, w, c, r6(c / T), r6(100 * c / T)])
                    need[(pname, k, target, w)] = c
    write_csv("canaries_needed.csv",
              ["profile", "p_scored_seat_per_canary", "misses_required", "target_detection",
               "within_epochs", "canaries_per_epoch", "share_of_organic_rounds",
               "extra_rounds_pct_one_round_per_canary"], need_rows)
    summary["canaries_needed"] = {
        f"{pn} | k={k} | {int(t*100)}% | {w} epoch(s)": {
            "canaries_per_epoch": need[(pn, k, t, w)],
            "pct_of_organic_rounds": r6(100 * need[(pn, k, t, w)] / T)}
        for pn, _ in profiles for k in (1, CANARY_MISS_THRESHOLD) for t in (0.95, 0.99) for w in (1, 3)
    }
    # every tabled validator, 95 % within three epochs, three misses
    worst = max(canaries_needed(v["p_round"] * tested_frac, 0.95, 3, CANARY_MISS_THRESHOLD) for v in vals)
    summary["canaries_needed_all_tabled_validators_95pct_3_epochs_k3"] = {
        "canaries_per_epoch": worst, "pct_of_organic_rounds": r6(100 * worst / T)}

    # ---- (d) cost ------------------------------------------------------------
    # extra rounds = canaries x rounds each canary consumes (1 if it ends in one
    # round, more if a disagreeing majority triggers funded leader rotations)
    units_per_tx = fee["units"]["validators"] / fee["txs_with_payouts"]
    gen_per_tx = fee["settlement"]["total_GEN"] / fee["settlement"]["txs"]
    cost_rows = []
    for r in rates:
        c = round(r * T)
        for rounds_per in (1, 2, 3):
            extra = c * rounds_per
            cost_rows.append([r, c, rounds_per, extra, r6(100 * extra / T),
                              extra * TESTED_SEATS + extra,  # validator seats incl. leader
                              r6(c * rounds_per * units_per_tx), r6(c * rounds_per * gen_per_tx)])
    write_csv("cost.csv",
              ["canary_rate", "canaries_per_epoch", "rounds_per_canary_assumed",
               "extra_rounds_per_epoch", "extra_rounds_pct_of_organic",
               "extra_validator_seats_per_epoch", "validator_fee_units_per_epoch_at_bradbury_mean",
               "sender_cost_gen_per_epoch_at_bradbury_mean"], cost_rows)
    summary["cost"] = {
        "mean_validator_units_per_tx": r6(units_per_tx),
        "mean_sender_cost_gen_per_tx": r6(gen_per_tx),
        "rows": {f"rate {x[0]} | {x[2]} round(s) per canary": {
            "canaries_per_epoch": x[1], "extra_rounds_pct": x[4],
            "extra_validator_seats_per_epoch": x[5], "sender_cost_gen_per_epoch": x[7]}
            for x in cost_rows if x[0] in (0.01, 0.05, 0.10)},
    }

    # Under source S2 a canary can only happen when a sentinel is drawn as leader
    # of an injector-funded transaction. With sentinel leader share s the injector
    # must submit c / s transactions per epoch to obtain c canaries.
    s2 = {}
    for label, s_share in (("sentinels hold the Labs group's modelled seat share", F["labs_group_expected_seat_share_model"]),
                           ("three sentinels at equal chance (3 of 48)", 3 / F["validators_bradbury"])):
        s2[label] = {"sentinel_leader_share": r6(s_share), "injector_txs_per_epoch": {
            str(c): {"txs": math.ceil(c / s_share), "pct_of_organic": r6(100 * math.ceil(c / s_share) / T)}
            for c in (6, 30, 60)}}
    summary["s2_injection_overhead"] = s2

    # funding and shadow-phase sizing
    dao_over_val = fee["units"]["dao"] / fee["units"]["validators"]
    burned_over_val = fee["units"]["burned"] / fee["units"]["validators"]
    shadow_epochs = 10
    shadow_c = round(0.10 * T)
    shadow_seats = shadow_epochs * shadow_c * TESTED_SEATS
    summary["funding_and_shadow"] = {
        "dao_units_over_validator_units": r6(dao_over_val),
        "burned_units_over_validator_units": r6(burned_over_val),
        "shadow_epochs": shadow_epochs,
        "shadow_canaries_per_epoch": shadow_c,
        "shadow_scored_seats_network": shadow_seats,
        "shadow_standard_error_of_network_miss_rate": {
            f"q={q}": r6(math.sqrt(q * (1 - q) / shadow_seats)) for q in (0.01, 0.05, 0.10, 0.25)},
        "shadow_expected_scored_seats_median_outside_validator": r6(shadow_epochs * shadow_c * sp_mo),
    }

    # ---- (e) break-even ------------------------------------------------------
    # Per NON-LEADER seat, in units of the validator fee F. Leader seats are left
    # out: a leader has to execute whichever strategy it follows as a validator.
    #   checker:      (1-g) * F * (1 - lc)  + g * (F + B) - C
    #   always-agree: (1-g) * F * (1 - la)  - g * P
    #   g  = share of a validator's non-leader seats that are canary seats
    #      = c / (T + c) = r / (1 + r) for a canary rate r of organic rounds
    #   lc = share of organic seats on which a validator voting like the network
    #        average is on the losing side of the round and unpaid
    #   la = same for a validator that always agrees
    #   C = cost of checking one round, P = expected penalty per missed canary,
    #   B = bounty per correctly rejected canary (0 by default)
    # lc and la come from the count of disagree votes in each five-seat round
    # (vote-independence), assuming the minority of every round is unpaid:
    #   minority dissent      : rounds with 1 or 2 disagree votes, the dissenters
    #   outvoted non-dissent  : rounds with 3 or 4 disagree votes, the others
    #   always-agree          : put in a random seat of each round; unpaid when the
    #                           round still has 3 or more disagree votes after
    #                           that seat's vote is replaced by agree
    n_k = DISAGREE_ROUNDS_BY_COUNT
    minority_dissent_seats = sum(k * n_k[k] for k in (1, 2))
    majority_dissent_seats = sum(k * n_k[k] for k in (3, 4, 5))
    outvoted_other_seats = sum((5 - k) * n_k[k] for k in (3, 4))
    lc = (minority_dissent_seats + outvoted_other_seats) / SEATS_5
    # k=3: still 3 dissenters only if it took a non-dissenting seat (2 of 5);
    # k=4 and k=5: at least 3 dissenters remain wherever it sits
    la = (n_k[3] * 2 / 5 + n_k[4] + n_k[5]) / ROUNDS_5
    organic_gap = la - lc        # > 0 favours checking; < 0 favours always agreeing
    gap_in_rounds = organic_gap * ROUNDS_5

    # Superseded estimate kept for the record. It took the minority share of
    # disagree votes from single-round transactions only (65 of 74). A round with
    # a disagreeing majority usually sends the transaction to another round, so
    # that subset leaves most majority dissents out and overstates the share.
    b_old = F["svd_majority_disagree_rounds_bradbury"] / F["svd_complete_rounds_bradbury"]
    d_old = F["svd_disagree_votes_bradbury"] / F["svd_seats_bradbury"]
    m_old = F["svd_single_round_disagree_votes_in_minority"] / F["svd_single_round_disagree_votes"]

    def breakeven_g(c_over_f, p_over_f, b_over_f=0.0):
        num = c_over_f - organic_gap
        den = 1.0 + b_over_f + p_over_f - organic_gap
        if num <= 0:
            return 0.0
        g = num / den
        return g if g <= 1 else None

    be_rows = []
    for c_over_f in (0.0, 0.1, 0.5, 1, 2, 5, 10, 100):
        for p_over_f in (0, 1, 10, 100, 1000, 10000):
            g = breakeven_g(c_over_f, p_over_f)
            if g is None:
                be_rows.append([c_over_f, p_over_f, "none (g > 1)", "none", "none"])
            else:
                rr = g / (1 - g) if g < 1 else math.inf     # g = r / (1 + r)
                be_rows.append([c_over_f, p_over_f, r6(g), r6(rr) if rr <= 1 else "none (> 100%)",
                                r6(rr * T) if rr <= 1 else "none"])
    write_csv("breakeven.csv",
              ["check_cost_over_fee", "penalty_per_miss_over_fee", "breakeven_canary_share_of_non_leader_seats_g",
               "breakeven_canary_rate_r", "breakeven_canaries_per_epoch"], be_rows)

    # stake-denominated version: fee is negligible, so g* ~ C / P, i.e. checking
    # pays when C < g * P with g = c / (T + c).
    slash_per_flag = F["idleness_slash_share_of_self_stake"] * F["min_stake_gen"]
    p_per_miss = slash_per_flag / CANARY_MISS_THRESHOLD
    time_unit_gen = int(fee["settlement"]["time_unit_fees_wei"]) / 1e18
    fee_per_seat_gen = time_unit_gen * 0.85 / F["svd_seats_bradbury"]
    stake_rows = []
    for r in rates:
        c = round(r * T)
        g = c / (T + c)
        stake_rows.append([r, r6(g), r6(slash_per_flag), r6(p_per_miss), r6(g * p_per_miss),
                           r6(g * p_per_miss * ((T + c) * TESTED_SEATS / F["validators_bradbury"]))])
    write_csv("breakeven_stake.csv",
              ["canary_rate", "canary_share_of_non_leader_seats_g", "slash_per_flag_gen_at_min_stake",
               "penalty_per_miss_gen", "max_check_cost_per_seat_gen_for_checking_to_pay",
               "same_per_epoch_for_equal_chance_validator_gen"], stake_rows)
    summary["breakeven"] = {
        "disagree_votes_five_seat_rounds": minority_dissent_seats + majority_dissent_seats,
        "disagree_votes_in_minority": minority_dissent_seats,
        "share_of_disagree_votes_in_minority": r6(minority_dissent_seats / (minority_dissent_seats + majority_dissent_seats)),
        "rounds_with_disagreeing_majority": n_k[3] + n_k[4] + n_k[5],
        "non_dissenting_seats_outvoted": outvoted_other_seats,
        "expected_fee_lost_per_seat_average_voter": r6(lc),
        "of_which_minority_dissent": r6(minority_dissent_seats / SEATS_5),
        "expected_fee_lost_per_seat_always_agree": r6(la),
        "organic_gap_always_agree_minus_average": r6(organic_gap),
        "organic_gap_in_rounds_of_4945": r6(gap_in_rounds),
        "superseded_single_round_estimate": {
            "b": r6(b_old), "d": r6(d_old), "m_single_round_only": r6(m_old), "d_times_m": r6(d_old * m_old)},
        "g_star_examples": {
            f"C/F={c_} | P/F={p_}": (None if breakeven_g(c_, p_) is None else r6(breakeven_g(c_, p_)))
            for c_ in (0.0, 0.1, 1, 10) for p_ in (0, 10, 1000)},
        "r_star_examples": {
            f"C/F={c_} | P/F={p_}": (None if breakeven_g(c_, p_) is None or breakeven_g(c_, p_) >= 1
                                        else r6(breakeven_g(c_, p_) / (1 - breakeven_g(c_, p_))))
            for c_ in (0.0, 0.1, 1, 10) for p_ in (0, 10, 1000)},
        "stake_version": {
            "slash_per_flag_gen_at_min_stake": r6(slash_per_flag),
            "penalty_per_miss_gen": r6(p_per_miss),
            "max_check_cost_per_seat_gen_at_rate_0.01": stake_rows[1][4],
            "max_check_cost_per_seat_gen_at_rate_0.05": stake_rows[4][4],
            "max_check_cost_per_seat_gen_at_rate_0.10": stake_rows[5][4],
            "time_unit_fee_pool_gen_all_history": r6(time_unit_gen),
            "validator_fee_per_seat_gen_approx": r6(fee_per_seat_gen),
            "penalty_per_miss_over_fee_per_seat": r6(p_per_miss / fee_per_seat_gen),
        },
    }

    # ---- Monte Carlo cross-check --------------------------------------------
    mc_rows = []
    if np is not None:
        cases = [
            ("always-agree, median outside, r=0.10, W=3", round(0.10 * T) * 3, sp_mo, 1.0),
            ("always-agree, median outside, r=0.05, W=1", round(0.05 * T) * 1, sp_mo, 1.0),
            ("honest q=0.10, median outside, r=0.10, W=3", round(0.10 * T) * 3, sp_mo, 0.10),
            ("honest q=Bradbury proxy, median outside, r=0.10, W=10", round(0.10 * T) * 10, sp_mo, q_bra),
            ("half-lazy, median outside, r=0.10, W=3", round(0.10 * T) * 3, sp_mo, 0.5),
        ]
        draws = 400000
        for i, (label, n_c, sp, q) in enumerate(cases):
            rng = np.random.default_rng([SEED, i])
            n = rng.binomial(n_c, sp, size=draws)
            mm = rng.binomial(n, q)
            flag = (mm >= CANARY_MISS_THRESHOLD) & (mm >= np.ceil(CANARY_MISS_RATE_MIN * n - 1e-12))
            est = float(flag.mean())
            se = math.sqrt(max(est * (1 - est), 1e-12) / draws)
            exact = flag_prob(n_c, sp, q, rate_min=CANARY_MISS_RATE_MIN)
            mc_rows.append([label, n_c, r6(sp), r6(q), draws, r6(exact), r6(est), r6(se),
                            abs(est - exact) <= 3 * se + 1e-9])
    write_csv("mc_check.csv",
              ["case", "canaries_in_window", "p_scored_seat", "miss_rate", "draws",
               "exact", "monte_carlo", "standard_error", "within_3_se"], mc_rows)
    summary["mc_check"] = {"cases": len(mc_rows), "all_within_3_se": all(x[-1] for x in mc_rows),
                           "numpy": None if np is None else np.__version__}

    # ---- longitudinal simulation (rolling windows, consumed misses) -----------
    # The figures above are for one window taken alone. The specification
    # evaluates a rolling window at the end of every epoch (5.7) and, on a flag,
    # clears the validator's window: the misses AND the scored seats in it are
    # removed (5.3). This simulation follows one validator at the median outside
    # seat rate, with no timeouts, epoch by epoch.
    #   common shock: in each epoch, independently, with probability SHOCK_P the
    #   validator's miss rate for that epoch is SHOCK_Q (a shared model or
    #   provider fault), otherwise a base rate chosen so the long-run mean miss
    #   rate equals the stated one.
    LONG_EPOCHS = 90
    LONG_PATHS = 200000
    SHOCK_P, SHOCK_Q = 0.10, 0.55
    long_rows = []
    if np is not None:
        def longitudinal(c, sp, q, epochs, paths, rng, shock=False):
            W = CANARY_WINDOW_EPOCHS
            n_hist = np.zeros((paths, W), dtype=np.int64)
            m_hist = np.zeros((paths, W), dtype=np.int64)
            first = np.full(paths, -1, dtype=np.int64)
            flags = np.zeros(paths, dtype=np.int64)
            q_base = (q - SHOCK_P * SHOCK_Q) / (1 - SHOCK_P) if shock else q
            for e in range(epochs):
                n = rng.binomial(c, sp, size=paths)
                if shock:
                    qe = np.where(rng.random(paths) < SHOCK_P, SHOCK_Q, q_base)
                else:
                    qe = q
                mm = rng.binomial(n, qe)
                n_hist[:, e % W] = n
                m_hist[:, e % W] = mm
                N = n_hist.sum(axis=1)
                M = m_hist.sum(axis=1)
                flag = (M >= CANARY_MISS_THRESHOLD) & (M >= np.ceil(CANARY_MISS_RATE_MIN * N - 1e-12))
                first[flag & (first < 0)] = e + 1
                flags += flag
                n_hist[flag] = 0
                m_hist[flag] = 0
            return first, flags

        cases = []
        for c in (30, 60):
            for label, q, shock in (("honest, misses 1%", 0.01, False),
                                    ("honest, misses 5%", 0.05, False),
                                    ("honest, misses 10%", 0.10, False),
                                    ("honest, misses 10% on average, with common shocks", 0.10, True),
                                    ("honest, misses 25.6% (Bradbury proxy)", q_bra, False)):
                cases.append((c, label, q, shock, LONG_EPOCHS, LONG_PATHS))
        for c in (6, 30, 60):
            cases.append((c, "always agrees", 1.0, False, 3000 if c == 6 else 400, 20000))
        for i, (c, label, q, shock, epochs, paths) in enumerate(cases):
            rng = np.random.default_rng([SEED, 100 + i])
            first, flags = longitudinal(c, sp_mo, q, epochs, paths, rng, shock)
            ever = first > 0
            p_ever = float(ever.mean())
            within3 = float(((first > 0) & (first <= 3)).mean())
            single = flag_prob(c * CANARY_WINDOW_EPOCHS, sp_mo, q, rate_min=CANARY_MISS_RATE_MIN) if not shock else ""
            long_rows.append([label, c, r6(q), shock, epochs, paths, r6(p_ever),
                              r6(math.sqrt(max(p_ever * (1 - p_ever), 1e-12) / paths)),
                              r6(float(flags.mean())),
                              r6(float(first[ever].mean())) if p_ever > 0.999 else "",
                              float(np.median(first[ever])) if p_ever > 0.999 else "",
                              float(np.percentile(first[ever], 95)) if p_ever > 0.999 else "",
                              r6(within3), r6(single) if single != "" else ""])
    write_csv("longitudinal.csv",
              ["validator", "canaries_per_epoch", "mean_miss_rate", "common_shock", "epochs", "paths",
               "p_flagged_at_least_once", "standard_error", "mean_flags_over_horizon",
               "mean_epochs_to_first_flag", "median_epochs_to_first_flag", "p95_epochs_to_first_flag",
               "p_flagged_by_end_of_epoch_3", "single_window_exact_for_comparison"], long_rows)
    summary["longitudinal"] = {
        "note": ("One validator at the median outside seat rate, no timeouts. Rolling 3-epoch window "
                 "evaluated every epoch; a flag clears the window's misses and scored seats. "
                 "Time-to-first-flag columns are filled only when every path was flagged."),
        "seat_rate": r6(sp_mo), "honest_horizon_epochs": LONG_EPOCHS, "honest_paths": LONG_PATHS,
        "common_shock": {"probability_per_epoch": SHOCK_P, "miss_rate_in_shock_epoch": SHOCK_Q},
        "rows": {f"{x[0]} | {x[1]} per epoch": {
            "epochs": x[4], "p_flagged_at_least_once": x[6], "standard_error": x[7],
            "mean_flags_over_horizon": x[8], "mean_epochs_to_first_flag": x[9],
            "median_epochs_to_first_flag": x[10], "p95_epochs_to_first_flag": x[11],
            "p_flagged_by_end_of_epoch_3": x[12], "single_window_exact": x[13]} for x in long_rows},
        "numpy": None if np is None else np.__version__,
    }

    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
