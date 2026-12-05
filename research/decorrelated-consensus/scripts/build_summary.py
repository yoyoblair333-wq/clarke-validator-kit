"""data/results.json + data/live_compare.json -> data/summary.json (headline fields) and data/claims.csv."""
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from decor import DATA  # noqa: E402


def main():
    r = json.load(open(os.path.join(DATA, "results.json")))
    lc = json.load(open(os.path.join(DATA, "live_compare.json"))) if os.path.exists(os.path.join(DATA, "live_compare.json")) else None
    pre = json.load(open(os.path.join(DATA, "prereg.json")))
    h3 = {k: {x: y for x, y in v.items() if x != "items_detail"} for k, v in r["H3"].items() if isinstance(v, dict)}
    s = {
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "prereg_written_utc": pre["written_utc"],
        "data": {"seats": r["inputs"]["seats"], "rounds": r["inputs"]["rounds"], "validators": r["inputs"]["validators"],
                 "rounds_by_source": r["inputs"]["by_source_rounds"], "splits_train_test_rounds": r["inputs"]["splits"]},
        "correlation": {"icc_all": r["pooled_icc_all"]["icc"], "icc_jvs": r["pooled_icc_by_source"]["jvs"]["icc"],
                        "seat_error_jvs": r["pooled_icc_by_source"]["jvs"]["seat_error"],
                        "icc_pmr": r["pooled_icc_by_source"]["pmr"]["icc"],
                        "full_pool_mean_pair_phi_stock": r["full_pool_mean_pair_phi"]["stock"],
                        "full_pool_mean_pair_phi_decor": r["full_pool_mean_pair_phi"]["decor"]},
        "H1": r["H1"], "H2": r["H2"], "H3": h3, "H4": r["H4"], "H5": r["H5"], "H6": r["H6"], "H6_curve": r["H6_curve"],
        "H7": r["H7"], "H8": r["H8"], "H8_sensitivity": r["H8_sensitivity"], "H9": r["H9"],
        "H11": {"e": r["H11"]["e"], "rho_stock": r["H11"]["stock"]["rho"], "rho_decor": r["H11"]["decor"]["rho"],
                "stock_p_wrong_final": r["H11"]["stock"]["p_wrong_final"],
                "decor_p_wrong_final": r["H11"]["decor"]["p_wrong_final"],
                "independent_p_wrong_final": r["H11"]["independent"]["p_wrong_final"],
                "stock_appeals_needed_1pct": r["H11"]["stock"]["appeals_needed"],
                "decor_appeals_needed_1pct": r["H11"]["decor"]["appeals_needed"],
                "independent_appeals_needed_1pct": r["H11"]["independent"]["appeals_needed"],
                "stock_single_round_infinite_jury_floor": r["H11"]["stock"]["floor_infinite_jury"],
                "kish_neff_5_stock": r["H11"]["stock"]["kish_neff_5"], "kish_neff_5_decor": r["H11"]["decor"]["kish_neff_5"],
                "jvs_reference": {"e": r["H11_jvs_reference"]["e"], "rho": r["H11_jvs_reference"]["stock"]["rho"],
                                  "p_wrong_final": r["H11_jvs_reference"]["stock"]["p_wrong_final"],
                                  "appeals_needed_1pct": r["H11_jvs_reference"]["stock"]["appeals_needed"],
                                  "appeals_needed_10pct": r["H11_jvs_reference"]["stock"]["appeals_needed_eps_0.1"]}},
        "simulation_inputs": {"validator_error_rates": r["sim_validator_error_rates"]},
    }
    plan = json.load(open(os.path.join(DATA, "live", "plan.json")))
    s["posterior_examples"] = [{"agree": p["args"][2], "disagree": p["args"][3], "e": p["args"][0] / 1e6,
                                "rho": p["args"][1] / 1e6,
                                "p_proposal_wrong": p["expected"]["posterior_wrong_ppm"] / 1e6} for p in plan["posteriors"]]
    if lc:
        s["H10"] = {k: lc[k] for k in ("contract", "transactions_sent", "identical", "total", "pass", "results",
                                       "ledger_sha256_on_chain")}
    verdict = lambda b: "met" if b else "not met"  # noqa: E731
    claims = [
        ("H1", "gold-free phi tracks gold phi", f"Spearman {r['H1']['spearman_shrunk']:.2f}; pooled diff {r['H1']['pooled_abs_diff']:.3f}", verdict(r["H1"]["pass"])),
        ("H2", "pair structure stable out of sample", f"time {r['H2']['S_time']['spearman']:.2f} (p {r['H2']['S_time']['p_one_sided']:.2f}); study {r['H2']['S_study']['spearman']:.2f} (p {r['H2']['S_study']['p_one_sided']:.2f})", verdict(r["H2"]["pass"])),
        ("H3", "decorrelated < stock on real held-out receipts (n=3)", f"time {h3['S_time_n3']['relative_reduction']:+.1%} CI {h3['S_time_n3']['relative_reduction_ci95'][0]:+.1%}..{h3['S_time_n3']['relative_reduction_ci95'][1]:+.1%}; study {h3['S_study_n3']['relative_reduction']:+.1%} CI {h3['S_study_n3']['relative_reduction_ci95'][0]:+.1%}..{h3['S_study_n3']['relative_reduction_ci95'][1]:+.1%}", verdict(r["H3"]["pass"])),
        ("H3c", "control (shuffled phi) = stock", "CI includes 0 in both splits" if r["H3"]["control_pass"] else "CI excludes 0", verdict(r["H3"]["control_pass"])),
        ("H4", "correlated posterior beats independence posterior", f"log-loss gain time {r['H4']['S_time']['logloss_gain']:.3f} CI {r['H4']['S_time']['gain_ci95'][0]:.3f}..{r['H4']['S_time']['gain_ci95'][1]:.3f}; study {r['H4']['S_study']['logloss_gain']:.3f} CI {r['H4']['S_study']['gain_ci95'][0]:.3f}..{r['H4']['S_study']['gain_ci95'][1]:.3f}", verdict(r["H4"]["pass"])),
        ("H5", "no harm with independent errors", f"{r['H5']['relative_reduction']:+.2%} (diff {r['H5']['diff']:.4f}, SE {r['H5']['diff_se']:.4f})", verdict(r["H5"]["pass"])),
        ("H6", ">= 20% gain with family-block correlation", f"{r['H6']['relative_reduction']:.1%}", verdict(r["H6"]["pass"])),
        ("H7", "stake marginals preserved (chi^2)", f"linear p {r['H7']['linear']['p']:.2f}; sqrt p {r['H7']['sqrt']['p']:.2f}", verdict(r["H7"]["pass"])),
        ("H8", "clone capture <= 0.5x stock", f"{r['H8']['p_capture_decor']:.4f} vs {r['H8']['p_capture_stock_exact']:.4f} ({r['H8']['ratio_decor_over_stock']:.2f}x)", verdict(r["H8"]["pass"])),
        ("H9", "faked anti-correlation lift <= 1.2x", f"{r['H9']['lift']:.2f}x", verdict(r["H9"]["pass"])),
        ("H10", "on chain = offline", f"{lc['identical']}/{lc['total']} identical" if lc else "not run", verdict(bool(lc and lc["pass"]))),
        ("H11", "appeals to reach 1% at measured correlation", f"stock {s['H11']['stock_appeals_needed_1pct']}, decor {s['H11']['decor_appeals_needed_1pct']} (-1 = unreachable within 12)", "descriptive"),
    ]
    s["claims"] = [{"id": a, "claim": b, "observed": c, "verdict": d} for a, b, c, d in claims]
    json.dump(s, open(os.path.join(DATA, "summary.json"), "w"), indent=1, sort_keys=True)
    with open(os.path.join(DATA, "claims.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "claim", "observed", "verdict"])
        w.writerows(claims)


if __name__ == "__main__":
    main()
