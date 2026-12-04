"""Producer: every pre-registered claim, control and sensitivity.

    python -m pps.analyze   -> data/matrix.csv (+ .sha256), data/scores.csv, data/bootstrap.json, data/summary.json

Reads data/items.csv, data/reports.csv and data/prereg.json. If data/live_run.json exists, the on-chain scores
are compared with the offline ones (C3).
"""
import csv
import hashlib
import json
import math
import os
import random
from collections import defaultdict

import numpy as np
from scipy import stats as sst

from . import DATA, KIT_COMMIT
from .ca import ca_exact, ca_float, ppm
from .dmi import dmi_scores

SEED = 20261204
MIN_ITEMS = 30
N_BOOT_C1 = 2000
N_BOOT_C2 = 1000
N_PERM = 1000
PROBES = ("S_always_agree", "S_constant_yes", "S_random")


def load():
    items = list(csv.DictReader(open(os.path.join(DATA, "items.csv"))))
    reports = list(csv.DictReader(open(os.path.join(DATA, "reports.csv"))))
    for it in items:
        for k in ("round", "proposal_correct", "abstain", "affirmative", "n_reports", "n_reject"):
            it[k] = int(it[k])
    for r in reports:
        r["report"] = int(r["report"])
        r["vote_correct"] = int(r["vote_correct"])
    return items, reports


def probe_rows(item_ids, affirmative, seed):
    """Synthetic seats on every item: always agree, constant 'yes' answer, random (p = 1/2)."""
    rng = random.Random(seed)
    out = []
    for t in item_ids:
        out.append((t, "S_always_agree", 1, "probe"))
        out.append((t, "S_constant_yes", affirmative[t], "probe"))
        out.append((t, "S_random", 1 if rng.random() < 0.5 else 0, "probe"))
    return out


def real_rows(reports, keep=None):
    return [(r["item"], r["vid"], r["report"], "real") for r in reports if keep is None or r["item"] in keep]


def accuracy(reports, keep=None):
    n, k = defaultdict(int), defaultdict(int)
    for r in reports:
        if keep is None or r["item"] in keep:
            n[r["vid"]] += 1
            k[r["vid"]] += r["vote_correct"]
    return {v: k[v] / n[v] for v in n}, dict(n), dict(k)


def majority_scores(rows):
    """Share of an agent's reports equal to the round majority of real reports plus the leader's endorse."""
    by = defaultdict(list)
    for t, a, r, kind in rows:
        by[t].append((a, r, kind))
    agree, n = defaultdict(int), defaultdict(int)
    for t, reps in by.items():
        ones = 1 + sum(r for _, r, k in reps if k == "real")
        zeros = sum(1 - r for _, r, k in reps if k == "real")
        maj = 1 if ones >= zeros else 0
        for a, r, _ in reps:
            n[a] += 1
            agree[a] += int(r == maj)
    return {a: agree[a] / n[a] for a in n}


def spearman(x, y):
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return float("nan")
    return float(sst.spearmanr(x, y).statistic)


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def resample(items_ids, rng):
    """Bootstrap items with replacement; duplicated items get distinct ids."""
    pick = [items_ids[rng.randrange(len(items_ids))] for _ in items_ids]
    return [(f"{t}#{i}", t) for i, t in enumerate(pick)]


def boot_rows(pick, by_item_real):
    out = []
    for new, old in pick:
        for a, r in by_item_real[old]:
            out.append((new, a, r, "real"))
    return out


def ranks_low(scores, pool):
    """Rank 1 = lowest score; ties share the average rank."""
    vals = [scores.get(a, float("nan")) for a in pool]
    r = sst.rankdata(vals, method="average")
    return dict(zip(pool, r))


def bottom3(scores, eligible):
    probe_max = max(scores[p] for p in PROBES)
    return all(scores[v] > probe_max for v in eligible)


