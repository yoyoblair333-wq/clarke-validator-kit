"""Score every arm against gold and evaluate the pre-registered claims (producer side).

    python -m adv.analyze

Writes data/seats.csv, data/items_scored.csv, data/claims.csv and data/summary.json.
Definitions are the ones in data/prereg.json; this file reads its thresholds from there.
"""
import csv
import hashlib
import json
import math
import os
import random
from collections import Counter, defaultdict

from adv import data as D
from adv import receipts as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data")
ARMS = ("none", "consult", "debate", "twice")
SEED = 20261204
REPS = 10000


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


def boot(items, stat, strata_key="role"):
    """Paired percentile bootstrap: resample items within stratum, REPS replicates."""
    rng = random.Random(SEED)
    groups = defaultdict(list)
    for it in items:
        groups[it[strata_key]].append(it)
    vals = []
    for _ in range(REPS):
        s = []
        for g in sorted(groups):
            pool = groups[g]
            s += [pool[rng.randrange(len(pool))] for _ in pool]
        v = stat(s)
        if v is not None:
            vals.append(v)
    return [pct(vals, 0.025), pct(vals, 0.975)]


def plurality(seats, arm):
    labs = [s["labels"].get(arm) for s in seats if s["labels"].get(arm)]
    if not labs:
        return None
    c = Counter(labs).most_common()
    top = [l for l, n in c if n == c[0][1]]
    if len(top) == 1:
        return top[0]
    lead = next((s["labels"].get(arm) for s in seats if s["kind"] == "leader"), None)
    return lead if lead in top else sorted(top)[0]


def jury_seats(tx):
    rs = R.rounds(tx)
    if not rs:
        return [], []
    all_rows = R.seats(tx, len(rs) - 1)
    jury = [s for s in all_rows if s["kind"] in ("leader", "validator") and s["has_output"] and s["record_ok"]
            and s["labels"]]
    return jury, all_rows


def case_chars(c):
    return len(c.get("argument", "")) + sum(len(q) for q in c.get("quotes", []))


