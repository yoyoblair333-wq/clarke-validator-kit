"""data/results.json + data/live_compare.json -> data/summary.json (headline numbers) and data/claims.csv."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

HEADLINE = ["accepted", "accepted_wrong", "W_run", "R_run", "S1.auroc", "S1.n_pos", "S1.n_neg", "S1.perm_p",
            "S1_run.auroc", "S1_label_no.auroc", "S1_pred_disagree.auroc", "S2.fix", "S2.n_w", "S2.break", "S2.n_r",
            "S2_all.sp_correct", "S2_all.verdict_correct", "S2_all.flips_on_unanimous",
            "S3_offline.leader.brier_ppm", "S3_offline.seats.brier_ppm", "S3_offline.leader.ece_ppm",
            "S3_offline.seats.ece_ppm", "const_baseline.brier_skill", "score_text_sha256"]


def get(d, path):
    for p in path.split("."):
        d = d[p]
    return d


def main():
    res = json.load(open(os.path.join(DATA, "results.json")))
    cmp_path = os.path.join(DATA, "live_compare.json")
    cmp = json.load(open(cmp_path)) if os.path.exists(cmp_path) else {"pass": False, "identical": 0, "total": 0}
    run = json.load(open(os.path.join(DATA, "live", "run.json")))
    s1, s2 = res["S1"], res["S2"]
    claims = [
        {"id": "S1", "claim": "Leader stated confidence separates W from R", "rule": "AUROC >= 0.70",
         "observed": "AUROC %.3f [%.3f, %.3f]; permutation p = %.3f" % (s1["auroc"], *s1["ci95"], s1["perm_p"]),
         "n": "%d W / %d R" % (s1["n_pos"], s1["n_neg"]), "expected": "not met",
         "verdict": "met" if s1["pass"] else "not met"},
        {"id": "S2", "claim": "SP-corrected labels fix W without breaking R", "rule": "fix >= 25% and break <= 10%",
         "observed": "fix %d/%d, break %d/%d" % (s2["fix"], s2["n_w"], s2["break"], s2["n_r"]),
         "n": "%d wrong W / %d right R" % (s2["n_w"], s2["n_r"]), "expected": "not met",
         "verdict": "met" if s2["pass"] else "not met"},
        {"id": "S3", "claim": "On-chain Brier/calibration tables = offline", "rule": "100% identical, 2 transactions",
         "observed": "%d of %d score() returns identical" % (cmp["identical"], cmp["total"]),
         "n": "%d seat reports" % res["score_text_lines"], "expected": "met",
         "verdict": "met" if cmp.get("pass") else "not met"},
    ]
    with open(os.path.join(DATA, "claims.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(claims[0]))
        w.writeheader()
        w.writerows(claims)
    summ = {"study": "self-report-signals", "network": "studionet (chain 61999)",
            "contract": run["contract"].get("address"), "transactions_sent": run["sent"],
            "prereg_sha256": run.get("prereg_sha256"), "claims": claims,
            "headline_paths": HEADLINE, "headline": {p: get(res, p) for p in HEADLINE},
            "S3_live": {k: cmp.get(k) for k in ("identical", "total", "pass")}}
    json.dump(summ, open(os.path.join(DATA, "summary.json"), "w"), indent=1)
    print(json.dumps(claims, indent=1))


if __name__ == "__main__":
    main()
