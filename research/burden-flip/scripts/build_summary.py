"""data/results.json -> data/summary.json (every headline number) and data/claims.csv (pre-registered claims)."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")


def main():
    r = json.load(open(os.path.join(D, "results.json")))
    pre = json.load(open(os.path.join(D, "prereg.json")))
    c1, c4, cn, cp, c3w = r["C1"], r["C4"], r["control_noise_floor"], r["control_permutation_auroc"], r["control_neutral_3way"]
    s = {
        "study": "burden-flip", "prereg_written_at_utc": pre["written_at_utc"],
        "blindspot_v1_sha256": open(os.path.join(D, "blindspot_v1.sha256")).read().split()[0],
        "live": r["live"],
        "motivating_fact": r["motivating_fact"],
        "C1": {"W_k": c1["W"]["k"], "W_n": c1["W"]["n"], "W_rate": c1["W"]["rate"], "W_wilson95": c1["W"]["wilson95"],
               "R_k": c1["R"]["k"], "R_n": c1["R"]["n"], "R_rate": c1["R"]["rate"], "R_wilson95": c1["R"]["wilson95"],
               "diff": c1["diff"], "diff_newcombe95": c1["diff_newcombe95"], "fisher_p": c1["fisher_one_sided_p"],
               "pass": c1["pass"]},
        "C2": {"rate": r["C2"]["rate"], "k": r["C2"]["k"], "n": r["C2"]["n"], "wilson95": r["C2"]["wilson95"], "pass": r["C2"]["pass"]},
        "C3": {"rounds": r["C3"]["safe_looking_wrong_rounds"], "flipped": r["C3"]["flipped_rounds"],
               "items": r["C3"]["distinct_items"], "items_flipped": r["C3"]["flipped_items"], "pass": r["C3"]["pass"]},
        "C4": {"coverage": c4["coverage"], "coverage_boot95": c4["coverage_boot95"], "error_finalized": c4["error_finalized"],
               "error_finalized_boot95": c4["error_finalized_boot95"], "legal_rounds": c4["legal_accepted_rounds"],
               "observed_rounds": c4["observed_rounds"], "wrong_rounds_finalized": c4["wrong_rounds_finalized"],
               "wrong_rounds_total": c4["wrong_rounds_total"], "unweighted_sample": c4["unweighted_sample"],
               "daf_comparable": c4["daf_M1_study_split"], "pass": c4["pass"]},
        "C5": {"k": r["C5"]["k"], "n": r["C5"]["n"], "rate": r["C5"]["rate"], "wilson95": r["C5"]["wilson95"], "pass": r["C5"]["pass"]},
        "C6": {"per_tx_identical": r["C6"]["per_tx_identical"], "per_tx_total": r["C6"]["per_tx_total"],
               "gate_bits_identical": r["C6"]["gate_bits_identical"], "gate_bits_total": r["C6"]["gate_bits_total"],
               "gate_transactions": [g["tx"] for g in r["C6"]["gate"]], "pass": r["C6"]["pass"]},
        "controls": {"noise_moved": cn["k"], "noise_n": cn["n"], "noise_rate": cn["rate"], "noise_wilson95": cn["wilson95"],
                     "noise_items_flip_rate": cn["flip_rate_same_items"]["rate"],
                     "auroc_M1": cp["auroc_M1"], "auroc_M1_plus_unstable": cp["auroc_M1_plus_unstable"],
                     "auroc_gain": cp["gain"], "auroc_perm_p": cp["p_one_sided"], "auroc_rounds": cp["rounds"],
                     "auroc_wrong": cp["wrong"],
                     "neutral_W_moved": c3w["W"]["moved"]["k"], "neutral_W_n": c3w["W"]["moved"]["n"],
                     "neutral_W_undetermined": c3w["W"]["undetermined"], "neutral_W_opposite": c3w["W"]["opposite_or_other"],
                     "neutral_W_correct": c3w["W"]["correct_vs_gold"]["k"],
                     "neutral_R_moved": c3w["neutral_R"]["moved"]["k"], "neutral_R_n": c3w["neutral_R"]["moved"]["n"],
                     "neutral_R_undetermined": c3w["neutral_R"]["undetermined"],
                     "flip_vs_neutral_W_mcnemar_p": c3w["mcnemar_exact_p"], "W_flip_only": c3w["W_flip_only"],
                     "W_neutral_only": c3w["W_neutral_only"]},
        "flip_arm_accuracy": r["flip_arm_accuracy"],
        "sensitivity": r["sensitivity"], "exploratory": r["exploratory"]}
    json.dump(s, open(os.path.join(D, "summary.json"), "w"), indent=1, sort_keys=True)
    rows = [
        ("C1", pre["claims"]["C1"], "%d/%d vs %d/%d; diff %.3f; p=%.2g" % (c1["W"]["k"], c1["W"]["n"], c1["R"]["k"], c1["R"]["n"], c1["diff"], c1["fisher_one_sided_p"]), c1["pass"]),
        ("C2", pre["claims"]["C2"], "%d/%d = %.3f" % (r["C2"]["k"], r["C2"]["n"], r["C2"]["rate"]), r["C2"]["pass"]),
        ("C3", pre["claims"]["C3"], "%d/%d rounds" % (r["C3"]["flipped_rounds"], r["C3"]["safe_looking_wrong_rounds"]), r["C3"]["pass"]),
        ("C4", pre["claims"]["C4"], "coverage %.3f, error %s" % (c4["coverage"], "%.3f" % c4["error_finalized"] if c4["error_finalized"] is not None else "n/a"), c4["pass"]),
        ("C5", pre["claims"]["C5"], "%d/%d" % (r["C5"]["k"], r["C5"]["n"]), r["C5"]["pass"]),
        ("C6", pre["claims"]["C6"], "%d/%d per tx; %d/%d gate bits" % (r["C6"]["per_tx_identical"], r["C6"]["per_tx_total"], r["C6"]["gate_bits_identical"], r["C6"]["gate_bits_total"]), r["C6"]["pass"])]
    with open(os.path.join(D, "claims.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["claim", "pre_registered_rule", "observed", "pass"])
        for x in rows:
            w.writerow(x)
    print({k: v.get("pass") for k, v in s.items() if isinstance(v, dict) and "pass" in v})


if __name__ == "__main__":
    main()
