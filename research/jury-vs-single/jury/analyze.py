"""Score the jury against single models. Reads data/txs.jsonl, data/seats.jsonl, data/items.jsonl;
writes data/summary.json, data/items_scored.csv, data/model_accuracy.csv, data/attribution.csv.

    python -m jury.analyze

Terms used everywhere:
  consensus      the answer GenLayer accepted for the item (jury arm); no answer if undetermined
  first leader   the answer of round 0's leader in the same transaction: one model, picked by
                 the network, answering alone. The paired "single model" baseline.
  solo           a separate leader_only transaction on the same item (subset): one model, no
                 validators, at its real on-chain price and latency
  model answer   a family's answer on an item, from every seat it held on that item (leader
                 output read directly; validator answer read from its vote, see receipts.py)
  model majority the majority of the families' answers on the item (one vote per family)
"""
import csv
import json
import os
import statistics
from collections import Counter, defaultdict

from .stats import majority, mcnemar_exact, paired_bootstrap_diff, wilson

# Found after the run, while reading the jury's errors: this MAUD segment says "actual (and not the
# constructive or imputed) knowledge, after reasonable inquiry", yet its gold label is
# constructive. The corpus filter let it through because it contains the cue words. It stays in
# the main results (they were fixed before the run); a sensitivity row drops it.
CONTESTED = ("merger-2ea9cb67",)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


def load(name):
    p = os.path.join(DATA, name)
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def prop(k, n):
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": (k / n) if n else None, "ci95": [lo, hi]}


def family_answers(seats):
    """item -> family -> {'answer', 'n_obs', 'direct', 'inferred'} using every seat that has an
    answer. A family seen several times on one item is resolved by majority; on a tie its
    directly observed answers win; if still tied it is left out for that item."""
    obs = defaultdict(lambda: defaultdict(list))
    for s in seats:
        if s.get("answer") in ("yes", "no", "invalid") and s.get("family"):
            obs[s["item"]][s["family"]].append(s)
    out = {}
    for item, fams in obs.items():
        out[item] = {}
        for f, ss in fams.items():
            labs = [s["answer"] for s in ss]
            m = majority(labs)
            if m is None:
                direct = [s["answer"] for s in ss if not s["inferred"]]
                m = majority(direct) if direct else None
                if m is None and direct and all(d == "invalid" for d in direct):
                    m = "invalid"
            if m is None and all(x == "invalid" for x in labs):
                m = "invalid"
            if m is None:
                continue
            out[item][f] = {"answer": m, "n_obs": len(ss),
                            "direct": sum(1 for s in ss if not s["inferred"]),
                            "inferred": sum(1 for s in ss if s["inferred"])}
    return out


