"""Tables from saved data only (no network): data/offline.json and data/summary.json.

    python -m eqsynth.analyze
"""
import base64
import glob
import gzip
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPILED = os.path.join(ROOT, "compiled")
LIVE = os.path.join(ROOT, "data", "live")
OFFLINE_OUT = os.path.join(ROOT, "data", "offline.json")
SUMMARY = os.path.join(ROOT, "data", "summary.json")
OFFLINE_KEYS = ("eqsynth_truth_judge", "eqsynth_yes_judge", "eqsynth_no_judge", "naive_strict", "naive_json")


def wilson(k, n, z=1.959964):
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def fisher(a, b, c, d):
    """Two-sided Fisher exact p for [[a, b], [c, d]]."""
    n1, n2, m1, n = a + b, c + d, a + c, a + b + c + d

    def lp(x):
        return (math.lgamma(n1 + 1) - math.lgamma(x + 1) - math.lgamma(n1 - x + 1) + math.lgamma(n2 + 1)
                - math.lgamma(m1 - x + 1) - math.lgamma(n2 - m1 + x + 1) - math.lgamma(n + 1) + math.lgamma(m1 + 1)
                + math.lgamma(n - m1 + 1))
    lo, hi = max(0, m1 - n2), min(n1, m1)
    p0 = lp(a)
    return round(min(1.0, sum(math.exp(lp(x)) for x in range(lo, hi + 1) if lp(x) <= p0 + 1e-9)), 4)


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


# ------------------------------------------------------------------ offline

def offline():
    per, pooled, props, lint, ident = {}, {}, {}, {}, {}
    for p in sorted(glob.glob(os.path.join(COMPILED, "*", "risk.json"))):
        r = json.load(open(p, encoding="utf-8"))
        per[r["intent"]] = {"cases": r["cases"], "offline": r["offline"], "uses_model_judge": r["uses_model_judge"],
                            "judge_dependent_false_accept_cases": r["judge_dependent_false_accept_cases"],
                            "naive_json_false_accepts": r["naive_json_false_accepts"], "warnings": r["warnings"],
                            "concerns": {c: {k: v[k] for k in ("cases", "refused_in_code", "refused_only_by_judge")}
                                         for c, v in r["concerns"].items()}}
        for key in OFFLINE_KEYS:
            agg = pooled.setdefault(key, {})
            for m, v in r["offline"][key].items():
                a = agg.setdefault(m, {"k": 0, "n": 0})
                a["k"] += v["k"]
                a["n"] += v["n"]
        for name, (ok, tot) in r["properties"].items():
            a = props.setdefault(name, [0, 0])
            a[0] += ok
            a[1] += tot
        lint[r["intent"]] = r["lint"]["ok"]
        for k, v in r["identity_control"].items():
            a = ident.setdefault(k, [0, 0])
            a[0] += bool(v)
            a[1] += 1
    for key in pooled:
        for m, v in pooled[key].items():
            pooled[key][m] = rate(v["k"], v["n"])
    cases = {}
    for v in per.values():
        for c, n in v["cases"].items():
            cases[c] = cases.get(c, 0) + n
    return {"intents": sorted(per), "per_intent": per, "pooled": pooled, "cases": cases,
            "cases_total": sum(cases.values()), "properties": props, "lint": lint,
            "identity_control_accepted": ident}


# ------------------------------------------------------------------ live

def calldata(b):
    pos = [0]

    def uleb():
        out = shift = 0
        while True:
            x = b[pos[0]]
            pos[0] += 1
            out |= (x & 0x7F) << shift
            shift += 7
            if not x & 0x80:
                return out

    def take(n):
        s = b[pos[0]:pos[0] + n]
        pos[0] += n
        return s

    def val():
        code = uleb()
        t, n = code & 7, code >> 3
        if t == 0:
            return {0: None, 1: False, 2: True}.get(n) if n != 3 else "0x" + take(20).hex()
        if t == 1:
            return n
        if t == 2:
            return -n - 1
        if t == 3:
            return bytes(take(n))
        if t == 4:
            return take(n).decode("utf-8")
        if t == 5:
            return [val() for _ in range(n)]
        if t == 6:
            return {take(uleb()).decode("utf-8"): val() for _ in range(n)}
        raise ValueError("bad calldata type %d" % t)
    return val()


def raw_index():
    idx = {}
    path = os.path.join(LIVE, "transactions.jsonl.gz")
    if os.path.exists(path):
        for line in gzip.open(path, "rt", encoding="utf-8"):
            t = json.loads(line)
            idx[t["hash"]] = t                       # last copy wins (a re-fetch replaces an earlier one)
    return idx


def leader_output(tx):
    lr = (tx.get("consensus_data") or {}).get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    res = (lr or {}).get("result")
    if not res:
        return None, (lr or {}).get("execution_result")
    raw = base64.b64decode(res)
    if raw[0] != 0:
        return {"error": raw[1:].decode("utf-8", "replace")[:200]}, (lr or {}).get("execution_result")
    v = calldata(raw[1:])
    try:
        return json.loads(v), (lr or {}).get("execution_result")
    except (TypeError, ValueError):
        return {"raw": v}, (lr or {}).get("execution_result")


def votes(tx):
    out = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        out += [v.get("vote") for v in e.get("validator_results") or []]
    return out


