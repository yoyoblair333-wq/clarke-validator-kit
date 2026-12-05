"""Headline numbers (data/summary.json) and the claims table (data/claims.csv) from data/results.json,
data/power.json and data/prereg.json. Every number quoted in README.md is in summary.json."""
import csv
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "data")


def r2(x, n=2):
    return None if x is None else round(x, n)


def main():
    R = json.load(open(os.path.join(D, "results.json")))
    P = json.load(open(os.path.join(D, "power.json")))
    pre_bytes = open(os.path.join(D, "prereg.json"), "rb").read()
    pre = json.loads(pre_bytes)
    bm = R["by_mode"]
    exposed_total = R["atlas_replication"]["exposed_n"]
    share = {m: bm[m]["exposed_n"] for m in ("blind", "comparative", "noncomparative", "controlled_leader", "scripted")}
    S = {
        "prereg_written_utc": pre["written_utc"],
        "prereg_sha256": hashlib.sha256(pre_bytes).hexdigest(),
        "studionet_transactions_sent": R["C3"]["transactions_sent"],
        "affinity_rows": R["rows"],
        "atlas_replication": {"or": r2(R["atlas_replication"]["or_mh"], 3),
                              "ci": [r2(R["atlas_replication"]["ci_low"], 3), r2(R["atlas_replication"]["ci_high"], 3)],
                              "informative_same_family_seats": exposed_total},
        "informative_same_family_seats_by_mode": share,
        "by_mode": {m: {"same": [bm[m]["same_disagree"], bm[m]["same_n"]], "other": [bm[m]["other_disagree"], bm[m]["other_n"]],
                        "or": r2(bm[m]["or_mh"]), "ci": [r2(bm[m]["ci_low"]), r2(bm[m]["ci_high"])],
                        "cluster_boot_ci": [r2(x) for x in (bm[m].get("cluster_boot_ci") or [None, None])[:2]],
                        "p": bm[m]["p"], "holm_p": bm[m].get("holm_p"), "strata": bm[m]["strata_used"],
                        "transactions": bm[m]["transactions"]}
                    for m in ("comparative", "noncomparative", "blind", "sighted", "controlled_leader")},
        "C1": R["C1"], "B1": R["B1"],
        "C2": {k: R["C2"][k] for k in ("ratio", "ci_low", "ci_high", "p", "pass_")},
        "C2s": {k: R["C2s"][k] for k in ("ratio", "ci_low", "ci_high", "p", "pass_")},
        "C3": {"run": R["C3"]["run"], "gate_a_offline_inconclusive": R["C3"]["gate_a_offline_inconclusive"],
               "gate_b_power": R["C3"]["gate_b"]["power_10pp_alpha_0.05"],
               "expected_informative_seats_in_100_tx": r2(R["C3"]["gate_b"]["expected_informative_seats_in_100_tx"], 1)},
        "K1": {m: {"null_median": r2(R["K1"][m]["null_median"], 3), "null_95": [r2(R["K1"][m]["null_2.5"], 3), r2(R["K1"][m]["null_97.5"], 3)],
                   "observed": r2(R["K1"][m]["observed"], 3), "perm_p": R["K1"][m]["perm_p_one_sided"], "pass": R["K1"][m]["pass"]}
               for m in ("blind", "classified")},
        "K2": R["K2"],
        "K3": {"or": r2(R["K3"]["or_mh"]), "ci": [r2(R["K3"]["ci_low"]), r2(R["K3"]["ci_high"])], "pass": R["K3"]["pass_"],
               "same": [R["K3"]["same_disagree"], R["K3"]["same_n"]], "other": [R["K3"]["other_disagree"], R["K3"]["other_n"]]},
        "X1": {m: {"or": r2(R["X1"][m]["or_mh"]), "ci": [r2(R["X1"][m]["ci_low"]), r2(R["X1"][m]["ci_high"])],
                   "same": [R["X1"][m]["same_disagree"], R["X1"][m]["same_n"]], "other": [R["X1"][m]["other_disagree"], R["X1"][m]["other_n"]]}
               for m in ("comparative", "noncomparative", "blind")},
        "X1_ratio_blind_over_comparative": {k: R["X1"]["ratio_blind_over_comparative"][k] for k in ("ratio", "ci_low", "ci_high", "p")},
        "X2": {k: R["X2"][k] for k in ("blind_gold_leader_wrong", "blind_gold_leader_right")},
        "power": {"comparative_OR0.39_holm": P["c1"]["comparative"]["OR=0.39"]["alpha_0.0167"],
                  "comparative_OR0.39_alpha05": P["c1"]["comparative"]["OR=0.39"]["alpha_0.05"],
                  "blind_OR0.39_holm": P["c1"]["blind"]["OR=0.39"]["alpha_0.0167"],
                  "noncomparative_OR0.39_alpha05": P["c1"]["noncomparative"]["OR=0.39"]["alpha_0.05"],
                  "c2_anchoring_only": P["c2"]["anchoring_only: blind 1.0, comparative 0.39"]["comparative"],
                  "c2_anchoring_adds_half": P["c2"]["anchoring_adds_half: blind 0.39, comparative 0.26"]["comparative"],
                  "design": P["design"]},
        "blind_llm_only": {"or": r2(R["blind_llm_only"]["or_mh"]), "ci": [r2(R["blind_llm_only"]["ci_low"]), r2(R["blind_llm_only"]["ci_high"])]},
        "blind_leave_one_study_out_range": [r2(min(v["or"] for v in R["blind_leave_one_study_out"].values())),
                                            r2(max(v["or"] for v in R["blind_leave_one_study_out"].values()))],
    }
    json.dump(S, open(os.path.join(D, "summary.json"), "w"), indent=1, sort_keys=True)

    def f(x, n=2):
        return "n/a" if x is None else f"{x:.{n}f}"
    rows = [
        ["C1", "Affinity where the model sees the leader output (comparative)", "OR < 1 and Holm p < 0.05",
         f"OR {f(R['C1']['or'])} [{f(R['C1']['ci'][0])}, {f(R['C1']['ci'][1])}], Holm p {f(R['C1']['holm_p'], 3)}", "not met"
         if not R["C1"]["pass"] else "met"],
        ["B1", "Affinity where no model sees the leader output (blind)", "OR < 1 and Holm p < 0.05",
         f"OR {f(R['B1']['or'])} [{f(R['B1']['ci'][0])}, {f(R['B1']['ci'][1])}], Holm p {R['B1']['holm_p']:.1e}", "met" if R["B1"]["pass"] else "not met"],
        ["C2", "Anchoring adds: OR_blind / OR_comparative", ">= 1.5 and p < 0.05",
         f"{f(R['C2']['ratio'])} [{f(R['C2']['ci_low'])}, {f(R['C2']['ci_high'])}], p {f(R['C2']['p'], 3)}", "met" if R["C2"]["pass_"] else "not met"],
        ["C2s", "Secondary: OR_blind / OR_sighted", ">= 1.5 and p < 0.05",
         f"{f(R['C2s']['ratio'])} [{f(R['C2s']['ci_low'])}, {f(R['C2s']['ci_high'])}], p {f(R['C2s']['p'], 3)}", "met" if R["C2s"]["pass_"] else "not met"],
        ["C3", "Live top-up on gold items", "gate: offline inconclusive AND power >= 0.8 within 100 tx",
         f"gate (a) {R['C3']['gate_a_offline_inconclusive']}; gate (b) power {R['C3']['gate_b']['power_10pp_alpha_0.05']:.3f}", "not run (gate)"],
        ["K1", "Leader-family shuffle within stratum (10,000)", "null median in [0.9, 1.1]",
         f"blind null median {f(R['K1']['blind']['null_median'], 3)}; observed {f(R['K1']['blind']['observed'], 3)}, perm p {R['K1']['blind']['perm_p_one_sided']:.4f}",
         "met" if R["K1"]["blind"]["pass"] else "not met"],
        ["K2", "Controlled-leader placebo", "95% CI includes 1",
         f"OR {f(R['K2']['or'])} [{f(R['K2']['ci'][0])}, {f(R['K2']['ci'][1])}]", "met" if R["K2"]["pass"] else "not met"],
        ["K3", "Deterministic transactions", "95% CI includes 1",
         f"OR {f(R['K3']['or_mh'])} [{f(R['K3']['ci_low'])}, {f(R['K3']['ci_high'])}]", "met" if R["K3"]["pass_"] else "not met"],
    ]
    with open(os.path.join(D, "claims.csv"), "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["id", "claim", "pre_set_rule", "observed", "verdict"])
        w.writerows(rows)
    print(json.dumps({k: S[k] for k in ("C1", "B1", "C2", "C3")}, indent=1))


if __name__ == "__main__":
    main()
