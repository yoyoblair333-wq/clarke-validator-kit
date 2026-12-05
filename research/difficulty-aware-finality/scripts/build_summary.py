"""data/results.json + data/live_compare.json -> data/summary.json and data/claims.csv (verdicts by the prereg rules)."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")


def slim(x):
    return {k: v for k, v in x.items() if k != "trace"}


def main():
    r = json.load(open(os.path.join(D, "results.json")))
    lc_p = os.path.join(D, "live_compare.json")
    lc = json.load(open(lc_p)) if os.path.exists(lc_p) else None
    X = r["exploratory_not_preregistered"]
    s = {"data": r["data"], "prereg_sha256_note": "see MANIFEST.json for data/prereg.json"}
    for sp in ("S_time", "S_study"):
        o = r[sp]
        s[sp] = {k: (slim(v) if isinstance(v, dict) else v) for k, v in o.items()
                 if k not in ("auroc", "M1_tertiles", "M2_calibration", "finalized_wrong_rounds")}
        s[sp]["auroc_M1"], s[sp]["auroc_B1"], s[sp]["auroc_M2"] = o["auroc"]["M1"], o["auroc"]["B1"], o["auroc"]["M2"]
        s[sp]["M1_tertiles"] = o["M1_tertiles"]
        s[sp]["M2_brier_skill"] = o["M2_calibration"]["brier_skill"]
        s[sp]["finalized_wrong_rounds_M1_a50"] = len(o["finalized_wrong_rounds"])
    s["H1b"] = r["H1b_random"]
    s["H2"] = r["H2_bootstrap"]
    s["C1"] = r["C1_null"]
    s["X1"] = X["X1_invisible_errors"]
    s["X3"] = X["X3_operating_curve_random_splits"]
    s["X4"] = X["X4_min_calibration_rounds"]
    s["X5"] = X["X5_study_split_without_odsec"]
    s["X6"] = X["X6_signal_auroc_all_accepted"]
    if lc:
        s["H4"] = {k: lc[k] for k in ("contract", "transactions_sent", "identical", "total", "decisions_identical",
                                      "decisions_total", "results", "pass")}
    st, sd = r["S_time"], r["S_study"]
    m = st["M1_a50"]
    h1 = m["finalized"] > 0 and m["error_finalized"] <= 0.05 and m["coverage"] >= 0.25
    h1b = all(r["H1b_random"][a]["mean_error_finalized"] is not None and
              r["H1b_random"][a]["mean_error_finalized"] <= al for a, al in (("a50", 0.05), ("a100", 0.10)))
    h2 = r["H2_bootstrap"]["ci95"][0] > 0 and m["finalized"] > 0 and m["error_finalized"] <= 0.05
    h3m = sd["M1_a50"]
    h3 = h3m["finalized"] == 0 or h3m["error_finalized"] <= 0.05
    c1 = r["C1_null"]
    c1p = c1["coverage_gain_over_B1"] <= 0.02 and (c1["mean_error_when_finalizing"] is None or
                                                   c1["mean_error_when_finalizing"] <= 0.07)
    t = [x["error"] for x in st["M1_tertiles"]]
    c2 = t[0] <= t[1] <= t[2] and st["M2_calibration"]["brier_skill"] > 0
    f = lambda v: "n/a" if v is None else ("%.3f" % v)  # noqa: E731
    rows = [
        ["H1", "S_time M1 alpha 0.05: error <= 0.05 and coverage >= 0.25",
         "coverage %s (%d/%d), threshold %d" % (f(m["coverage"]), m["finalized"], m["n_test"], m["threshold"]),
         "not met" if not h1 else "met"],
        ["H1b", "500 random family splits: mean finalized error <= alpha (0.05 and 0.10)",
         "a50 %s over %d splits; a100 %s over %d splits" % (f(r["H1b_random"]["a50"]["mean_error_finalized"]),
                                                             r["H1b_random"]["a50"]["splits_finalizing"],
                                                             f(r["H1b_random"]["a100"]["mean_error_finalized"]),
                                                             r["H1b_random"]["a100"]["splits_finalizing"]),
         "met" if h1b else "not met"],
        ["H2", "S_time coverage(M1) - coverage(B1) > 0, CI excl. 0, M1 error <= alpha",
         "diff %s CI [%s, %s]" % (f(r["H2_bootstrap"]["diff"]), f(r["H2_bootstrap"]["ci95"][0]), f(r["H2_bootstrap"]["ci95"][1])),
         "met" if h2 else "not met"],
        ["H3", "S_study M1 alpha 0.05: error among finalized <= 0.05",
         "error %s (%d/%d wrong), coverage %s" % (f(h3m["error_finalized"]), h3m["wrong_finalized"], h3m["finalized"], f(h3m["coverage"])),
         "met" if h3 else "not met"],
        ["H4", "on chain = offline, 100%", ("%d/%d outputs, %d/%d decisions" % (lc["identical"], lc["total"], lc["decisions_identical"],
                                                                             lc["decisions_total"])) if lc else "not run",
         ("met" if lc and lc["pass"] else "not met") if lc else "pending"],
        ["C1", "shuffled-score null: coverage gain over B1 <= 0.02",
         "null coverage %s, gain %s" % (f(c1["mean_coverage"]), f(c1["coverage_gain_over_B1"])), "met" if c1p else "not met"],
        ["C2", "M1 tertile errors non-decreasing and M2 Brier skill > 0 (S_time)",
         "tertiles %s; Brier skill %s" % ("/".join(f(x) for x in t), f(st["M2_calibration"]["brier_skill"])), "met" if c2 else "not met"],
    ]
    s["verdicts"] = {x[0]: x[3] for x in rows}
    json.dump(s, open(os.path.join(D, "summary.json"), "w"), indent=1, sort_keys=True)
    with open(os.path.join(D, "claims.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "preregistered_pass_rule", "observed", "verdict"])
        w.writerows(rows)
    print(json.dumps(s["verdicts"]))


if __name__ == "__main__":
    main()