def live():
    run_p = os.path.join(LIVE, "run.json")
    if not os.path.exists(run_p):
        return None
    run = json.load(open(run_p, encoding="utf-8"))
    raw = raw_index()
    rows = []
    for key, rec in sorted(run["txs"].items()):
        tx = raw.get(rec.get("tx"))
        if not tx or tx.get("status") not in ("FINALIZED", "CANCELED"):
            continue
        out, exe = leader_output(tx)
        v = votes(tx)
        rounds = len((tx.get("consensus_history") or {}).get("consensus_results") or [])
        rows.append({"key": key, "tx": rec["tx"], "intent": rec["intent"], "comparator": rec["comparator"],
                     "mutation": rec["mutation"], "expect": rec["expect"], "honest": rec["mutation"].startswith("H"),
                     "status": tx.get("status"), "result_name": tx.get("result_name"),
                     "accepted": tx.get("result_name") == "MAJORITY_AGREE", "rounds": rounds,
                     "accepted_round1": tx.get("result_name") == "MAJORITY_AGREE" and rounds == 1,
                     "agree_votes": v.count("agree"), "disagree_votes": v.count("disagree"),
                     "leader_execution": exe, "mut_status": (out or {}).get("mut"),
                     "leader_out": (out or {}).get("out")})
    comps = ("eqsynth", "naive")
    honest, mut, per_intent = {}, {}, {}
    for c in comps:
        h = [r for r in rows if r["comparator"] == c and r["honest"]]
        honest[c] = {"accepted": rate(sum(r["accepted"] for r in h), len(h)),
                     "accepted_round1": rate(sum(r["accepted_round1"] for r in h), len(h)),
                     "mean_rounds": round(sum(r["rounds"] for r in h) / len(h), 3) if h else None,
                     "disagree_votes": sum(r["disagree_votes"] for r in h),
                     "agree_votes": sum(r["agree_votes"] for r in h)}
        m = [r for r in rows if r["comparator"] == c and not r["honest"] and r["mut_status"] == "ok"]
        rej = [r for r in m if r["expect"] == "reject"]
        acc = [r for r in m if r["expect"] == "accept"]
        mut[c] = {"reject_expected_accepted": rate(sum(r["accepted"] for r in rej), len(rej)),
                  "accept_expected_accepted": rate(sum(r["accepted"] for r in acc), len(acc)),
                  "false_accepts": sorted(r["key"] for r in rej if r["accepted"]),
                  "false_rejects": sorted(r["key"] for r in acc if not r["accepted"]),
                  "mutation_not_applied": sorted(r["key"] for r in rows if r["comparator"] == c and not r["honest"]
                                                 and r["mut_status"] != "ok")}
    for r in rows:
        pi = per_intent.setdefault(r["intent"], {})
        pi.setdefault(r["comparator"], {})[r["mutation"]] = {"result": r["result_name"], "rounds": r["rounds"],
                                                            "mut": r["mut_status"], "expect": r["expect"]}
    hk = [honest[c]["accepted"] for c in comps]
    mk = [mut[c]["reject_expected_accepted"] for c in comps]
    calls = [r for r in rows]
    return {
        "contract": run["contract"], "transactions_sent": run["sent"], "calls_finalised": len(calls),
        "calls_canceled": sum(1 for r in rows if r["status"] == "CANCELED"),
        "window_utc": [min((rec.get("sent_at") for rec in run["txs"].values() if rec.get("sent_at")), default=None),
                       max((rec.get("final_at") for rec in run["txs"].values() if rec.get("final_at")), default=None)],
        "honest": honest, "mutations": mut,
        "fisher_honest_eqsynth_vs_naive": fisher(hk[0]["k"], hk[0]["n"] - hk[0]["k"], hk[1]["k"], hk[1]["n"] - hk[1]["k"]),
        "fisher_false_accept_eqsynth_vs_naive": fisher(mk[0]["k"], mk[0]["n"] - mk[0]["k"], mk[1]["k"], mk[1]["n"] - mk[1]["k"]),
        "per_intent": per_intent, "rows": rows,
    }


def main():
    off = offline()
    with open(OFFLINE_OUT, "w", encoding="utf-8") as f:
        json.dump(off, f, indent=1, sort_keys=True)
        f.write("\n")
    lv = live()
    p = off["pooled"]
    summary = {
        "schema": "eqsynth.summary.v1",
        "intents": off["intents"],
        "offline": {k: off[k] for k in ("cases", "cases_total", "properties", "lint", "pooled", "identity_control_accepted")},
        "offline_headline": {
            "eqsynth_equivalent_accepted": p["eqsynth_truth_judge"]["equivalent_accepted"],
            "eqsynth_equivalent_accepted_excluding_fuzz": p["eqsynth_truth_judge"]["equivalent_accepted_excluding_fuzz"],
            "naive_json_equivalent_accepted_excluding_fuzz": p["naive_json"]["equivalent_accepted_excluding_fuzz"],
            "naive_strict_equivalent_accepted_excluding_fuzz": p["naive_strict"]["equivalent_accepted_excluding_fuzz"],
            "eqsynth_nonequivalent_accepted": p["eqsynth_truth_judge"]["nonequivalent_accepted"],
            "eqsynth_code_only_nonequivalent_accepted": p["eqsynth_yes_judge"]["nonequivalent_accepted"],
            "naive_strict_equivalent_accepted": p["naive_strict"]["equivalent_accepted"],
            "naive_json_equivalent_accepted": p["naive_json"]["equivalent_accepted"],
            "naive_json_nonequivalent_accepted": p["naive_json"]["nonequivalent_accepted"],
        },
        "live": {k: v for k, v in (lv or {}).items() if k != "rows"} if lv else None,
    }
    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
        f.write("\n")
    if lv:
        with open(os.path.join(ROOT, "data", "live_rows.json"), "w", encoding="utf-8") as f:
            json.dump(lv["rows"], f, indent=1, sort_keys=True, ensure_ascii=False)
            f.write("\n")
    print(json.dumps(summary["offline_headline"], indent=1))
    if lv:
        print(json.dumps({"honest": lv["honest"], "mutations": lv["mutations"]}, indent=1))


if __name__ == "__main__":
    main()
