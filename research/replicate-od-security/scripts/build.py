#!/usr/bin/env python3
"""
Offline build: calibration -> exact model grid -> Monte Carlo grid -> live analysis -> claims
table -> data/summary.json. No network, no keys. About two minutes.

    python3 scripts/build.py
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from odsec import model as M  # noqa: E402
from odsec.calibrate import calibrate  # noqa: E402
from odsec import live as LV  # noqa: E402

DATA = os.path.join(ROOT, "data")
SEED = 20261204
MC_ITEMS = 20000


def dump(name, obj):
    with open(os.path.join(DATA, name), "w") as f:
        json.dump(obj, f, indent=1, sort_keys=False)
        f.write("\n")


def write_csv(name, rows):
    with open(os.path.join(DATA, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def r6(x):
    return None if x is None else round(float(x), 6)


def main():
    rep = json.load(open(os.path.join(DATA, "inputs", "jury_vs_single_reported.json")))
    cal = calibrate(os.path.join(DATA, "inputs", "jury_vs_single_seats.jsonl"), rep["superseded_txs"])
    dump("calibration.json", cal)
    p, rho = cal["seat_error"], cal["icc_all"]
    irt = cal["family_irt"]
    fm = M.FamilyModel(irt["alpha"], irt["sigma"], cal["same_family_same_answer"]["rate"])
    pool20 = [cal["pool"][a] for a in sorted(cal["pool"])]

    # ---------------- exact grid (infinite pool, Beta item difficulty)
    rows = []
    for ladder in ("docs_current", "docs_doubling"):
        for e in (0.05, 0.10, round(p, 4)):
            for rr in (0.0, 0.1, 0.3, round(rho, 4)):
                for d in (0.0, 0.1, 0.2, 0.3):
                    for k in (0, 1, 2, 3):
                        r = M.exact_integrated(e, rr, dishonest=d, appeals=k, ladder=ladder, nodes=200)
                        rows.append({"ladder": ladder, "seat_error": e, "rho": rr, "dishonest": d, "appeals": k,
                                     "final_wrong": r6(r["final_wrong"]), "undetermined": r6(r["undetermined"]),
                                     "single_model_wrong": r6(M.single_model_wrong(e, d))})
    write_csv("model_exact.csv", rows)

    def ex(e, rr, d, k, ladder="docs_current"):
        return M.exact_integrated(e, rr, dishonest=d, appeals=k, ladder=ladder, nodes=200)["final_wrong"]

    # ---------------- Monte Carlo grid (finite pool, model families)
    mc_rows = []
    cases = [("studionet_pool20", pool20, "studionet_observed", True),
             ("studionet_pool20", pool20, "docs_current", False),
             ("pool200_same_mix", pool20 * 10, "docs_current", False),
             ("pool200_same_mix", pool20 * 10, "docs_doubling", False)]
    seed = SEED
    mc = {}
    for name, pool, ladder, ov in cases:
        for dfrac in (0.0, 0.1, 0.2, 0.3):
            for k in (0, 1, 2, 3):
                seed += 1
                r = M.simulate(fm, pool, items=MC_ITEMS, ladder=ladder, appeals=k, rotations=2,
                               dishonest=int(round(dfrac * len(pool))), overlapping_recompute=ov, seed=seed)
                mc[(name, ladder, dfrac, k)] = r
                mc_rows.append({"pool": name, "pool_size": len(pool), "ladder": ladder, "dishonest_frac": dfrac,
                                "appeals": k, "items": MC_ITEMS, "seed": seed,
                                "final_wrong": r6(r["final_wrong"]), "undetermined": r6(r["undetermined"]),
                                "first_wrong": r6(r["first_wrong"]),
                                "p_overturn_given_wrong": r6(r["p_overturn_given_wrong"]),
                                "short_committees_per_item": r6(r["short_committees"])})
    # independence control inside the Monte Carlo engine: no item effect, no family copying,
    # every family at the pooled error rate -> must match the exact engine
    import math
    flat = M.FamilyModel({f: math.log(p / (1 - p)) for f in irt["alpha"]}, 0.0, 0.0)
    ctrl = {}
    for k in (0, 2):
        r = M.simulate(flat, pool20 * 10, items=MC_ITEMS, ladder="docs_current", appeals=k, rotations=2, seed=SEED + 900 + k)
        ctrl[k] = {"mc": r["final_wrong"], "exact": ex(p, 0.0, 0.0, k)}
        mc_rows.append({"pool": "control_independent", "pool_size": len(pool20) * 10, "ladder": "docs_current",
                        "dishonest_frac": 0.0, "appeals": k, "items": MC_ITEMS, "seed": SEED + 900 + k,
                        "final_wrong": r6(r["final_wrong"]), "undetermined": r6(r["undetermined"]),
                        "first_wrong": r6(r["first_wrong"]), "p_overturn_given_wrong": r6(r["p_overturn_given_wrong"]),
                        "short_committees_per_item": r6(r["short_committees"])})
    write_csv("model_mc.csv", mc_rows)

    # ---------------- posterior check against jury-vs-single (one 5-seat round, no appeal)
    jvs = rep["reported"]["accuracy_consensus"]
    post = {"observed_jury_wrong": {"k": jvs["n"] - jvs["k"], "n": jvs["n"], "rate": 1 - jvs["rate"]},
            "independent_exact": ex(p, 0.0, 0.0, 0),
            "beta_icc_exact": ex(p, rho, 0.0, 0),
            "family_mc_pool20": mc[("studionet_pool20", "studionet_observed", 0.0, 0)]["final_wrong"]}

    # ---------------- honest fraction needed for P(final wrong) <= 1% with 2 appeals
    def max_dishonest(e, rr, target=0.01, k=2):
        if ex(e, rr, 0.0, k) > target:
            return None
        lo, hi = 0.0, 0.5
        for _ in range(30):
            mid = (lo + hi) / 2
            (lo, hi) = (mid, hi) if ex(e, rr, mid, k) <= target else (lo, mid)
        return lo
    honest = []
    for e in (0.05, 0.10, round(p, 4)):
        for rr in (0.0, 0.1, 0.3, round(rho, 4)):
            md = max_dishonest(e, rr)
            honest.append({"seat_error": e, "rho": rr, "max_dishonest_for_1pct": r6(md),
                           "min_honest_fraction": None if md is None else r6(1 - md),
                           "final_wrong_no_attacker": r6(ex(e, rr, 0.0, 2))})
    write_csv("honest_fraction.csv", honest)

    # ---------------- C5: fooling 3 of 5 vs fooling 1
    adv = []
    for q in (0.1, 0.2, 0.3, 0.6):
        for rr in (0.0, 0.1, 0.3, round(rho, 4)):
            xs, ws = M.beta_nodes(q, rr, 400)
            p35 = float(sum(w * M.tail(5, 3, float(x)) for x, w in zip(xs, ws)))
            adv.append({"fool_one": q, "rho": rr, "fool_3_of_5": r6(p35), "ratio": r6(p35 / q)})
    write_csv("adversarial_3of5.csv", adv)

    # ---------------- uncertainty: cluster bootstrap of (seat error, rho) over rounds
    import random
    from odsec.calibrate import load_seats, answered, by_round
    seats_all = [x for x in load_seats(os.path.join(DATA, "inputs", "jury_vs_single_seats.jsonl"))
                 if x["tx"] not in set(rep["superseded_txs"]) and not str(x.get("job", "")).startswith("pilot")]
    groups = list(by_round(answered(seats_all)).values())
    rng = random.Random(SEED)
    boots = []
    for _ in range(1000):
        sample = [groups[rng.randrange(len(groups))] for _ in groups]
        nw = sum(x["answer"] != x["gold"] for g in sample for x in g)
        ns = sum(len(g) for g in sample)
        pb = nw / ns
        bw = bp = 0
        for g in sample:
            for i in range(len(g)):
                for j in range(i + 1, len(g)):
                    bw += (g[i]["answer"] != g[i]["gold"]) and (g[j]["answer"] != g[j]["gold"])
                    bp += 1
        boots.append((pb, (bw / bp - pb * pb) / (pb * (1 - pb))))
    pbs = sorted(b[0] for b in boots)
    rbs = sorted(b[1] for b in boots)
    lo, hi = int(0.025 * len(boots)), int(0.975 * len(boots)) - 1
    unc = {"bootstrap_reps": len(boots), "unit": "consensus round (tx, round)", "rounds": len(groups),
           "seat_error_ci95": [pbs[lo], pbs[hi]], "rho_ci95": [rbs[lo], rbs[hi]]}
    unc["correlated_final_wrong_k2_at_rho_ci"] = [ex(p, rbs[lo], 0.0, 2), ex(p, rbs[hi], 0.0, 2)]
    unc["correlated_reduction_k0_k2_at_rho_ci"] = [ex(p, r, 0.0, 0) / ex(p, r, 0.0, 2) for r in (rbs[lo], rbs[hi])]
    unc["independent_final_wrong_k2_at_seat_error_ci"] = [ex(pbs[lo], 0.0, 0.0, 2), ex(pbs[hi], 0.0, 0.0, 2)]
    unc["independent_overturn_at_seat_error_ci"] = [M.appeal_success(7, pbs[hi], True), M.appeal_success(7, pbs[lo], True)]
    mc_vals = [mc[("studionet_pool20", "studionet_observed", 0.0, k)]["p_overturn_given_wrong"] for k in (1, 2, 3)]
    unc["family_overturn_across_3_mc_runs"] = [min(mc_vals), max(mc_vals)]

    # ---------------- live
    live_dir = os.path.join(DATA, "live")
    live = None
    if os.path.exists(os.path.join(live_dir, "runs.jsonl")):
        mcw = mc[("studionet_pool20", "studionet_observed", 0.0, 1)]["p_overturn_given_wrong"]
        live = LV.analyse(live_dir, os.path.join(DATA, "items_subset.jsonl"), seat_error_model=p, mc=mcw)
        dump("live_summary.json", live)

    # ---------------- headline
    S = {
        "calibration": {k: cal[k] for k in ("seats_answered", "seats_wrong", "seat_error", "icc_all",
                                            "icc_cross_family", "icc_same_family", "same_family_same_answer",
                                            "p_wrong_given_leader_wrong", "p_wrong_given_leader_right")},
        "family_irt": {"sigma": irt["sigma"], "lr_stat_vs_sigma0": irt["lr_stat"], "n_obs": irt["n_obs"]},
        "headline": {
            "seat_error": p, "rho": rho,
            "independent": {f"final_wrong_k{k}": ex(p, 0.0, 0.0, k) for k in range(4)},
            "correlated_beta": {f"final_wrong_k{k}": ex(p, rho, 0.0, k) for k in range(4)},
            "family_mc_pool20_studionet_ladder": {f"final_wrong_k{k}": mc[("studionet_pool20", "studionet_observed", 0.0, k)]["final_wrong"] for k in range(4)},
            "family_mc_pool200_docs_current": {f"final_wrong_k{k}": mc[("pool200_same_mix", "docs_current", 0.0, k)]["final_wrong"] for k in range(4)},
            "p_overturn_given_wrong": {
                "independent_exact_7": M.appeal_success(7, p, True),
                "family_mc_pool20": mc[("studionet_pool20", "studionet_observed", 0.0, 1)]["p_overturn_given_wrong"],
                "family_mc_pool200": mc[("pool200_same_mix", "docs_current", 0.0, 1)]["p_overturn_given_wrong"]},
            "single_model_wrong": p,
        },
        "posterior_check_jury_vs_single": post,
        "mc_vs_exact_independence_control": ctrl,
        "honest_fraction_for_1pct_k2": honest,
        "adversarial_3of5": adv,
        "uncertainty": unc,
    }
    h = S["headline"]
    h["reduction_k0_to_k2_independent"] = h["independent"]["final_wrong_k0"] / h["independent"]["final_wrong_k2"]
    h["reduction_k0_to_k2_correlated_beta"] = h["correlated_beta"]["final_wrong_k0"] / h["correlated_beta"]["final_wrong_k2"]
    h["reduction_k0_to_k2_family_mc_pool20"] = (h["family_mc_pool20_studionet_ladder"]["final_wrong_k0"] /
                                                 h["family_mc_pool20_studionet_ladder"]["final_wrong_k2"])
    h["jury_gain_vs_single_independent"] = p - h["independent"]["final_wrong_k0"]
    h["jury_gain_vs_single_correlated_beta"] = p - h["correlated_beta"]["final_wrong_k0"]
    if live:
        from scipy.stats import binom
        jw = live["judge"]["appeals_on_wrong"]
        S["live_tests"] = {
            "overturn_wrong": f"{jw['overturned']}/{jw['appealed']}",
            "p_value_if_independent": float(binom.cdf(jw["overturned"], jw["appealed"], M.appeal_success(7, p, True))),
            "p_value_if_family_model_two_sided": float(min(1.0, 2 * min(
                binom.cdf(jw["overturned"], jw["appealed"], h_over := mc[("studionet_pool20", "studionet_observed", 0.0, 1)]["p_overturn_given_wrong"]),
                binom.sf(jw["overturned"] - 1, jw["appealed"], h_over)))),
            "note": "one-sided binomial P(<= observed overturns) under each model's per-appeal overturn rate"}
        S["live"] = {k: live[k] for k in live if k not in ("ladders",)}
        S["live"]["judge"] = {k: v for k, v in live["judge"].items() if k != "per_tx"}
    S["ladder_comparison"] = {"current_k2": ex(p, 0.0, 0.0, 2, "docs_current"),
                              "doubling_k2": ex(p, 0.0, 0.0, 2, "docs_doubling"),
                              "current_k2_correlated": ex(p, rho, 0.0, 2, "docs_current"),
                              "doubling_k2_correlated": ex(p, rho, 0.0, 2, "docs_doubling")}
    S["pool20_docs_ladder_short_committee_rate_k2"] = mc[("studionet_pool20", "docs_current", 0.0, 2)]["short_committees"]
    sys.path.insert(0, HERE)
    from claims_table import build_table
    S["claims_table"] = build_table(S, live)
    write_csv("claims_table.csv", S["claims_table"])
    dump("summary.json", S)
    print(json.dumps(S["headline"], indent=1))


if __name__ == "__main__":
    main()