def analyse(items, txs, seats, min_items=15):
    gold = {i["id"]: i["gold"] for i in items}
    typ = {i["id"]: i["type"] for i in items}
    # A "<arm>-redo|<item>" job replaces the item's earlier call in that arm (used once, for two
    # items whose first calls failed the contract's input check before any model ran).
    use, superseded = {}, []
    for t in txs:
        if t["job"].startswith("pilot"):
            continue
        key = (t["arm"], t["item"])
        if key in use and "-redo|" not in t["job"]:
            continue
        if key in use:
            superseded.append(use[key]["tx"])
        use[key] = t
    keep = {t["tx"] for t in use.values()}
    jury = {i: t for (a, i), t in use.items() if a == "jury"}
    solo = {i: t for (a, i), t in use.items() if a == "solo"}
    jseats = [s for s in seats if s["arm"] == "jury" and s["tx"] in keep]
    sseats = [s for s in seats if s["arm"] == "solo" and s["tx"] in keep and s["role"] == "leader"]
    fam = family_answers(jseats + sseats)
    fam_jury_only = family_answers(jseats)

    rows = []
    for iid, t in sorted(jury.items()):
        g = gold[iid]
        fa = fam.get(iid, {})
        fj = fam_jury_only.get(iid, {})
        mm = majority([v["answer"] for v in fj.values()])
        r = {"item": iid, "type": typ[iid], "gold": g, "tx": t["tx"],
             "outcome": t["outcome"], "rounds": t["rounds"],
             "consensus": t["final_answer"], "first_leader": t["first_leader_answer"],
             "solo": (solo.get(iid) or {}).get("first_leader_answer"),
             "model_majority": mm,
             "families_seen": len(fj),
             "families_wrong": sum(1 for v in fj.values() if v["answer"] != g),
             "fee": t["execution_consumed"], "t_decided_s": t["t_decided_s"]}
        for k in ("consensus", "first_leader", "solo", "model_majority"):
            r[k + "_ok"] = None if r[k] is None and k in ("solo",) else int(r[k] == g)
        rows.append(r)

    n = len(rows)
    S = {"superseded_txs": sorted(superseded), "items": n, "items_by_type": dict(Counter(r["type"] for r in rows))}

    def acc(key, sub=None):
        rs = [r for r in rows if (sub is None or sub(r)) and r[key + "_ok"] is not None]
        return prop(sum(r[key + "_ok"] for r in rs), len(rs))

    S["accuracy"] = {k: acc(k) for k in ("consensus", "first_leader", "model_majority")}
    S["accuracy"]["solo"] = acc("solo")
    S["accuracy_by_type"] = {ty: {k: acc(k, lambda r, ty=ty: r["type"] == ty)
                                  for k in ("consensus", "first_leader", "model_majority", "solo")}
                             for ty in sorted(S["items_by_type"])}
    S["undetermined"] = sum(1 for r in rows if r["outcome"] != "accepted")
    S["consensus_invalid"] = sum(1 for r in rows if r["consensus"] == "invalid")

    S["error_direction"] = {
        "consensus_said_no_gold_yes": sum(1 for r in rows if r["gold"] == "yes" and r["consensus"] == "no"),
        "consensus_said_yes_gold_no": sum(1 for r in rows if r["gold"] == "no" and r["consensus"] == "yes"),
        "seats_said_no_gold_yes": sum(1 for s_ in jseats + sseats if s_["answer"] == "no" and s_["gold"] == "yes"),
        "seats_said_yes_gold_no": sum(1 for s_ in jseats + sseats if s_["answer"] == "yes" and s_["gold"] == "no"),
        "seats_answering_gold_yes": sum(1 for s_ in jseats + sseats if s_["answer"] in ("yes", "no") and s_["gold"] == "yes"),
        "seats_answering_gold_no": sum(1 for s_ in jseats + sseats if s_["answer"] in ("yes", "no") and s_["gold"] == "no"),
    }
    sub = [r for r in rows if r["item"] not in CONTESTED]
    S["sensitivity_excluding_contested"] = {
        "excluded": list(CONTESTED),
        "consensus": prop(sum(r["consensus_ok"] for r in sub), len(sub)),
        "first_leader": prop(sum(r["first_leader_ok"] for r in sub), len(sub)),
    }

    # paired comparisons
    def paired(a, b, sub=None):
        rs = [r for r in rows if r[a + "_ok"] is not None and r[b + "_ok"] is not None and (sub is None or sub(r))]
        x = [r[a + "_ok"] for r in rs]
        y = [r[b + "_ok"] for r in rs]
        only_a = sum(1 for p, q in zip(x, y) if p and not q)
        only_b = sum(1 for p, q in zip(x, y) if q and not p)
        d, lo, hi = paired_bootstrap_diff(x, y)
        return {"n": len(rs), "a_right_b_wrong": only_a, "b_right_a_wrong": only_b,
                "diff": d, "diff_ci95": [lo, hi], "mcnemar_p": mcnemar_exact(only_a, only_b)}

    S["paired"] = {"consensus_vs_first_leader": paired("consensus", "first_leader"),
                   "consensus_vs_solo": paired("consensus", "solo"),
                   "consensus_vs_model_majority": paired("consensus", "model_majority"),
                   "first_leader_vs_solo": paired("first_leader", "solo")}

    # per model family
    per = defaultdict(lambda: {"items": 0, "right": 0, "direct_only_items": 0, "direct_only_right": 0,
                               "as_leader": 0, "paired_only_model": 0, "paired_only_jury": 0})
    for r in rows:
        for f, v in fam.get(r["item"], {}).items():
            p = per[f]
            ok = v["answer"] == r["gold"]
            p["items"] += 1
            p["right"] += ok
            if v["inferred"] == 0:
                p["direct_only_items"] += 1
                p["direct_only_right"] += ok
            if ok and not r["consensus_ok"]:
                p["paired_only_model"] += 1
            if r["consensus_ok"] and not ok:
                p["paired_only_jury"] += 1
    for s in jseats + sseats:
        if s["role"] == "leader" and s.get("family") and s.get("answer"):
            per[s["family"]]["as_leader"] += 1
    models = []
    for f, p in per.items():
        lo, hi = wilson(p["right"], p["items"])
        jury_on_same = [r for r in rows if f in fam.get(r["item"], {})]
        models.append({"family": f, "items": p["items"], "right": p["right"],
                       "accuracy": p["right"] / p["items"], "ci95": [lo, hi],
                       "jury_accuracy_same_items": (sum(r["consensus_ok"] for r in jury_on_same) / len(jury_on_same)),
                       "only_model_right": p["paired_only_model"], "only_jury_right": p["paired_only_jury"],
                       "mcnemar_p": mcnemar_exact(p["paired_only_jury"], p["paired_only_model"]),
                       "items_with_direct_answers_only": p["direct_only_items"],
                       "accuracy_direct_only": (p["direct_only_right"] / p["direct_only_items"]) if p["direct_only_items"] else None,
                       "leader_turns": p["as_leader"]})
    models.sort(key=lambda m: (-m["items"], m["family"]))
    S["models"] = models
    big = [m for m in models if m["items"] >= min_items]
    S["models_with_min_items"] = {"min_items": min_items, "models": len(big)}
    if big:
        best = max(big, key=lambda m: m["accuracy"])
        worst = min(big, key=lambda m: m["accuracy"])
        S["best_model"] = {k: best[k] for k in ("family", "items", "accuracy", "ci95", "jury_accuracy_same_items", "mcnemar_p")}
        S["worst_model"] = {k: worst[k] for k in ("family", "items", "accuracy", "ci95", "jury_accuracy_same_items", "mcnemar_p")}
        S["models_beaten_by_jury"] = sum(1 for m in big if m["jury_accuracy_same_items"] > m["accuracy"])
        S["models_beating_jury"] = sum(1 for m in big if m["jury_accuracy_same_items"] < m["accuracy"])
        S["mean_model_accuracy"] = statistics.mean(m["accuracy"] for m in big)

    # robustness: what the jury does when a model is wrong
    r0_wrong = [r for r in rows if not r["first_leader_ok"]]
    r0_right = [r for r in rows if r["first_leader_ok"]]
    S["robustness"] = {
        "first_leader_wrong": len(r0_wrong),
        "rescued_by_jury": sum(r["consensus_ok"] for r in r0_wrong),
        "first_leader_right": len(r0_right),
        "overturned_by_jury": sum(1 for r in r0_right if not r["consensus_ok"]),
        "items_with_any_wrong_model": sum(1 for r in rows if r["families_wrong"] > 0),
        "jury_right_when_some_model_wrong": prop(sum(r["consensus_ok"] for r in rows if r["families_wrong"] > 0),
                                                 sum(1 for r in rows if r["families_wrong"] > 0)),
        "jury_right_when_exactly_one_model_wrong": prop(sum(r["consensus_ok"] for r in rows if r["families_wrong"] == 1),
                                                        sum(1 for r in rows if r["families_wrong"] == 1)),
        "jury_right_when_all_seen_models_right": prop(sum(r["consensus_ok"] for r in rows if r["families_wrong"] == 0 and r["families_seen"]),
                                                      sum(1 for r in rows if r["families_wrong"] == 0 and r["families_seen"])),
        "accepted_first_round": sum(1 for r in rows if r["rounds"] == 1 and r["outcome"] == "accepted"),
        "rotated": sum(1 for r in rows if r["rounds"] > 1),
        "rotated_and_right": sum(1 for r in rows if r["rounds"] > 1 and r["consensus_ok"]),
        "first_round_accepted_and_wrong": sum(1 for r in rows if r["rounds"] == 1 and r["outcome"] == "accepted" and not r["consensus_ok"]),
    }
    # accuracy conditional on first-round unanimity among the seats that voted
    unanimous = set()
    for s_ in jseats:
        pass
    by_tx_r0 = defaultdict(list)
    for s_ in jseats:
        if s_["round"] == 0 and s_["role"] == "validator" and s_["vote"] in ("agree", "disagree"):
            by_tx_r0[s_["item"]].append(s_["vote"])
    for r in rows:
        v = by_tx_r0.get(r["item"], [])
        r["r0_agree"] = sum(1 for x in v if x == "agree")
        r["r0_disagree"] = sum(1 for x in v if x == "disagree")
    S["by_first_round_dissent"] = {}
    for label, cond in (("no_dissent", lambda r: r["r0_disagree"] == 0),
                        ("some_dissent", lambda r: r["r0_disagree"] > 0)):
        rs = [r for r in rows if cond(r)]
        S["by_first_round_dissent"][label] = {"items": len(rs),
                                              "consensus": prop(sum(r["consensus_ok"] for r in rs), len(rs)),
                                              "first_leader": prop(sum(r["first_leader_ok"] for r in rs), len(rs))}

    # error correlation against the gold label (round 0: the leader and the validators that voted)
    r0 = defaultdict(lambda: {"leader": None, "vals": []})
    for s_ in jseats:
        if s_["round"] != 0 or s_["answer"] not in ("yes", "no", "invalid"):
            continue
        if s_["role"] == "leader":
            r0[s_["item"]]["leader"] = s_["answer"]
        else:
            r0[s_["item"]]["vals"].append(s_["answer"])
    vw_lw = vw_lr = n_lw = n_lr = 0
    all_answers = []
    shared_wrong_items = 0
    for iid, d in r0.items():
        g = gold[iid]
        if d["leader"] is None:
            continue
        all_answers += [d["leader"]] + d["vals"]
        if d["leader"] != g:
            n_lw += len(d["vals"])
            vw_lw += sum(1 for v in d["vals"] if v != g)
            if d["vals"] and all(v != g for v in d["vals"]):
                shared_wrong_items += 1
        else:
            n_lr += len(d["vals"])
            vw_lr += sum(1 for v in d["vals"] if v != g)
    # seats on one item are not independent: interval by resampling items (cluster bootstrap)
    import random as _r
    rnd = _r.Random(20261204)
    per_item = []
    for iid, d in r0.items():
        if d["leader"] is None:
            continue
        g = gold[iid]
        lw = d["leader"] != g
        per_item.append((lw, len(d["vals"]), sum(1 for v in d["vals"] if v != g)))
    boots = []
    for _ in range(4000 if per_item else 0):
        smp = [per_item[rnd.randrange(len(per_item))] for _ in per_item]
        a = sum(w for lw, n_, w in smp if lw), sum(n_ for lw, n_, w in smp if lw)
        b = sum(w for lw, n_, w in smp if not lw), sum(n_ for lw, n_, w in smp if not lw)
        if a[1] and b[1]:
            boots.append((a[0] / a[1], b[0] / b[1], a[0] / a[1] - b[0] / b[1]))

    def q(i):
        v = sorted(x[i] for x in boots)
        return [v[int(0.025 * len(v))], v[int(0.975 * len(v)) - 1]] if v else [None, None]
    seat_err = sum(1 for (iid, d) in r0.items() for a in [d["leader"]] + d["vals"] if a is not None and a != gold[iid])
    seat_n = sum(1 for (iid, d) in r0.items() for a in [d["leader"]] + d["vals"] if a is not None)
    S["error_correlation"] = {
        "seat_error_rate_round0": prop(seat_err, seat_n),
        "validator_wrong_given_leader_wrong": prop(vw_lw, n_lw),
        "validator_wrong_given_leader_right": prop(vw_lr, n_lr),
        "cluster_bootstrap_ci95": {"given_leader_wrong": q(0), "given_leader_right": q(1), "difference": q(2)},
        "items_leader_wrong_and_every_voting_validator_wrong": shared_wrong_items,
        "items_with_all_observed_families_wrong": sum(1 for r in rows if r["families_seen"] and r["families_wrong"] == r["families_seen"]),
        "items_with_mixed_families": sum(1 for r in rows if 0 < r["families_wrong"] < r["families_seen"]),
        "items_with_all_observed_families_right": sum(1 for r in rows if r["families_seen"] and r["families_wrong"] == 0),
    }
    # Counterfactual (a model, not a measurement): five independent judges, each right with the
    # mean per-model accuracy, deciding by simple majority (Condorcet).
    if big:
        pbar = S["mean_model_accuracy"]
        from math import comb
        S["independent_counterfactual"] = {
            "mean_model_accuracy": pbar,
            "majority_of_5_if_independent": sum(comb(5, k) * pbar ** k * (1 - pbar) ** (5 - k) for k in range(3, 6)),
            "majority_of_3_if_independent": sum(comb(3, k) * pbar ** k * (1 - pbar) ** (3 - k) for k in range(2, 4)),
        }

    # cost
    solo_fees = [t["execution_consumed"] for t in solo.values() if t["execution_consumed"]]
    unit = statistics.median(solo_fees) if solo_fees else None
    jf = [r["fee"] for r in rows if r["fee"]]
    S["cost"] = {
        "fee_unit_one_leader_only_round": unit,
        "jury_fee_mean_in_units": (statistics.mean(jf) / unit) if unit and jf else None,
        "jury_fee_median_in_units": (statistics.median(jf) / unit) if unit and jf else None,
        "jury_fee_max_in_units": (max(jf) / unit) if unit and jf else None,
        "jury_rounds_mean": statistics.mean(r["rounds"] for r in rows) if rows else None,
        "jury_rounds_dist": dict(Counter(r["rounds"] for r in rows)),
        "solo_fee_values": sorted(set(solo_fees)),
        "jury_decided_median_s": statistics.median([r["t_decided_s"] for r in rows if r["t_decided_s"]]) if rows else None,
        "solo_decided_median_s": statistics.median([t["t_decided_s"] for t in solo.values() if t["t_decided_s"]]) if solo else None,
        "jury_llm_calls_mean": statistics.mean(
            sum(1 for s in jseats if s["item"] == r["item"] and (s["role"] == "leader" or s["vote"] in ("agree", "disagree")))
            for r in rows) if rows else None,
        "jury_timeunits_mean": statistics.mean(jury[r["item"]]["leader_timeunits"] + jury[r["item"]]["validator_timeunits"] for r in rows) if rows else None,
        "solo_timeunits_mean": statistics.mean(t["leader_timeunits"] for t in solo.values()) if solo else None,
    }

    # attribution: what each seat tells us
    att = Counter()
    for s in jseats:
        key = (s["role"], s["vote"] if s["role"] == "validator" else "leader",
               "answer" if s["answer"] in ("yes", "no") else ("invalid" if s["answer"] == "invalid" else "none"),
               "inferred" if s["inferred"] else "direct", s["model_source"])
        att[key] += 1
    S["attribution"] = [{"role": k[0], "vote": k[1], "answer": k[2], "how": k[3], "model_from": k[4], "seats": v}
                        for k, v in sorted(att.items())]
    S["seats_total"] = len(jseats)
    S["seats_with_answer"] = sum(1 for s in jseats if s["answer"] in ("yes", "no", "invalid"))
    S["seats_idle"] = sum(1 for s in jseats if s["vote"] == "idle")
    S["seats_timeout"] = sum(1 for s in jseats if s["vote"] not in ("idle", "agree", "disagree", "leader"))
    S["families_seen"] = sorted({s["family"] for s in jseats + sseats if s.get("family")})
    S["model_from_billing_share"] = (sum(1 for s in jseats if s["model_source"] == "billed" and s["answer"]) /
                                     max(1, sum(1 for s in jseats if s["answer"])))
    return S, rows, models


