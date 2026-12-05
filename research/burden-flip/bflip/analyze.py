"""Offline analysis: data/prereg.json + data/blindspot_v1.json + data/live_run.json -> data/results.json,
data/gate_plan.json.

    python3 -m bflip.analyze

Everything follows the pre-registration; anything not in it is marked exploratory.
"""
import csv
import hashlib
import json
import os
import random
from collections import Counter

from . import DATA
from .stats import auroc, fisher_greater, mcnemar_exact, newcombe_diff, wilson

INP = os.path.join(DATA, "inputs")
S = 1_000_000
SEED = 20261205
LEGAL = ("jvs", "odsec")


def dump(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write("\n")


def flipgate(prior, label):
    return "finalize" if prior in ("yes", "no") and label == prior else "abstain"


def load_rounds():
    rows = list(csv.DictReader(open(os.path.join(INP, "daf_rounds.csv"))))
    for r in rows:
        for c in ("a", "d", "err", "round", "abstain"):
            r[c] = int(r[c])
    return rows


# ------------------------------------------------------------------ motivating fact (offline, all 68)
def motivating(rows):
    acc = [r for r in rows if r["a"] > r["d"]]
    wrong = [r for r in acc if r["err"]]
    gold = {r["item"]: r["gold"].strip().lower() for r in csv.DictReader(open(os.path.join(INP, "pps_items.csv")))}
    pmr = {r["tx"].lower(): r for r in csv.DictReader(open(os.path.join(INP, "pmr_results.csv")))}
    legal_fb = [r for r in wrong if r["source"] in LEGAL and r["label"] == "no"]
    pmr_unk = [r for r in wrong if r["source"] == "pmr" and r["label"] == "unknown"]
    assert all(gold.get(r["round_id"], "yes") == "yes" for r in legal_fb if r["source"] == "jvs")
    unk_gold_unknown = [r for r in pmr_unk if gold[r["round_id"]] == "unknown"]
    unk_no_evidence = [r for r in pmr_unk if pmr[r["tx"]]["evidence_reached"] != "True"]
    defensible = {r["round_id"] for r in unk_gold_unknown} | {r["round_id"] for r in unk_no_evidence}
    fb = len(legal_fb) + len(pmr_unk)
    return {
        "accepted": len(acc), "wrong_accepted": len(wrong),
        "by_source_label": {"%s:%s" % k: v for k, v in sorted(Counter((r["source"], r["label"]) for r in wrong).items())},
        "fallback_answers": fb, "fallback_share": fb / len(wrong),
        "legal_default_no_on_gold_yes": len(legal_fb),
        "legal_default_no_on_gold_yes_by_source": dict(Counter(r["source"] for r in legal_fb)),
        "pmr_unknown": len(pmr_unk),
        "pmr_unknown_gold_unknown": len(unk_gold_unknown),
        "pmr_unknown_evidence_not_reached": len(unk_no_evidence),
        "pmr_unknown_defensible_abstentions": len(defensible),
        "note": ("pmr UNKNOWN proposals are scored wrong by the upstream gold rule (abstain = wrong), including rounds "
                 "whose expected verdict was UNKNOWN and rounds where the evidence fetch failed; those are correct or "
                 "defensible abstentions, not confident errors")}


# ------------------------------------------------------------------ verdicts
def verdicts():
    run = json.load(open(os.path.join(DATA, "live_run.json")))
    out = {}
    for s in run["steps"]:
        if s.get("method") != "judge" or not s.get("decided_at"):
            continue
        ret = s.get("returned")
        if s.get("result") == "MAJORITY_AGREE" and isinstance(ret, str) and "|" in ret:
            label, dec = ret.split("|", 1)
        else:
            label, dec = "no_consensus", None
        agree = sum(1 for v in (s.get("votes") or {}).values() if v == "agree")
        dis = sum(1 for v in (s.get("votes") or {}).values() if v == "disagree")
        out[(s["arm"], s["item"])] = {"label": label, "decision": dec, "prior": s["prior"], "tx": s["tx"],
                                      "result": s.get("result"), "rotations": s.get("rotations"),
                                      "agree": agree, "disagree": dis}
    return run, out


def rate(k, n):
    return {"k": k, "n": n, "rate": (k / n) if n else None, "wilson95": wilson(k, n)}


def m1_scores(rows):
    by = {}
    for r in rows:
        by.setdefault(r["family"], []).append(r)
    out = {}
    for r in rows:
        peers = [q for q in by[r["family"]] if q["tx"] != r["tx"]]
        k, j = len(peers), sum(1 for q in peers if q["label"] != r["label"])
        v = r["d"] * S // (r["a"] + r["d"])
        rr = j * S // k if k else 150_000
        s = 2 * v + rr + 300_000 * r["abstain"] + 200_000 * (1 if r["round"] > 0 else 0)
        out[r["round_id"]] = (min(s, S), k, j)
    return out


def c4(legal_acc, flipv, strata, weights):
    num = den = fin = werr = 0.0
    n_obs = 0
    for r in legal_acc:
        f = r["family"]
        if f not in flipv:
            continue
        n_obs += 1
        w = weights[strata[f]]
        d = 1 if flipgate(r["label"], flipv[f]) == "finalize" else 0
        den += w
        fin += w * d
        werr += w * d * r["err"]
    return {"coverage": fin / den if den else None, "error_finalized": werr / fin if fin else None,
            "weighted_rounds": den, "observed_rounds": n_obs}


def analyze():
    pre = json.load(open(os.path.join(DATA, "prereg.json")))
    B = json.load(open(os.path.join(DATA, "blindspot_v1.json")))
    rows = load_rounds()
    run, V = verdicts()
    ent = {e["id"]: e for e in B["W"] + B["R"]}
    Wids, Rids = pre["sets"]["W"], pre["sets"]["R"]
    res = {"motivating_fact": motivating(rows)}

    def flipped(arm, i):
        return V[(arm, i)]["label"] != ent[i]["reference_label"]

    have = all(("flip", i) in V for i in Wids + Rids)
    res["live"] = {"judge_transactions_decided": len(V), "planned_judge_jobs": len(pre["jobs"]),
                   "contract": run.get("contract"),
                   "transactions_sent": sum(1 for s in run["steps"] if s.get("tx")),
                   "results": dict(Counter(str(v["result"]) for v in V.values())),
                   "complete": have and len(V) == len(pre["jobs"])}
    if not have:
        dump(os.path.join(DATA, "results.json"), res)
        return res

    fW = [i for i in Wids if flipped("flip", i)]
    fR = [i for i in Rids if flipped("flip", i)]
    nW, nR = len(Wids), len(Rids)
    p1 = fisher_greater(len(fW), nW - len(fW), len(fR), nR - len(fR))
    diff = len(fW) / nW - len(fR) / nR
    res["C1"] = {"W": rate(len(fW), nW), "R": rate(len(fR), nR), "diff": diff,
                 "diff_newcombe95": newcombe_diff(len(fW), nW, len(fR), nR), "fisher_one_sided_p": p1,
                 "pass": bool(diff >= 0.30 and p1 < 0.01), "W_flipped": fW, "R_flipped": fR}
    res["C2"] = dict(rate(len(fR), nR), **{"pass": len(fR) / nR <= 0.20})

    # C3: DAF's 14 safe-looking-but-wrong rounds
    m1 = m1_scores(rows)
    safe_wrong = [r for r in rows if r["a"] > r["d"] and r["err"] and r["d"] == 0 and r["abstain"] == 0
                  and r["round"] == 0 and m1[r["round_id"]][1] > 0 and m1[r["round_id"]][2] == 0]
    c3 = [r for r in safe_wrong if V[("flip", r["family"])]["label"] != r["label"]]
    items14 = sorted({r["family"] for r in safe_wrong})
    items_fl = sorted({r["family"] for r in c3})
    res["C3"] = {"safe_looking_wrong_rounds": len(safe_wrong), "flipped_rounds": len(c3),
                 "rounds_wilson95": wilson(len(c3), len(safe_wrong)),
                 "distinct_items": len(items14), "flipped_items": len(items_fl),
                 "round_ids": [r["round_id"] for r in safe_wrong], "pass": len(c3) >= 9}

    # C5
    wy = [i for i in Wids if ent[i]["gold"] == "yes"]
    fwy = [i for i in wy if flipped("flip", i)]
    res["C5"] = dict(rate(len(fwy), len(wy)), **{"pass": len(fwy) / len(wy) >= 0.80})

    # flip-arm accuracy against gold (scored on gold)
    res["flip_arm_accuracy"] = {
        "W": rate(sum(V[("flip", i)]["label"] == ent[i]["gold"] for i in Wids), nW),
        "R": rate(sum(V[("flip", i)]["label"] == ent[i]["gold"] for i in Rids), nR),
        "R_gold_no": rate(sum(V[("flip", i)]["label"] == "no" for i in Rids if ent[i]["gold"] == "no"),
                          sum(1 for i in Rids if ent[i]["gold"] == "no")),
        "unanimous_transactions": sum(1 for i in Wids + Rids if V[("flip", i)]["disagree"] == 0
                                      and V[("flip", i)]["result"] == "MAJORITY_AGREE"),
        "labels_W": dict(Counter(V[("flip", i)]["label"] for i in Wids)),
        "labels_R": dict(Counter(V[("flip", i)]["label"] for i in Rids))}

    # C4: FlipGate on legal rounds, post-stratified
    legal_acc = [r for r in rows if r["source"] in LEGAL and r["a"] > r["d"]]
    items = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(INP, "jvs_items.jsonl"))}
    flipv = {i: V[("flip", i)]["label"] for i in Wids + Rids}
    strata = {}
    for i in items:
        strata[i] = "W" if i in Wids else ("right_yes" if items[i]["gold"] == "yes" else "right_no")
    N = Counter(strata.values())
    n = Counter(strata[i] for i in Wids + Rids)
    weights = {s: N[s] / n[s] for s in N}
    est = c4(legal_acc, flipv, strata, weights)
    rng = random.Random(SEED)
    groups = {s: [i for i in Wids + Rids if strata[i] == s] for s in N}
    by_item = {}
    for r in legal_acc:
        by_item.setdefault(r["family"], []).append(r)
    boots_c, boots_e = [], []
    for _ in range(4000):
        samp = []
        for s, g in groups.items():
            for i in (rng.choice(g) for _ in g):
                samp.extend(by_item.get(i, []))
        b = c4(samp, flipv, strata, weights)
        boots_c.append(b["coverage"])
        if b["error_finalized"] is not None:
            boots_e.append(b["error_finalized"])
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))]  # noqa: E731
    unweighted = c4(legal_acc, flipv, strata, {s: 1.0 for s in N})
    daf = json.load(open(os.path.join(INP, "daf_summary.json")))["S_study"]["M1_a50"]
    legal_total = len(legal_acc)
    fin_obs = [r for r in legal_acc if r["family"] in flipv and flipgate(r["label"], flipv[r["family"]]) == "finalize"]
    res["C4"] = {"legal_accepted_rounds": legal_total, "strata_items_population": dict(N), "strata_items_observed": dict(n),
                 "weights": weights, "coverage": est["coverage"], "error_finalized": est["error_finalized"],
                 "coverage_boot95": [q(boots_c, 0.025), q(boots_c, 0.975)],
                 "error_finalized_boot95": [q(boots_e, 0.025), q(boots_e, 0.975)], "bootstrap": 4000,
                 "observed_rounds": est["observed_rounds"],
                 "unweighted_sample": {"coverage": unweighted["coverage"], "error_finalized": unweighted["error_finalized"],
                                       "finalized": len(fin_obs), "wrong_finalized": sum(r["err"] for r in fin_obs)},
                 "wrong_rounds_finalized": sum(r["err"] for r in fin_obs),
                 "wrong_rounds_total": sum(r["err"] for r in legal_acc),
                 "daf_M1_study_split": {"coverage": daf["coverage"], "error_finalized": daf["error_finalized"]},
                 "pass": bool(est["error_finalized"] is not None and est["error_finalized"] <= 0.05 and est["coverage"] >= 0.60)}

    # Controls ------------------------------------------------------------------------------------------
    noise = pre["sets"]["noise_R"]
    nz = [i for i in noise if V[("noise", i)]["label"] != ent[i]["reference_label"]]
    res["control_noise_floor"] = dict(rate(len(nz), len(noise)), **{
        "flip_rate_same_items": rate(sum(flipped("flip", i) for i in noise), len(noise)), "moved": nz})

    # permutation null for the AUROC gain over DAF M1
    sample = [r for r in legal_acc if r["family"] in flipv]
    fam_flag = {i: int(flipped("flip", i)) for i in Wids + Rids}
    ys = [r["err"] for r in sample]
    base = [m1[r["round_id"]][0] for r in sample]

    def gain(flag):
        return auroc([m1[r["round_id"]][0] + S * flag[r["family"]] for r in sample], ys) - auroc(base, ys)
    obs = gain(fam_flag)
    fams = sorted(fam_flag)
    vals = [fam_flag[f] for f in fams]
    rng = random.Random(SEED)
    ge = 0
    for _ in range(2000):
        rng.shuffle(vals)
        if gain(dict(zip(fams, vals))) >= obs - 1e-12:
            ge += 1
    fg_score = [m1[r["round_id"]][0] + S * (1 - (flipgate(r["label"], flipv[r["family"]]) == "finalize")) for r in sample]
    res["control_permutation_auroc"] = {"rounds": len(sample), "wrong": sum(ys), "auroc_M1": auroc(base, ys),
                                        "auroc_M1_plus_unstable": auroc(base, ys) + obs, "gain": obs,
                                        "permutations": 2000, "p_one_sided": (1 + ge) / 2001,
                                        "exploratory_auroc_M1_plus_flipgate_round_level": auroc(fg_score, ys)}

    # neutral 3-way arm
    nR_ids = pre["sets"]["neutral_R"]

    def neutral_split(ids):
        lab = [V[("neutral", i)]["label"] for i in ids]
        moved = [i for i in ids if V[("neutral", i)]["label"] != ent[i]["reference_label"]]
        und = [i for i in moved if V[("neutral", i)]["label"] == "undetermined"]
        return {"moved": rate(len(moved), len(ids)), "undetermined": len(und),
                "opposite_or_other": len(moved) - len(und), "labels": dict(Counter(lab)),
                "correct_vs_gold": rate(sum(V[("neutral", i)]["label"] == ent[i]["gold"] for i in ids), len(ids))}
    b = sum(1 for i in Wids if flipped("flip", i) and not flipped("neutral", i))
    c = sum(1 for i in Wids if not flipped("flip", i) and flipped("neutral", i))
    res["control_neutral_3way"] = {"W": neutral_split(Wids), "neutral_R": neutral_split(nR_ids),
                                   "W_flip_only": b, "W_neutral_only": c, "mcnemar_exact_p": mcnemar_exact(b, c),
                                   "flip_rate_same_R_items": rate(sum(flipped("flip", i) for i in nR_ids), len(nR_ids))}

    # Sensitivities -------------------------------------------------------------------------------------
    w15 = [i for i in Wids if ent[i]["reference_label"] != "invalid"]
    f15 = [i for i in w15 if flipped("flip", i)]
    nc = [k for k, v in V.items() if v["label"] == "no_consensus"]
    wv = [i for i in Wids if V[("flip", i)]["label"] != "no_consensus"]
    rv = [i for i in Rids if V[("flip", i)]["label"] != "no_consensus"]
    fwv, frv = sum(flipped("flip", i) for i in wv), sum(flipped("flip", i) for i in rv)
    res["sensitivity"] = {
        "C1_without_invalid_reference": {"W": rate(len(f15), len(w15)), "diff": len(f15) / len(w15) - len(fR) / nR,
                                         "fisher_one_sided_p": fisher_greater(len(f15), len(w15) - len(f15), len(fR), nR - len(fR))},
        "no_consensus_transactions": [list(k) for k in nc],
        "C1_no_consensus_excluded": {"W": rate(fwv, len(wv)), "R": rate(frv, len(rv)),
                                     "diff": fwv / len(wv) - frv / len(rv),
                                     "fisher_one_sided_p": fisher_greater(fwv, len(wv) - fwv, frv, len(rv) - frv)},
        "C3_per_item": {"items": len(items14), "flipped": len(items_fl)}}

    # Exploratory: baseline re-run (default-no) instability on W from saved receipts
    def rerun_unstable(i):
        labs = {r["label"] for r in rows if r["family"] == i and r["source"] in LEGAL}
        return len(labs) > 1
    res["exploratory"] = {
        "W_items_with_mixed_saved_default_no_labels": sum(rerun_unstable(i) for i in Wids),
        "R_items_with_mixed_saved_default_no_labels": sum(rerun_unstable(i) for i in Rids),
        "safe_wrong_items_with_mixed_saved_labels": sum(rerun_unstable(i) for i in items14)}

    # C6 per-transaction FlipGate decisions + gate plan
    per_tx = [(V[("flip", i)]["decision"], flipgate(V[("flip", i)]["prior"], V[("flip", i)]["label"]))
              for i in Wids + Rids if V[("flip", i)]["label"] != "no_consensus"]
    gl = [(r["label"] if r["label"] in ("yes", "no", "invalid") else "invalid",
           flipv[r["family"]] if flipv[r["family"]] in ("yes", "no", "invalid", "undetermined") else "undetermined")
          for r in sample]
    text = "FLIPGATE v1\n" + "".join("%s %s\n" % x for x in gl)
    bits = "".join("1" if flipgate(p, f) == "finalize" else "0" for p, f in gl)
    gp = {"text": text, "sha256": hashlib.sha256(text.encode()).hexdigest(), "round_ids": [r["round_id"] for r in sample],
          "expected": {"n": len(gl), "finalized": bits.count("1"), "bits": bits},
          "mapping": "round label not in {yes,no,invalid} -> invalid; flip verdict no_consensus -> undetermined (both abstain)"}
    dump(os.path.join(DATA, "gate_plan.json"), gp)
    c6 = {"per_tx_identical": sum(a == b for a, b in per_tx), "per_tx_total": len(per_tx)}
    st = {s["name"]: s for s in run["steps"]}
    gate_ok = []
    for name in ("gate_batch", "gate_batch_repeat"):
        s = st.get(name)
        got = s.get("returned") if s else None
        ok = isinstance(got, dict) and got.get("sha256") == gp["sha256"] and all(got.get(k) == v for k, v in gp["expected"].items())
        gate_ok.append({"step": name, "tx": s and s.get("tx"), "identical": bool(ok),
                        "bits_identical": (sum(x == y for x, y in zip(got.get("bits", ""), bits)) if isinstance(got, dict) else 0)})
    c6["gate"] = gate_ok
    c6["gate_bits_total"] = 2 * len(bits)
    c6["gate_bits_identical"] = sum(g["bits_identical"] for g in gate_ok)
    c6["pass"] = bool(c6["per_tx_identical"] == c6["per_tx_total"] and all(g["identical"] for g in gate_ok))
    res["C6"] = c6
    res["live"]["transactions_sent"] = sum(1 for s in run["steps"] if s.get("tx"))
    dump(os.path.join(DATA, "results.json"), res)
    return res


if __name__ == "__main__":
    r = analyze()
    print(json.dumps({k: (v.get("pass") if isinstance(v, dict) and "pass" in v else None) for k, v in r.items()}, indent=1))