def run():
    items, reports = load()
    prereg = json.load(open(os.path.join(DATA, "prereg.json")))
    ids = sorted(it["item"] for it in items)
    affirm = {it["item"]: it["affirmative"] for it in items}
    src = {it["item"]: it["source"] for it in items}
    real = real_rows(reports)
    probes = probe_rows(ids, affirm, SEED)
    rows = real + probes

    # ---- scores on the full data, every way
    ca_x, ca_pairs, ca_items, ca_info = ca_exact(rows)
    ca_f, _, _, _ = ca_float(rows)
    ca_real_only, _, _, _ = ca_exact(real)
    dmi_f, dmi_pairs = dmi_scores(rows)
    maj = majority_scores(rows)
    acc, n_rep, k_rep = accuracy(reports)
    pcmap = {it["item"]: it["proposal_correct"] for it in items}
    for p in PROBES:                                     # what gold accuracy would the synthetic seats have had?
        pr = [r for t, a, r, k in probes if a == p]
        pt = [t for t, a, r, k in probes if a == p]
        k_rep[p] = sum(int(r == pcmap[t]) for r, t in zip(pr, pt))
        n_rep[p] = len(pr)
        acc[p] = k_rep[p] / n_rep[p]
    vids = sorted({r["vid"] for r in reports})
    eligible = [v for v in vids if ca_items.get(v, 0) >= MIN_ITEMS]
    # source-adjusted accuracy: mean over a validator's reports of (vote_correct - its source's mean)
    smean = defaultdict(list)  # (probes are excluded from the source means and from acc_adj)
    for r in reports:
        smean[src[r["item"]]].append(r["vote_correct"])
    smean = {s: sum(v) / len(v) for s, v in smean.items()}
    adj = defaultdict(list)
    for r in reports:
        adj[r["vid"]].append(r["vote_correct"] - smean[src[r["item"]]])
    acc_adj = {v: sum(x) / len(x) for v, x in adj.items()}

    # ---- matrix for the contract (integers only)
    seat_ix = {v: i for i, v in enumerate(vids)}
    for j, p in enumerate(PROBES):
        seat_ix[p] = len(vids) + j
    item_ix = {t: i for i, t in enumerate(ids)}
    lines = ["item,seat,report,kind"]
    for t, a, r, k in sorted(rows, key=lambda x: (item_ix[x[0]], seat_ix[x[1]])):
        lines.append(f"{item_ix[t]},{seat_ix[a]},{r},{0 if k == 'real' else 1}")
    matrix = "\n".join(lines) + "\n"
    open(os.path.join(DATA, "matrix.csv"), "w").write(matrix)
    msha = hashlib.sha256(matrix.encode()).hexdigest()
    json.dump({"matrix_sha256": msha, "seats": {str(i): a for a, i in seat_ix.items()},
               "items": {str(i): t for t, i in item_ix.items()}},
              open(os.path.join(DATA, "matrix_index.json"), "w"), indent=1, sort_keys=True)
    offline_ppm = {seat_ix[a]: ppm(s) for a, s in ca_x.items()}
    # the exact list the contract returns: "seat:ppm:pairs:items", ordered by seat
    offline_list = ["%d:%d:%d:%d" % (seat_ix[a], ppm(ca_x[a]), ca_pairs[a], ca_items[a])
                    for a in sorted(ca_x, key=lambda a: seat_ix[a])]
    offline_list_sha = hashlib.sha256(json.dumps(offline_list).encode()).hexdigest()

    # ---- per-agent table
    with open(os.path.join(DATA, "scores.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["agent", "seat", "kind", "reports", "rejects", "scored_items", "ca_pairs", "ca_ppm", "ca_float",
                    "dmi", "dmi_pairs", "majority_agreement", "gold_accuracy", "gold_correct", "source_adjusted_accuracy",
                    "eligible"])
        for a in vids + list(PROBES):
            nrej = sum(1 for t, b, r, k in rows if b == a and r == 0)
            nr = sum(1 for t, b, r, k in rows if b == a)
            w.writerow([a, seat_ix[a], "real" if a in vids else "probe", nr, nrej, ca_items.get(a, 0), ca_pairs.get(a, 0),
                        offline_ppm.get(seat_ix[a], ""), round(ca_f[a], 9) if a in ca_f else "",
                        round(dmi_f[a], 9) if a in dmi_f else "", dmi_pairs.get(a, 0), round(maj.get(a, float("nan")), 6),
                        round(acc[a], 6) if a in acc else "", k_rep.get(a, ""), round(acc_adj[a], 6) if a in acc_adj else "",
                        int(a in eligible)])

    # ---- C1
    xs = [float(ca_x[v]) for v in eligible]
    ys = [acc[v] for v in eligible]
    rho = spearman(xs, ys)
    rho_dmi = spearman([dmi_f.get(v, 0.0) for v in eligible], ys)
    rho_maj = spearman([maj[v] for v in eligible], ys)
    rho_adj = spearman(xs, [acc_adj[v] for v in eligible])
    rng = random.Random(SEED)
    by_item_real = defaultdict(list)
    by_item_rep = defaultdict(list)
    for r in reports:
        by_item_real[r["item"]].append((r["vid"], r["report"]))
        by_item_rep[r["item"]].append(r)
    boot_rho, boot_rho_dmi = [], []
    for b in range(N_BOOT_C1):
        pick = resample(ids, rng)
        br = boot_rows(pick, by_item_real)
        sc, _, _, _ = ca_float(br)
        ac = defaultdict(list)
        for new, old in pick:
            for r in by_item_rep[old]:
                ac[r["vid"]].append(r["vote_correct"])
        el = [v for v in eligible if v in sc and ac.get(v)]
        boot_rho.append(spearman([sc[v] for v in el], [sum(ac[v]) / len(ac[v]) for v in el]))
        if b < 500:
            dm, _ = dmi_scores(br)
            boot_rho_dmi.append(spearman([dm.get(v, 0.0) for v in el], [sum(ac[v]) / len(ac[v]) for v in el]))
    ci = lambda arr: [round(float(np.nanpercentile(arr, 2.5)), 4), round(float(np.nanpercentile(arr, 97.5)), 4)]
    c1 = {"eligible_validators": len(eligible), "min_scored_items": MIN_ITEMS, "spearman_ca_vs_gold": round(rho, 4),
          "ci95_item_bootstrap": ci(boot_rho), "bootstrap_resamples": N_BOOT_C1,
          "spearman_dmi_vs_gold": round(rho_dmi, 4), "ci95_dmi": ci(boot_rho_dmi), "dmi_resamples": len(boot_rho_dmi),
          "spearman_majority_vs_gold": round(rho_maj, 4),
          "spearman_ca_vs_source_adjusted_gold": round(rho_adj, 4),
          "threshold": 0.5, "pass": bool(rho >= 0.5) if eligible and len(eligible) >= 5 else None,
          "testable": len(eligible) >= 5}

    # ---- C2
    pool = eligible + list(PROBES)
    full_bottom = bottom3(ca_x, eligible)
    rng2 = random.Random(SEED + 1)
    hits = 0
    per_probe_bottom3 = defaultdict(int)
    probe_ranks = defaultdict(list)
    maj_top_half = 0
    for b in range(N_BOOT_C2):
        pick = resample(ids, rng2)
        br = boot_rows(pick, by_item_real)
        br += probe_rows([n for n, _ in pick], {n: affirm[o] for n, o in pick}, SEED * 1000 + b)
        sc, _, _, _ = ca_float(br)
        if not all(p in sc for p in PROBES) or not all(v in sc for v in eligible):
            continue
        hits += bottom3(sc, eligible)
        rk = ranks_low(sc, pool)
        for p in PROBES:
            probe_ranks[p].append(rk[p])
            per_probe_bottom3[p] += int(all(sc[v] > sc[p] for v in eligible))
        mj = majority_scores(br)
        rmj = ranks_low(mj, pool)
        maj_top_half += int(rmj["S_always_agree"] > len(pool) / 2)
    full_ranks = ranks_low({a: float(ca_x[a]) for a in ca_x}, pool)
    maj_ranks = ranks_low(maj, pool)
    c2 = {"pool": len(pool), "probes": list(PROBES),
          "share_resamples_all_three_probes_bottom3": round(hits / N_BOOT_C2, 4), "resamples": N_BOOT_C2,
          "ci95_wilson": wilson(hits, N_BOOT_C2), "threshold": 0.95, "pass": hits / N_BOOT_C2 >= 0.95,
          "full_data_all_three_bottom3": full_bottom,
          "full_data_ca_ppm": {p: ppm(ca_x[p]) for p in PROBES},
          "full_data_rank_from_bottom": {p: float(full_ranks[p]) for p in PROBES},
          "share_resamples_probe_below_every_real": {p: round(per_probe_bottom3[p] / N_BOOT_C2, 4) for p in PROBES},
          "median_rank_from_bottom": {p: float(np.median(probe_ranks[p])) for p in PROBES},
          "probe_gold_accuracy": {p: [k_rep[p], n_rep[p], round(acc[p], 4)] for p in PROBES},
          "eligible_real_gold_accuracy_range": [round(min(acc[v] for v in eligible), 4), round(max(acc[v] for v in eligible), 4)],
          "eligible_real_with_gold_accuracy_below_always_agree": sum(1 for v in eligible if acc[v] < acc["S_always_agree"]),
          "eligible_real_ca_ppm_range": [min(ppm(ca_x[v]) for v in eligible), max(ppm(ca_x[v]) for v in eligible)],
          "eligible_real_with_ca_at_or_below_always_agree": sum(1 for v in eligible if ca_x[v] <= ca_x["S_always_agree"]),
          "contrast_majority": {
              "always_agree_majority_agreement": round(maj["S_always_agree"], 4),
              "always_agree_rank_from_bottom": float(maj_ranks["S_always_agree"]),
              "top_half": bool(maj_ranks["S_always_agree"] > len(pool) / 2),
              "share_resamples_top_half": round(maj_top_half / N_BOOT_C2, 4),
              "eligible_real_majority_agreement_range": [round(min(maj[v] for v in eligible), 4),
                                                         round(max(maj[v] for v in eligible), 4)]}}

    # ---- nulls
    rng3 = random.Random(SEED + 2)
    rho_lab, rho_id = [], []
    by_src = defaultdict(list)
    for it in items:
        by_src[it["source"]].append(it)
    for b in range(N_PERM):
        # (a) gold labels permuted across items within source; vote correctness recomputed from the new gold
        newpc = {}
        for s, its in by_src.items():
            golds = [it["gold"] for it in its]
            rng3.shuffle(golds)
            for it, g in zip(its, golds):
                ok = (it["leader_label"] == g) and not it["abstain"]
                newpc[it["item"]] = int(ok)
        ac = defaultdict(list)
        for r in reports:
            ac[r["vid"]].append(int(r["report"] == newpc[r["item"]]))
        rho_lab.append(spearman(xs, [sum(ac[v]) / len(ac[v]) for v in eligible]))
        # (b) validator identities permuted across all reports
        ids_perm = [r["vid"] for r in reports]
        rng3.shuffle(ids_perm)
        seen = set()
        pr = []
        for r, v in zip(reports, ids_perm):
            pr.append((r["item"], v, r["report"], "real"))
        # an agent can only report once per item: keep the first, as the shuffle may double up
        pr2 = []
        for t, v, rep, k in pr:
            if (t, v) not in seen:
                seen.add((t, v))
                pr2.append((t, v, rep, k))
        sc, _, _, _ = ca_float(pr2)
        el = [v for v in eligible if v in sc]
        rho_id.append(spearman([sc[v] for v in el], [acc[v] for v in el]))
    med = lambda arr: round(float(np.nanmedian(np.abs(arr))), 4)
    nulls = {"label_shuffle": {"permutations": N_PERM, "median_abs_rho": med(rho_lab),
                               "share_abs_rho_below_0_2": round(float(np.nanmean(np.abs(rho_lab) < 0.2)), 4),
                               "pass": med(rho_lab) < 0.2},
             "identity_shuffle": {"permutations": N_PERM, "median_abs_rho": med(rho_id),
                                  "share_abs_rho_below_0_2": round(float(np.nanmean(np.abs(rho_id) < 0.2)), 4),
                                  "pass": med(rho_id) < 0.2},
             "observed_rho_percentile_in_label_null": round(float(np.nanmean(np.array(rho_lab) >= rho)), 4) if not math.isnan(rho) else None}

    # ---- sensitivities
    def sens(keep, name):
        rr = real_rows(reports, keep)
        sc, _, it_, _ = ca_exact(rr)
        ac, n, _ = accuracy(reports, keep)
        el = [v for v in vids if it_.get(v, 0) >= MIN_ITEMS]
        return {"name": name, "items": len(keep), "eligible": len(el),
                "spearman_ca_vs_gold": round(spearman([float(sc[v]) for v in el], [ac[v] for v in el]), 4)}
    sensitivities = [
        sens({it["item"] for it in items if not it["abstain"]}, "drop abstain or invalid proposals"),
        sens({it["item"] for it in items if it["round"] == 0}, "round 0 only"),
        sens({it["item"] for it in items if it["source"] != "pmr"}, "without prediction-market-resolution"),
        {"name": "real-only matrix (no probes in the data at all)",
         "max_abs_ppm_difference_for_real_validators": max(abs(ppm(ca_real_only[v]) - ppm(ca_x[v])) for v in vids)},
    ]

    # ---- descriptive
    split_items = sum(1 for it in items if it["n_reject"] > 0)
    n_rej = sum(1 for r in reports if r["report"] == 0)
    rej_validators = sum(1 for v in vids if any(r["report"] == 0 for r in reports if r["vid"] == v))
    elig_no_reject = sum(1 for v in eligible if not any(r["report"] == 0 for r in reports if r["vid"] == v))
    correct = sum(r["vote_correct"] for r in reports)
    vc_rej = sum(r["vote_correct"] for r in reports if r["report"] == 0)
    vc_end = sum(r["vote_correct"] for r in reports if r["report"] == 1)

    # ---- C3 (only if a live run exists)
    c3 = {"status": "not run"}
    live_p = os.path.join(DATA, "live_run.json")
    if os.path.exists(live_p):
        live = json.load(open(live_p))
        comp = [s for s in live.get("steps", []) if s.get("method") == "compute" and isinstance(s.get("returned"), dict)]
        if comp:
            outs = []
            for s in comp:
                ret = s["returned"]
                chain = {int(x.split(":")[0]): int(x.split(":")[1]) for x in ret.get("scores", [])}
                outs.append({"tx": s["tx"], "result": s.get("result"),
                             "scores_sha256_on_chain": hashlib.sha256(json.dumps(ret.get("scores")).encode()).hexdigest(),
                             "byte_identical": ret.get("scores") == offline_list,
                             "matrix_sha256_on_chain": ret.get("matrix_sha256"),
                             "identical": chain == offline_ppm and ret.get("matrix_sha256") == msha,
                             "seats": len(chain),
                             "mismatches": sorted(k for k in set(chain) | set(offline_ppm) if chain.get(k) != offline_ppm.get(k))})
            c3 = {"status": "run", "computations": outs, "scores_sha256_offline": offline_list_sha,
                  "pass": all(o["identical"] and o["byte_identical"] for o in outs) and bool(outs),
                  "transactions_sent": sum(1 for s in live["steps"] if s.get("tx")),
                  "contract": live.get("contract")}

    summary = {
        "study": "research/peer-prediction-scoring", "kit_commit": KIT_COMMIT,
        "prereg_sha256": hashlib.sha256(open(os.path.join(DATA, "prereg.json"), "rb").read()).hexdigest(),
        "prereg_written_at": prereg["written_at_utc"],
        "data": {"items": len(items), "items_by_source": {s: len(v) for s, v in by_src.items()},
                 "reports": len(reports), "validators": len(vids), "eligible_validators": len(eligible),
                 "split_items": split_items, "reject_votes": n_rej, "validators_with_any_reject": rej_validators,
                 "eligible_validators_with_no_reject": elig_no_reject,
                 "vote_accuracy_all": [correct, len(reports), round(correct / len(reports), 4), wilson(correct, len(reports))],
                 "vote_accuracy_reject_votes": [vc_rej, n_rej, wilson(vc_rej, n_rej)],
                 "vote_accuracy_endorse_votes": [vc_end, len(reports) - n_rej, wilson(vc_end, len(reports) - n_rej)],
                 "proposals_correct": sum(it["proposal_correct"] for it in items),
                 "abstain_or_invalid_proposals": sum(it["abstain"] for it in items),
                 "ca_delta": ca_info},
        "matrix_sha256": msha, "matrix_rows": len(lines) - 1,
        "C1": c1, "C2": c2, "C3": c3, "nulls": nulls, "sensitivities": sensitivities,
        "verdicts": {"C1": c1["pass"], "C2": c2["pass"], "C2b_majority_rewards_always_agree": c2["contrast_majority"]["top_half"],
                     "C3": c3.get("pass"), "null_label": nulls["label_shuffle"]["pass"],
                     "null_identity": nulls["identity_shuffle"]["pass"]},
    }
    json.dump(summary, open(os.path.join(DATA, "summary.json"), "w"), indent=1, sort_keys=True,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))
    json.dump({"c1_rho": [round(x, 5) for x in boot_rho], "c1_rho_dmi": [round(x, 5) for x in boot_rho_dmi],
               "null_label_rho": [round(x, 5) for x in rho_lab], "null_identity_rho": [round(x, 5) for x in rho_id],
               "c2_probe_ranks": {p: probe_ranks[p] for p in PROBES}},
              open(os.path.join(DATA, "bootstrap.json"), "w"))
    return summary


if __name__ == "__main__":
    s = run()
    print(json.dumps({k: s[k] for k in ("data", "C1", "verdicts")}, indent=1)[:3000])