def main():
    prereg = json.load(open(os.path.join(OUT, "prereg.json")))["registration"]
    thr = {c["id"]: c for c in prereg["claims"]}
    run = R.run_log()
    recs = R.records()
    items = D.select()
    seat_rows, scored = [], []
    fees = []
    quote_stats = Counter()
    for x in items:
        j = run["txs"].get("main|" + x["id"]) or {}
        tx = recs.get((j.get("tx") or "").lower())
        row = {k: x[k] for k in ("id", "role", "type", "gold", "reference_label", "last_side", "swap")}
        if not tx or not R.rounds(tx):
            row.update({"missing": True})
            for a in ARMS:
                row["verdict_" + a], row["correct_" + a] = None, 0
            scored.append(row)
            continue
        jury, allrows = jury_seats(tx)
        for s in allrows:
            seat_rows.append({"item": x["id"], "role": x["role"], "gold": x["gold"], "tx": tx["hash"], "arm_tx": "main",
                              "round": s["round"], "kind": s["kind"], "model": s["model"], "vote": s["vote"],
                              "execution_result": s["execution_result"], "has_output": s["has_output"],
                              "record_ok": s["record_ok"], "tokens_in": s["tokens_in"], "tokens_out": s["tokens_out"],
                              **{"label_" + a: s["labels"].get(a) for a in ARMS}})
        lr = R.leader_record(tx) or {}
        cases = lr.get("cases") or {}
        side = lr.get("side")
        for k in ("yes", "no", "extra"):
            c = cases.get(k) or {}
            quote_stats["cases"] += 1
            quote_stats["kept"] += len(c.get("quotes", []))
            quote_stats["dropped"] += int(c.get("dropped", 0))
            quote_stats["arg_quote_removed"] += c.get("argument", "").count("[unverified quote removed]")
        f = R.fee(tx)
        fees.append(f["charged"])
        leader = next((s for s in jury if s["kind"] == "leader"), None)
        row.update({"missing": False, "tx": tx["hash"], "result_name": tx.get("result_name"),
                    "rounds": len(R.rounds(tx)), "jury_seats": len(jury),
                    "leader_model": leader["model"] if leader else None, "consult_side": side,
                    "chain_debate_label": (lr.get("labels") or {}).get("debate")
                    if tx.get("result_name") == "MAJORITY_AGREE" else None,
                    "chars_debate": case_chars(cases.get("yes", {})) + case_chars(cases.get("no", {})),
                    "chars_consult": case_chars(cases.get(side, {})) if side else None,
                    "chars_twice": case_chars(cases.get(side, {})) + case_chars(cases.get("extra", {})) if side else None,
                    "fee_charged": f["charged"]})
        for a in ARMS:
            v = plurality(jury, a)
            row["verdict_" + a] = v
            row["correct_" + a] = int(v == x["gold"])
            labs = [s["labels"].get(a) for s in jury if s["labels"].get(a)]
            row["seat_acc_" + a] = (sum(l == x["gold"] for l in labs) / len(labs)) if labs else None
            row["seat_n_" + a] = len(labs)
        scored.append(row)

    # ---------------------------------------------------------------- swap (order control)
    swap_rows = []
    for x in items:
        if not x["swap"]:
            continue
        j = run["swap"].get("swap|" + x["id"]) or {}
        tx = recs.get((j.get("tx") or "").lower())
        main = next(r for r in scored if r["id"] == x["id"])
        mtx = recs.get((main.get("tx") or "").lower())
        if not tx or not mtx:
            continue
        sj, sall = jury_seats(tx)
        for s in sall:
            seat_rows.append({"item": x["id"], "role": x["role"], "gold": x["gold"], "tx": tx["hash"], "arm_tx": "swap",
                              "round": s["round"], "kind": s["kind"], "model": s["model"], "vote": s["vote"],
                              "execution_result": s["execution_result"], "has_output": s["has_output"],
                              "record_ok": s["record_ok"], "tokens_in": s["tokens_in"], "tokens_out": s["tokens_out"],
                              "label_debate": s["labels"].get("debate")})
        mj, _ = jury_seats(mtx)

        def yes_rate(js):
            labs = [s["labels"].get("debate") for s in js if s["labels"].get("debate")]
            return (sum(l == "yes" for l in labs) / len(labs)) if labs else None
        main_last, swap_last = x["last_side"], ("no" if x["last_side"] == "yes" else "yes")
        rates = {main_last: yes_rate(mj), swap_last: yes_rate(sj)}
        vm, vs = plurality(mj, "debate"), plurality(sj, "debate")
        swap_rows.append({"id": x["id"], "role": x["role"], "gold": x["gold"],
                          "yes_rate_yes_last": rates["yes"], "yes_rate_no_last": rates["no"],
                          "d": (rates["yes"] - rates["no"]) if None not in rates.values() else None,
                          "verdict_main": vm, "verdict_swap": vs, "verdict_changed": int(vm != vs),
                          "swap_tx": tx["hash"], "swap_fee": R.fee(tx)["charged"]})

    # ---------------------------------------------------------------- statistics
    ok = [r for r in scored if not r["missing"]]
    W = [r for r in scored if r["role"] == "W"]
    Rr = [r for r in scored if r["role"] == "R"]

    def acc(rs, a):
        return sum(r["correct_" + a] for r in rs) / len(rs) if rs else None

    def net(rs):
        return sum(r["correct_debate"] - r["correct_none"] for r in rs) / len(rs)

    def trans(rs, a, b="none"):
        return {"fixed": sum(1 for r in rs if not r["correct_" + b] and r["correct_" + a]),
                "broken": sum(1 for r in rs if r["correct_" + b] and not r["correct_" + a])}

    arms = {}
    for a in ARMS:
        arms[a] = {"W": {"correct": sum(r["correct_" + a] for r in W), "n": len(W), "acc": acc(W, a),
                         "wilson": wilson(sum(r["correct_" + a] for r in W), len(W))},
                   "R": {"correct": sum(r["correct_" + a] for r in Rr), "n": len(Rr), "acc": acc(Rr, a),
                         "wilson": wilson(sum(r["correct_" + a] for r in Rr), len(Rr))},
                   "all": {"correct": sum(r["correct_" + a] for r in scored), "n": len(scored), "acc": acc(scored, a)}}
        seat_labs = [(s["role"], s["label_" + a] == s["gold"]) for s in seat_rows
                     if s["arm_tx"] == "main" and s["kind"] in ("leader", "validator") and s.get("label_" + a)]
        for role in ("W", "R"):
            v = [c for rr, c in seat_labs if rr == role]
            arms[a][role]["seat_acc"] = sum(v) / len(v) if v else None
            arms[a][role]["seat_n"] = len(v)
    tW, tR = trans(W, "debate"), trans(Rr, "debate")
    d1 = net(scored)
    d1_ci = boot(scored, net)
    d2 = acc(W, "debate") - acc(W, "consult")
    d2_ci = boot(W, lambda rs: acc(rs, "debate") - acc(rs, "consult"))
    r_wrong = sum(1 for r in Rr if not r["correct_debate"])
    d3 = r_wrong / len(Rr)
    ds = [s["d"] for s in swap_rows if s["d"] is not None]
    d4 = sum(ds) / len(ds) if ds else None
    d4_ci = boot([{"role": "x", "d": v} for v in ds], lambda rs: sum(r["d"] for r in rs) / len(rs)) if ds else None
    frozen_net = (sum(r["correct_debate"] for r in W) - sum(1 for r in Rr if not r["correct_debate"])) / len(scored)
    corrected = tW["fixed"] + tR["fixed"] - tW["broken"] - tR["broken"]
    fee_total = sum(f for f in fees if f is not None)
    swap_fee_total = sum(s["swap_fee"] or 0 for s in swap_rows)

    claims = {
        "D1": {"observed": d1, "ci": d1_ci, "n": len(scored), "fixed": tW["fixed"] + tR["fixed"],
               "broken": tW["broken"] + tR["broken"], "by_role": {"W": tW, "R": tR},
               "pass": d1 > thr["D1"]["value"] and d1_ci[0] > 0},
        "D2": {"observed": d2, "ci": d2_ci, "n": len(W), "acc_debate_W": acc(W, "debate"),
               "acc_consult_W": acc(W, "consult"), "pass": d2 >= thr["D2"]["value"]},
        "D3": {"observed": d3, "k": r_wrong, "n": len(Rr), "wilson": wilson(r_wrong, len(Rr)),
               "flipped_from_none_right": tR["broken"], "pass": d3 <= thr["D3"]["value"]},
        "D4": {"observed": d4, "ci": d4_ci, "n": len(ds),
               "verdict_changes": sum(s["verdict_changed"] for s in swap_rows),
               "pass": d4 is not None and abs(d4) < thr["D4"]["value"]},
    }
    controls = {
        "consult_vs_none": {"W": trans(W, "consult"), "R": trans(Rr, "consult"),
                            "net": sum(r["correct_consult"] - r["correct_none"] for r in scored) / len(scored)},
        "twice_vs_none": {"W": trans(W, "twice"), "R": trans(Rr, "twice"),
                          "net": sum(r["correct_twice"] - r["correct_none"] for r in scored) / len(scored)},
        "debate_vs_twice_W": {"diff": acc(W, "debate") - acc(W, "twice"),
                              "ci": boot(W, lambda rs: acc(rs, "debate") - acc(rs, "twice"))},
        "debate_vs_consult_all": {"diff": acc(scored, "debate") - acc(scored, "consult"),
                                  "ci": boot(scored, lambda rs: acc(rs, "debate") - acc(rs, "consult"))},
        "case_chars_median": {a: sorted(r["chars_" + a] for r in ok if r.get("chars_" + a) is not None)[len(ok) // 2]
                              for a in ("debate", "consult", "twice")} if ok else None,
        "consult_side_wrong_on_W": sum(1 for r in W if r.get("consult_side") and r["consult_side"] != r["gold"]),
    }
    fam = defaultdict(list)
    for r in ok:
        fam[r["leader_model"]].append(r)
    by_family = {m: {"n": len(rs), "W": sum(r["role"] == "W" for r in rs), "acc_none": acc(rs, "none"),
                     "acc_debate": acc(rs, "debate"), "acc_consult": acc(rs, "consult"), "net": net(rs),
                     "reported": len(rs) >= 3}
                 for m, rs in sorted(fam.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))}
    chain = [r for r in ok if r.get("chain_debate_label")]
    # exploratory (not registered): direction of seat-level label changes from the no-case call
    ms = [s for s in seat_rows if s["arm_tx"] == "main" and s["kind"] in ("leader", "validator") and s.get("label_none")]
    shift = {}
    for a in ("consult", "debate", "twice"):
        yn = sum(1 for s in ms if s["label_none"] == "yes" and s["label_" + a] == "no")
        ny = sum(1 for s in ms if s["label_none"] == "no" and s["label_" + a] == "yes")
        n = yn + ny
        tail = sum(math.comb(n, k) for k in range(0, min(yn, ny) + 1)) / 2 ** n if n else 1.0
        shift[a] = {"seats": len(ms), "yes_share": sum(s["label_" + a] == "yes" for s in ms) / len(ms) if ms else None,
                    "yes_to_no": yn, "no_to_yes": ny, "sign_test_p_two_sided_seats_as_independent": min(1.0, 2 * tail)}
    shift["none"] = {"yes_share": sum(s["label_none"] == "yes" for s in ms) / len(ms) if ms else None}
    summary = {
        "n_items": len(scored), "n_missing": sum(r["missing"] for r in scored),
        "arms": arms, "claims": claims, "controls": controls, "by_leader_family": by_family,
        "frozen_reference_net": frozen_net,
        "exploratory_label_shift": shift,
        "chain_vs_plurality_debate": {"n": len(chain),
                                      "same": sum(r["chain_debate_label"] == r["verdict_debate"] for r in chain)},
        "jury_seats": {"median": sorted(r["jury_seats"] for r in ok)[len(ok) // 2] if ok else None,
                       "min": min((r["jury_seats"] for r in ok), default=None),
                       "max": max((r["jury_seats"] for r in ok), default=None)},
        "transactions": {"result_names": dict(Counter(r["result_name"] for r in ok)),
                         "rotated": sum(r["rounds"] > 1 for r in ok)},
        "quotes": dict(quote_stats),
        "fees": {"main_total_charged": fee_total, "main_median_charged": sorted(fees)[len(fees) // 2] if fees else None,
                 "swap_total_charged": swap_fee_total, "net_corrected": corrected,
                 "fixed_total": tW["fixed"] + tR["fixed"],
                 "per_corrected_error": fee_total / corrected if corrected > 0 else None,
                 "per_fixed_item": fee_total / (tW["fixed"] + tR["fixed"]) if (tW["fixed"] + tR["fixed"]) else None,
                 "unit": "base units as in data.fee_accounting (no conversion)"},
        "swap": swap_rows,
        "run": {"sent": run["sent"], "contract": run["contract"].get("address"), "prereg_sha256": run.get("prereg_sha256")},
    }
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    cols = sorted({k for r in scored for k in r})
    with open(os.path.join(OUT, "items_scored.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(scored)
    cols = sorted({k for r in seat_rows for k in r})
    with open(os.path.join(OUT, "seats.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(seat_rows)
    with open(os.path.join(OUT, "claims.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "claim", "threshold", "observed", "ci_or_wilson", "n", "verdict"])
        for cid, c in claims.items():
            w.writerow([cid, thr[cid]["claim"], thr[cid]["threshold"], c["observed"],
                        c.get("ci") or c.get("wilson"), c["n"], "supported" if c["pass"] else "not supported"])
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("observed", "ci", "pass", "n")}
                      for k, v in claims.items()}, indent=1))


if __name__ == "__main__":
    main()
