"""One command: regenerate every number in README.md, offline.

    python reproduce.py            # full run, about 10 minutes on 2 cores
    python reproduce.py --no-sim   # re-check README, claims, verify and manifest against the existing results.json

1. checks prereg.json against prereg.sha256 (the pre-registration, committed before any simulation)
2. python -m seats.run  -> data/results.json            (all simulations; seeds in prereg.json)
3. evaluates the pre-registered claims                   -> data/claims.json
4. formats every headline number                        -> data/headline.json, and checks each appears in README.md
5. verify.py (independent code)                          -> data/verify_report.json
6. MANIFEST.json (SHA-256 of every file in the folder)
Exit code 0 only if every step passes.
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def pct(x, nd=1):
    return f"{100 * x:.{nd}f}%"


def claims(R):
    b = R["summary"]["pareto_a1.3_N50000"]
    per = R["baseline_per_replicate"]
    ratios = [s / h for s, h in zip(per["R1s"]["top10_share"], per["R1h"]["top10_share"])]
    ratios.sort()
    med_ratio = (ratios[len(ratios) // 2 - 1] + ratios[len(ratios) // 2]) / 2
    lin = R["split_controls"]["linear"]
    p2 = [r for r in lin if r["holder_points_share"] in (1e-4, 1e-3)]
    uni = R["split_controls"]["uniform"]
    acc = R["accrual"]
    null = R["summary"]["null_equal_N50000"]
    rules = ["R1h", "R1s", "R2lin_h", "R2lin_s", "R2uni_h", "R2uni_s", "R3sqrt_h", "R3sqrt_s", "R4cap3", "R4cap10"]
    null_ok = {r: null[r]["gini_holders"]["hi"] == 0.0 and abs(null[r]["top10_share"]["hi"] - 10 / 1543) < 1e-12 for r in rules}
    gain = b["R1s"]["top10_share"]["median"] - b["R3sqrt_h"]["top10_share"]["median"]
    erased = b["R3sqrt_s"]["top10_share"]["median"] - b["R3sqrt_h"]["top10_share"]["median"]
    out = {
        "P1": {"value": med_ratio, "pass": med_ratio >= 10},
        "P2_control": {"value": [[r["holder_points_share"], r["ratio"], r["ratio_lo"], r["ratio_hi"]] for r in p2],
                       "pass": all(r["ratio_lo"] >= 0.95 and r["ratio_hi"] <= 1.05 for r in p2)},
        "P3": {"value": [u["ratio"] for u in uni], "pass": all(9 <= u["ratio"] <= 11 for u in uni)},
        "P4": {"value": [acc["flash_efficiency_vs_continuous"]["snapshot"], acc["flash_1h_points"]["daily_min"]],
               "pass": acc["flash_efficiency_vs_continuous"]["snapshot"] == 24.0 and acc["flash_1h_points"]["daily_min"] == 0.0},
        "P5": {"value": [l["gen_days"] for l in acc["late_entry_continuous"]],
               "pass": max(l["gen_days"] for l in acc["late_entry_continuous"]) - min(l["gen_days"] for l in acc["late_entry_continuous"]) < 1e-6},
        "P6": {"value": b["R1s"]["nakamoto_third"]["median"], "pass": b["R1s"]["nakamoto_third"]["median"] <= 25},
        "P7": {"value": b["R1s"]["p_maj5_top1"]["median"], "pass": b["R1s"]["p_maj5_top1"]["median"] > 0.01},
        "P8": {"value": {"gain": gain, "erased": erased, "erased_fraction": erased / gain}, "pass": erased / gain >= 0.5},
        "P9_null": {"value": null_ok, "pass": all(null_ok.values())},
    }
    return out


def headline(R):
    b = R["summary"]["pareto_a1.3_N50000"]
    att = {round(r["stake_fraction"], 3): r for r in R["attacker"]}
    fair = {l["stake_gen"]: l for l in R["fairness"]["levels"]}
    lin = {r["holder_points_share"]: r for r in R["split_controls"]["linear"]}
    uni = R["split_controls"]["uniform"][0]
    C = claims(R)
    h = {
        "r1s_top10": pct(b["R1s"]["top10_share"]["median"]),
        "r1s_top10_lo": pct(b["R1s"]["top10_share"]["lo"]),
        "r1s_top10_hi": pct(b["R1s"]["top10_share"]["hi"]),
        "stake_top10": pct(b["stake"]["top10_stake_share"]["median"]),
        "r1h_top10": pct(b["R1h"]["top10_share"]["median"], 2),
        "p1_ratio": f"{C['P1']['value']:.0f}",
        "r1s_nak3": f"{b['R1s']['nakamoto_third']['median']:.0f}",
        "r1s_nak3_lo": f"{b['R1s']['nakamoto_third']['lo']:.0f}",
        "r1s_nak3_hi": f"{b['R1s']['nakamoto_third']['hi']:.0f}",
        "r1s_holders": f"{b['R1s']['entities_with_seat']['median']:.0f}",
        "r1s_gini": f"{b['R1s']['gini_holders']['median']:.2f}",
        "r1s_p5top1": pct(b["R1s"]["p_maj5_top1"]["median"], 2),
        "r1s_p5top10": pct(b["R1s"]["p_maj5_top10"]["median"]),
        "r1s_p57top10": pct(b["R1s"]["p_maj5then7_top10"]["median"], 1),
        "r1h_cutoff_gen": f"{b['stake']['cutoff_points_R1h']['median'] / 30:,.0f}",
        "r1s_gen_per_seat": f"{b['stake']['gen_per_seat_R1s']['median']:,.0f}",
        "n_ge_42k": f"{b['stake']['n_ge_42k']['median']:.0f}",
        "att5_r1s_share": pct(att[0.05]["R1s_attacker_split"]["seat_share"]),
        "att5_r1s_p5": pct(att[0.05]["R1s_attacker_split"]["p_maj5"]),
        "att5_r1s_p57": pct(att[0.05]["R1s_attacker_split"]["p_maj5then7"]),
        "att1_r1s_share": pct(att[0.01]["R1s_attacker_split"]["seat_share"]),
        "att10_r1s_share": pct(att[0.1]["R1s_attacker_split"]["seat_share"]),
        "att10_r1s_p5": pct(att[0.1]["R1s_attacker_split"]["p_maj5"]),
        "att5_r2_share": pct(att[0.05]["R2lin_attacker_split"]["seat_share"]),
        "att5_r2_p5": pct(att[0.05]["R2lin_attacker_split"]["p_maj5"], 2),
        "att10_r2_share": pct(att[0.1]["R2lin_attacker_split"]["seat_share"]),
        "att10_r2_p5": pct(att[0.1]["R2lin_attacker_split"]["p_maj5"]),
        "att5_r3_share": pct(att[0.05]["R3sqrt_attacker_split"]["seat_share"]),
        "att5_r4_seats": f"{att[0.05]['R4cap3_enforced']['seats_median']}",
        "fair_1000": pct(fair[1000]["p_seat"]),
        "fair_10000": pct(fair[10000]["p_seat"]),
        "fair_42000": pct(fair[42000]["p_seat"]),
        "fair_100": pct(fair[100]["p_seat"], 2),
        "fair_250000": pct(fair[250000]["p_seat"]),
        "lin_split_1e-3": f"{lin[1e-3]['ratio']:.2f}",
        "lin_split_1e-3_lo": f"{lin[1e-3]['ratio_lo']:.2f}",
        "lin_split_1e-3_hi": f"{lin[1e-3]['ratio_hi']:.2f}",
        "lin_split_1e-4": f"{lin[1e-4]['ratio']:.2f}",
        "lin_split_1e-4_lo": f"{lin[1e-4]['ratio_lo']:.2f}",
        "lin_split_1e-4_hi": f"{lin[1e-4]['ratio_hi']:.2f}",
        "uni_split": f"{uni['ratio']:.2f}",
        "r2lin_s_top10": pct(b["R2lin_s"]["top10_share"]["median"]),
        "r2lin_s_nak3": f"{b['R2lin_s']['nakamoto_third']['median']:.0f}",
        "r3sqrt_s_top10": pct(b["R3sqrt_s"]["top10_share"]["median"]),
        "r4cap3_nak3": f"{b['R4cap3']['nakamoto_third']['median']:.0f}",
        "r4cap10_nak3": f"{b['R4cap10']['nakamoto_third']['median']:.0f}",
        "p8_erased": pct(C["P8"]["value"]["erased_fraction"]),
        "claims_passed": f"{sum(c['pass'] for c in C.values())} of {len(C)}",
    }
    # sweep table rows
    for name, s in R["summary"].items():
        if name.startswith("null"):
            continue
        h[f"sweep_{name}_top10"] = pct(s["R1s"]["top10_share"]["median"])
        h[f"sweep_{name}_nak3"] = f"{s['R1s']['nakamoto_third']['median']:.0f}"
        h[f"sweep_{name}_r2top10"] = pct(s["R2lin_s"]["top10_share"]["median"])
        h[f"sweep_{name}_stake10"] = pct(s["stake"]["top10_stake_share"]["median"])
    return h


def main():
    want = open(os.path.join(HERE, "prereg.sha256")).read().split()[0]
    if sha(os.path.join(HERE, "prereg.json")) != want:
        sys.exit("prereg.json changed after registration")
    print("prereg.json: SHA-256 matches prereg.sha256")
    if "--no-sim" not in sys.argv:
        r = subprocess.run([sys.executable, "-m", "seats.run"], cwd=HERE)
        if r.returncode:
            sys.exit(r.returncode)
    R = json.load(open(os.path.join(D, "results.json")))
    if R["prereg_sha256"] != want:
        sys.exit("results.json was not produced under the registered prereg.json")
    C = claims(R)
    json.dump(C, open(os.path.join(D, "claims.json"), "w"), indent=1)
    for k, v in C.items():
        print(f"claim {k}: {'PASS' if v['pass'] else 'FAIL'}  {v['value']}")
    H = headline(R)
    json.dump(H, open(os.path.join(D, "headline.json"), "w"), indent=1)
    readme = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()
    missing = []
    for k, v in H.items():
        tag = "{" + k + "}"
        if tag in readme:
            missing.append(f"{k}: README still has a placeholder")
        if k.startswith("sweep_"):
            continue
        if v not in readme:
            missing.append(f"{k} = {v}")
    for name in R["summary"]:
        if name.startswith("null"):
            continue
        row = " | ".join(H[f"sweep_{name}_{c}"] for c in ("stake10", "top10", "nak3", "r2top10"))
        if row not in readme:
            missing.append(f"sweep row {name}: {row}")
    if missing:
        print("README numbers not found:\n  " + "\n  ".join(missing))
        sys.exit(1)
    print(f"README.md: all {len(H)} headline numbers match results.json")
    r = subprocess.run([sys.executable, "verify.py"], cwd=HERE)
    if r.returncode:
        sys.exit(r.returncode)
    files = []
    for root, _, fs in os.walk(HERE):
        if "__pycache__" in root:
            continue
        for f in sorted(fs):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, HERE)
            if rel in ("MANIFEST.json", "data/run.log") or rel.endswith(".pyc"):
                continue
            files.append({"path": rel, "sha256": sha(p), "bytes": os.path.getsize(p)})
    files.sort(key=lambda x: x["path"])
    json.dump({"study": "research/premainnet-seat-allocation", "prereg_sha256": want, "files": files},
              open(os.path.join(HERE, "MANIFEST.json"), "w"), indent=1)
    print(f"MANIFEST.json: {len(files)} files")
    print("reproduce: all steps passed")


if __name__ == "__main__":
    main()
