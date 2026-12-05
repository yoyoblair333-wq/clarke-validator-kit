"""Pre-registered analysis (data/prereg.json). Run after anchor.modes and anchor.power.

    python3 -m anchor.analyze   -> data/results.json, data/claims.csv, data/affinity_by_mode.csv
"""
import csv
import json
import math
import os
import random
from collections import defaultdict

from . import data as D
from . import stats as S

SEED = 20261205
N_PERM = 10_000
N_BOOT = 1000
OUT = os.path.join(D.ROOT, "data")


def fin(x, n=6):
    if isinstance(x, float):
        return float(f"{x:.{n}g}") if math.isfinite(x) else None
    return x


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return fin(o)


def mh_rows(rows, stratum=D.stratum_contract):
    return S.mh(S.tables(rows, stratum, lambda r: r["same"], lambda r: r["vote"] == "disagree"))


def raw_shares(rows):
    s = [r for r in rows if r["same"]]
    o = [r for r in rows if not r["same"]]
    ks, ko = sum(r["vote"] == "disagree" for r in s), sum(r["vote"] == "disagree" for r in o)
    return {"same_disagree": ks, "same_n": len(s), "other_disagree": ko, "other_n": len(o)}


def boot_ci(rows, stratum=D.stratum_contract, reps=N_BOOT, seed=SEED):
    """Cluster bootstrap over transactions (rounds and seats of one transaction move together)."""
    by = defaultdict(list)
    for r in rows:
        by[r["hash"]].append(r)
    keys = sorted(by)
    rng = random.Random(seed)
    ors = []
    for _ in range(reps):
        pick = [r for _ in keys for r in by[keys[rng.randrange(len(keys))]]]
        st = mh_rows(pick, stratum)
        if st["or_mh"] and math.isfinite(st["or_mh"]) and st["or_mh"] > 0:
            ors.append(st["or_mh"])
    ors.sort()
    if len(ors) < 50:
        return None
    return [ors[int(0.025 * len(ors))], ors[int(0.975 * len(ors)) - 1], len(ors)]


def shuffle_null(rows, n_perm=N_PERM, seed=SEED, stratum=D.stratum_contract):
    """K1: permute the same-family flag within each stratum; returns null ORs (MH over the strata)."""
    st = defaultdict(lambda: [0, []])
    for r in rows:
        x = st[stratum(r)]
        x[0] += r["same"]
        x[1].append(1 if r["vote"] == "disagree" else 0)
    st = [(n1, ys) for n1, ys in st.values() if 0 < n1 < len(ys)]
    rng = random.Random(seed)
    out = []
    for _ in range(n_perm):
        tabs = []
        for n1, ys in st:
            idx = rng.sample(range(len(ys)), n1)
            a = sum(ys[i] for i in idx)
            k = sum(ys)
            tabs.append((a, n1 - a, k - a, len(ys) - n1 - (k - a)))
        o = S.mh(tabs, correct=False)["or_mh"]
        out.append(o)
    return out