def write(S, rows, models):
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(S, f, indent=1)
    if rows:
        with open(os.path.join(DATA, "items_scored.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    with open(os.path.join(DATA, "model_accuracy.csv"), "w", newline="") as f:
        cols = ["family", "items", "right", "accuracy", "ci_low", "ci_high", "jury_accuracy_same_items",
                "only_model_right", "only_jury_right", "mcnemar_p", "items_with_direct_answers_only",
                "accuracy_direct_only", "leader_turns"]
        w = csv.writer(f)
        w.writerow(cols)
        for m in models:
            w.writerow([m["family"], m["items"], m["right"], round(m["accuracy"], 4), round(m["ci95"][0], 4),
                        round(m["ci95"][1], 4), round(m["jury_accuracy_same_items"], 4), m["only_model_right"],
                        m["only_jury_right"], round(m["mcnemar_p"], 4), m["items_with_direct_answers_only"],
                        "" if m["accuracy_direct_only"] is None else round(m["accuracy_direct_only"], 4),
                        m["leader_turns"]])
    with open(os.path.join(DATA, "attribution.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["role", "vote", "answer", "how", "model_from", "seats"])
        w.writeheader()
        w.writerows(S["attribution"])


def pct(p):
    return "n/a" if p["rate"] is None else f"{p['k']}/{p['n']} = {100 * p['rate']:.1f}% [{100 * p['ci95'][0]:.0f}–{100 * p['ci95'][1]:.0f}]"


def main():
    items, txs, seats = load("items.jsonl"), load("txs.jsonl"), load("seats.jsonl")
    S, rows, models = analyse(items, txs, seats)
    write(S, rows, models)
    print(f"items scored: {S['items']}  undetermined: {S['undetermined']}")
    for k, v in S["accuracy"].items():
        print(f"  {k:15s} {pct(v)}")
    for k, v in S["paired"].items():
        print(f"  {k:30s} n={v['n']} diff={100 * v['diff']:+.1f} pts [{100 * v['diff_ci95'][0]:+.1f}, "
              f"{100 * v['diff_ci95'][1]:+.1f}]  discordant {v['a_right_b_wrong']}/{v['b_right_a_wrong']}  p={v['mcnemar_p']:.3f}")
    for m in models:
        print(f"  {m['family']:28s} items {m['items']:3d} acc {100 * m['accuracy']:5.1f}% "
              f"[{100 * m['ci95'][0]:.0f}–{100 * m['ci95'][1]:.0f}] jury same items {100 * m['jury_accuracy_same_items']:5.1f}%  p={m['mcnemar_p']:.3f}")
    print(json.dumps(S["robustness"], indent=1))
    print(json.dumps(S["cost"], indent=1))


if __name__ == "__main__":
    main()