def summarize_null(null, observed):
    fin_ = sorted(x for x in null if math.isfinite(x))
    med = fin_[len(fin_) // 2]
    p = (1 + sum(1 for x in null if x <= observed)) / (1 + len(null))
    return {"null_median": med, "null_2.5": fin_[int(0.025 * len(fin_))], "null_97.5": fin_[int(0.975 * len(fin_)) - 1],
            "observed": observed, "perm_p_one_sided": p, "perms": len(null), "finite": len(fin_)}


def gold_league():
    """Greybox league: per round, was the leader's stored status wrong against the item's truth label?
    Uses the run log's per-round leader record (status is in the final returned record only for the
    accepted round), so only rounds whose leader output is known are kept."""
    inp = D.INP
    lg = json.load(open(os.path.join(inp, "league_season1.json")))
    corpus = json.load(open(os.path.join(inp, "league_corpus.json")))
    truth = {it["id"]: it["truth"] for it in corpus["items"]}
    out = {}
    for v in lg["txs"].values():
        ret = v.get("returned")
        st = ret.get("status") if isinstance(ret, dict) else None
        rounds = v.get("rounds") or []
        if st is None or not rounds:
            continue
        # only the accepted (last) round's leader produced the returned record
        out[v["tx"].lower()] = {"round_index_from_end": len(rounds) - 1, "leader_wrong": st != truth.get(v["item"]),
                                "item": v["item"], "truth": truth.get(v["item"]), "status": st}
    return out


def gold_blind(rows):
    """decorrelated-consensus seats_gold.csv (blind studies): leader error flag per round."""
    fam = {}
    for r in rows:
        fam[r["address"]] = r["family"]
        if r["leader_address"]:
            fam[r["leader_address"]] = r["leader_family"]
    g = list(csv.DictReader(open(os.path.join(D.INP, "seats_gold.csv"))))
    by = defaultdict(list)
    for s in g:
        by[s["round_id"]].append(s)
    out = []
    for rid, ss in by.items():
        L = [s for s in ss if s["role"] == "leader"]
        if len(L) != 1:
            continue
        lf = fam.get(L[0]["seat"].lower())
        for s in ss:
            vf = fam.get(s["seat"].lower())
            if s["role"] == "validator" and s["vote"] in ("agree", "disagree") and lf and vf:
                out.append({"round": rid, "content": s["content"], "source": s["source"], "leader_wrong": L[0]["err"] == "1",
                            "same": lf == vf, "agree": s["vote"] == "agree", "family": vf})
    return out


def share_block(rows):
    s = [r for r in rows if r["same"]]
    o = [r for r in rows if not r["same"]]
    ks, ko = sum(r["agree"] for r in s), sum(r["agree"] for r in o)
    res = {"same_agree": ks, "same_n": len(s), "other_agree": ko, "other_n": len(o)}
    if s and o:
        d, lo, hi = S.newcombe_diff(ks, len(s), ko, len(o))
        res.update(diff_pp=100 * d, diff_ci_pp=[100 * lo, 100 * hi])
    return res


def c3_power(rows, league, reps=4000, seed=SEED):
    """Gate (b) for C3: expected informative seats (validator votes on a round whose leader is WRONG and of the
    same family) per transaction, measured on the greybox league (gold-labelled, all modes), then the power of a
    two-proportion test for a 10 pp difference with 100 transactions split evenly between comparative and blind."""
    per_mode = {}
    for mode in ("comparative", "blind"):
        txs = {r["hash"] for r in rows if r["study"] == "research/greybox-league" and r["mode"] == mode}
        inf = [r for r in rows if r["hash"] in league and r["mode"] == mode and r["same"]
               and league[r["hash"]]["leader_wrong"]]
        per_mode[mode] = {"transactions": len(txs), "informative_same_family_seats": len(inf),
                          "per_tx": (len(inf) / len(txs)) if txs else 0.0}
    rng = random.Random(seed)
    base = 0.5   # agreement rate with a wrong same-family leader in blind mode: 0.5 maximises the variance
    hits = 0
    lam_c = per_mode["comparative"]["per_tx"] * 50
    lam_b = per_mode["blind"]["per_tx"] * 50

    def pois(lam):
        L, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= rng.random()
            if p <= L:
                return k
            k += 1
    for _ in range(reps):
        nc, nb = pois(lam_c), pois(lam_b)
        if nc < 2 or nb < 2:
            continue
        kc = sum(rng.random() < base + 0.10 for _ in range(nc))
        kb = sum(rng.random() < base for _ in range(nb))
        d, lo, hi = S.newcombe_diff(kc, nc, kb, nb)
        hits += lo > 0
    return {"per_mode": per_mode, "expected_informative_seats_in_100_tx": lam_c + lam_b,
            "power_10pp_alpha_0.05": hits / reps, "assumed_blind_rate": base, "reps": reps}


def main():
    pre = json.load(open(os.path.join(OUT, "prereg.json")))
    rows = D.exposure_rows()
    R = {"prereg_written_utc": pre["written_utc"], "rows": len(rows)}

    # sanity: the atlas's pooled number, all modes, contract x family (no mode split)
    R["atlas_replication"] = mh_rows(rows, lambda r: r["contract"] + "|" + r["family"])

    by = defaultdict(list)
    for r in rows:
        by[r["mode"]].append(r)
    by["sighted"] = by["comparative"] + by["noncomparative"]
    by["classified"] = by["blind"] + by["comparative"] + by["noncomparative"]
    modes = {}
    for m in ("comparative", "noncomparative", "blind", "sighted", "classified", "controlled_leader", "scripted"):
        st = mh_rows(by[m])
        st.update(raw_shares(by[m]))
        st["transactions"] = len({r["hash"] for r in by[m]})
        modes[m] = st
    hp = S.holm([modes[m]["p"] for m in pre["definitions"]["holm_family"]])
    for m, h in zip(pre["definitions"]["holm_family"], hp):
        modes[m]["holm_p"] = h
    for m in ("comparative", "noncomparative", "blind", "sighted", "controlled_leader"):
        modes[m]["cluster_boot_ci"] = boot_ci(by[m])
    R["by_mode"] = modes

    c1 = modes["comparative"]
    b1 = modes["blind"]
    c2 = S.ratio_test(modes["blind"], modes["comparative"])
    c2s = S.ratio_test(modes["blind"], modes["sighted"])
    R["C1"] = {"or": c1["or_mh"], "ci": [c1["ci_low"], c1["ci_high"]], "holm_p": c1["holm_p"],
               "pass": bool(c1["or_mh"] < 1 and c1["holm_p"] < 0.05)}
    R["B1"] = {"or": b1["or_mh"], "ci": [b1["ci_low"], b1["ci_high"]], "holm_p": b1["holm_p"],
               "pass": bool(b1["or_mh"] < 1 and b1["holm_p"] < 0.05)}
    R["C2"] = dict(c2, pass_=bool(c2["ratio"] >= 1.5 and c2["p"] < 0.05))
    R["C2s"] = dict(c2s, pass_=bool(c2s["ratio"] >= 1.5 and c2s["p"] < 0.05))

    # K1 shuffle control
    k1 = {}
    for m in ("blind", "classified"):
        null = shuffle_null(by[m])
        k1[m] = summarize_null(null, modes[m]["or_mh"])
        k1[m]["pass"] = bool(0.9 <= k1[m]["null_median"] <= 1.1)
    R["K1"] = k1
    # K2 placebo
    k2 = modes["controlled_leader"]
    R["K2"] = {"or": k2["or_mh"], "ci": [k2["ci_low"], k2["ci_high"]], "p": k2["p"],
               "pass": bool(not math.isfinite(k2["ci_low"]) or k2["ci_low"] <= 1 <= k2["ci_high"])}
    # K3 deterministic
    det = [r for r in by["blind"] if r["llm"] == "False"]
    k3 = mh_rows(det)
    k3.update(raw_shares(det))
    k3["transactions"] = len({r["hash"] for r in det})
    k3_pass = (k3["exposed_events"] + k3["unexposed_events"] == 0) or not math.isfinite(k3["ci_low"]) or \
        (k3["ci_low"] <= 1 <= k3["ci_high"])
    R["K3"] = dict(k3, pass_=bool(k3_pass))
    llm_blind = [r for r in by["blind"] if r["llm"] == "True"]
    R["blind_llm_only"] = mh_rows(llm_blind)

    # robustness inside blind: leave one study out
    loo = {}
    for s in sorted({r["study"] for r in by["blind"]}):
        st = mh_rows([r for r in by["blind"] if r["study"] != s])
        loo[s] = {"or": st["or_mh"], "ci": [st["ci_low"], st["ci_high"]], "p": st["p"],
                  "seats_dropped": sum(1 for r in by["blind"] if r["study"] == s)}
    R["blind_leave_one_study_out"] = loo
    per_study = {}
    for s in sorted({r["study"] for r in by["blind"]}):
        rr = [r for r in by["blind"] if r["study"] == s]
        st = mh_rows(rr)
        st.update(raw_shares(rr))
        per_study[s] = st
    R["blind_by_study"] = per_study

    # X1: by-design subset (same inputs ran under every mode)
    des = [r for r in rows if r["study"] in ("research/equivalence-benchmark", "research/greybox-league")
           and r["mode"] in ("comparative", "noncomparative", "blind") and r["item"]]
    x1 = {}
    for m in ("comparative", "noncomparative", "blind"):
        rr = [r for r in des if r["mode"] == m]
        st = mh_rows(rr, D.stratum_item)
        st.update(raw_shares(rr))
        x1[m] = st
    x1["sighted"] = mh_rows([r for r in des if r["mode"] != "blind"], D.stratum_item)
    x1["ratio_blind_over_comparative"] = S.ratio_test(x1["blind"], x1["comparative"])
    x1["ratio_blind_over_sighted"] = S.ratio_test(x1["blind"], x1["sighted"])
    for st_name in ("research/equivalence-benchmark", "research/greybox-league"):
        for m in ("comparative", "noncomparative", "blind"):
            rr = [r for r in des if r["study"] == st_name and r["mode"] == m]
            st = mh_rows(rr, D.stratum_item)
            st.update(raw_shares(rr))
            x1[st_name.split("/")[1] + ":" + m] = st
    R["X1"] = x1

    # X2: gold labels
    gb = gold_blind(rows)
    x2 = {"blind_gold_leader_wrong": share_block([r for r in gb if r["leader_wrong"]]),
          "blind_gold_leader_right": share_block([r for r in gb if not r["leader_wrong"]])}
    wrong = [r for r in gb if r["leader_wrong"]]
    x2["blind_gold_leader_wrong_mh_agree"] = S.mh(S.tables(wrong, lambda r: r["content"] + "|" + r["family"],
                                                           lambda r: r["same"], lambda r: r["agree"]))
    league = gold_league()
    lrows = []
    for r in rows:
        g = league.get(r["hash"])
        if g is None or r["study"] != "research/greybox-league":
            continue
        # only the final round's leader is the one whose record was returned
        rounds = sorted({x["round"] for x in rows if x["hash"] == r["hash"]}, key=lambda z: int(float(z or 0)))
        if r["round"] != rounds[-1]:
            continue
        lrows.append(dict(r, leader_wrong=g["leader_wrong"], agree=r["vote"] == "agree"))
    for m in ("comparative", "noncomparative", "blind"):
        x2["league_" + m + "_leader_wrong"] = share_block([r for r in lrows if r["mode"] == m and r["leader_wrong"]])
        x2["league_" + m + "_leader_right"] = share_block([r for r in lrows if r["mode"] == m and not r["leader_wrong"]])
    R["X2"] = x2

    # C3 gate
    inconclusive = (not R["C2"]["pass_"]) and R["C2"]["ci_high"] >= 1.5
    gate = c3_power(rows, league)
    R["C3"] = {"gate_a_offline_inconclusive": bool(inconclusive), "gate_b": gate,
               "gate_b_pass": bool(gate["power_10pp_alpha_0.05"] >= 0.8),
               "run": bool(inconclusive and gate["power_10pp_alpha_0.05"] >= 0.8),
               "transactions_sent": 0}

    R = clean(R)
    json.dump(R, open(os.path.join(OUT, "results.json"), "w"), indent=1, sort_keys=True)

    with open(os.path.join(OUT, "affinity_by_mode.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["mode", "same_disagree", "same_n", "other_disagree", "other_n", "or_mh", "ci_low", "ci_high", "p", "strata_used"])
        for m in ("comparative", "noncomparative", "blind", "sighted", "controlled_leader", "scripted"):
            x = R["by_mode"][m]
            w.writerow([m, x["same_disagree"], x["same_n"], x["other_disagree"], x["other_n"], x["or_mh"],
                        x["ci_low"], x["ci_high"], x["p"], x["strata_used"]])
    print(json.dumps({k: R[k] for k in ("atlas_replication", "C1", "B1", "C2", "C2s", "K1", "K2", "K3", "C3")}, indent=1))


if __name__ == "__main__":
    main()
