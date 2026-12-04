"""Join data/runs.jsonl (estimates made before each send) with data/raw/*.json (the FINALIZED
transactions) and compute the error of every estimate.

usage: python analyze.py            -> results/per_tx.csv, results/summary.json, results/summary.md
Needs SIM (a genlayer-fee-distribution-simulator checkout) for the simulator columns.
"""
import csv
import glob
import gzip
import json
import math
import os
import statistics as stats
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sim_predict as S  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RES = os.path.join(ROOT, "results")
GEN = 10 ** 18
ORDER = ["simple", "fetch", "llm_one", "llm_multi", "store_1k", "store_16k", "store_64k", "deploy", "disagree"]


def I(x):
    return int(x) if x is not None else None


def load_raw():
    """FINALIZED transactions: data/transactions.jsonl.gz (published) plus any data/raw/*.json
    written by a new run (run `python analyze.py --pack` to fold those into the .gz)."""
    out = {}
    gz = os.path.join(DATA, "transactions.jsonl.gz")
    if os.path.exists(gz):
        with gzip.open(gz, "rt") as f:
            for line in f:
                t = json.loads(line)["tx"]
                out[t["hash"].lower()] = t
    for f in glob.glob(os.path.join(DATA, "raw", "*.json")):
        t = json.load(open(f))
        out[t["hash"].lower()] = t
    return out


def pack():
    raw = load_raw()
    with gzip.open(os.path.join(DATA, "transactions.jsonl.gz"), "wt") as f:
        for h in sorted(raw):
            f.write(json.dumps({"tx": raw[h]}, separators=(",", ":")) + "\n")
    print(f"packed {len(raw)} transactions")


def row_for(rec, tx):
    fa = (tx.get("data") or {}).get("fee_accounting") or {}
    rep = fa.get("execution_fee_report") or {}
    ch = rep.get("chargeableExecution") or {}
    attempts = fa.get("historical_execution_attempts") or []
    entries = (tx.get("consensus_history") or {}).get("consensus_results") or []
    locked = I(fa.get("paid_fee_value"))
    refunded = I(fa.get("total_refunded"))
    charged = I(fa.get("primary_fee_spent")) + I(fa.get("message_fee_consumed") or 0)
    tu = sum(int(r.get("timeUnitAmount", 0)) for r in fa.get("settlement_rounds") or [])
    gpt = int((fa.get("locked_prices") or {}).get("genPerTimeUnit", 0))
    dist = fa.get("fees_distribution") or {}
    est = rec.get("estimates") or {}
    tgt = est.get("targeted") or {}
    obs = tgt.get("observed") or {}
    budget = I(dist.get("executionBudgetPerRound"))
    per_attempt = [int(a.get("receiptFee", 0)) for a in attempts]
    r = {
        "type": rec["type"], "source": rec.get("source", "matrix"), "tag": rec.get("tag", "main"), "fee_mode": rec.get("fee_mode"),
        "budget_scale": rec.get("budget_scale", 1.0), "tx": tx["hash"], "status": tx.get("status"),
        "result_name": tx.get("result_name"), "attempts": len(entries),
        "rounds": "|".join(str(e.get("consensus_round")) for e in entries),
        "appealed": bool(tx.get("appealed")) or any("Appeal" in str(e.get("consensus_round")) for e in entries),
        "settlement_status": fa.get("status"), "settlement_reason": fa.get("settlement_reason"),
        "locked": locked, "refunded": refunded, "charged": charged,
        "charged_check": locked - refunded == charged,
        "exec_consumed": I(fa.get("execution_fee_consumed")), "receipt": I(ch.get("receipt")),
        "storage": I(ch.get("storage")), "time_units": tu, "time_unit_gen": tu * gpt,
        "overlay": I(fa.get("time_unit_overlay_spent")),
        "appeal_bonds_total": I(fa.get("appeal_bonds_total") or 0),
        "appeal_funding_total": I(fa.get("appeal_funding_total") or 0),
        "budget_per_round": budget, "max_attempt_fee": max(per_attempt) if per_attempt else 0,
        "budget_exceeded": bool(ch.get("executionBudgetExceeded")),
        "budget_overrun": I(ch.get("executionBudgetOverrun") or 0),
        "receipt_bytes": ((rep.get("proposalReceipt") or {}).get("receiptBytes")),
        "funded_rotations": "|".join(str(x) for x in dist.get("rotations") or []),
        "est_studio_default": I((est.get("studio_default") or {}).get("feeValue")),
        "est_sdk_default": I((est.get("sdk_default") or {}).get("feeValue")),
        "est_sdk_rotations0": I((est.get("sdk_rotations0") or {}).get("feeValue")),
        "est_targeted": I(tgt.get("feeValue")),
        "est_targeted_exec_point": I(obs.get("observedExecutionFee")),
        "est_targeted_budget": I((tgt.get("distribution") or {}).get("executionBudgetPerRound")),
        "appeal_charge_quote": I(rec.get("appeal_charge")),
        "est_sdk_appeal1": I((est.get("sdk_appeal1") or {}).get("feeValue")),
    }
    L, V = int(dist.get("leaderTimeunitsAllocation", 0)), int(dist.get("validatorTimeunitsAllocation", 0))
    h = S.happy(L, V)
    r["sim_apriori_tu"] = h["sender_net"]
    post, why = S.rebuild(tx)
    r["sim_aposteriori_tu"] = post["sender_net"] if post else None
    r["sim_aposteriori_note"] = why if not post else post["invariants"]
    for k in ("est_studio_default", "est_sdk_default", "est_sdk_rotations0", "est_targeted"):
        r["ratio_" + k[4:]] = (r[k] / charged) if (r[k] and charged) else None
    # the simulation's point prediction of what one leader attempt costs, vs the costliest real attempt
    r["ratio_exec_point_vs_max_attempt"] = (r["max_attempt_fee"] / r["est_targeted_exec_point"]
                                            if r["est_targeted_exec_point"] else None)
    r["budget_headroom"] = (budget / r["max_attempt_fee"]) if r["max_attempt_fee"] else None
    r["exec_collected"] = charged - r["time_unit_gen"] - (r["overlay"] or 0)
    r["exec_uncollected"] = r["exec_consumed"] - r["exec_collected"]
    r["tu_share_of_charged"] = (r["time_unit_gen"] + (r["overlay"] or 0)) / charged if charged else None
    return r


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


def summarize(rows):
    out = {}
    for t in ORDER + sorted({r["type"] for r in rows} - set(ORDER)):
        rs = [r for r in rows if r["type"] == t and r["tag"] == "main" and r["charged"]]
        if not rs:
            continue
        s = {"n": len(rs), "statuses": dict(stats_count(r["status"] for r in rs)),
             "attempts": dict(stats_count(r["attempts"] for r in rs))}
        for k in ("charged", "exec_consumed", "storage", "max_attempt_fee", "time_units", "locked"):
            v = [r[k] for r in rs if r[k] is not None]
            s[k] = {"min": min(v), "median": q(v, .5), "max": max(v)}
        for k in ("ratio_studio_default", "ratio_sdk_default", "ratio_sdk_rotations0", "ratio_targeted",
                  "ratio_exec_point_vs_max_attempt", "budget_headroom", "tu_share_of_charged"):
            v = [r[k] for r in rs if r.get(k) is not None]
            if v:
                s[k] = {"min": min(v), "median": q(v, .5), "max": max(v), "n": len(v)}
        s["studio_default_too_low"] = sum(1 for r in rs if r["est_studio_default"] and r["max_attempt_fee"] > int(78852000000000))
        s["sim_apriori_tu"] = sorted({r["sim_apriori_tu"] for r in rs})
        post = [r for r in rs if r["sim_aposteriori_tu"] is not None]
        s["sim_aposteriori_exact"] = f"{sum(1 for r in post if r['sim_aposteriori_tu'] == r['time_units'])}/{len(post)}"
        s["sim_apriori_exact"] = f"{sum(1 for r in rs if r['sim_apriori_tu'] == r['time_units'])}/{len(rs)}"
        s["refunded_gen_median"] = q([r["refunded"] for r in rs], .5) / GEN
        s["rotations_used"] = dict(stats_count(r["attempts"] - 1 for r in rs))
        s["exec_uncollected_max"] = max(r["exec_uncollected"] for r in rs)
        s["txs"] = [r["tx"] for r in rs]
        out[t] = s
    return out


def stats_count(it):
    d = {}
    for x in it:
        d[str(x)] = d.get(str(x), 0) + 1
    return d.items()


def main():
    raw = load_raw()
    rows, missing = [], []
    for line in open(os.path.join(DATA, "runs.jsonl")):
        rec = json.loads(line)
        h = (rec.get("tx") or "").lower()
        if rec.get("type", "").startswith("appeal_") and h in raw:
            # no appeal could be executed on studionet (see README); these are plain sends of the
            # same method with the targeted estimate, so they count as that method's samples
            rec = {**rec, "type": rec["type"][len("appeal_"):], "source": "appeal_attempt"}
        if h and h in raw:
            rows.append(row_for(rec, raw[h]))
        else:
            missing.append({k: rec.get(k) for k in ("type", "i", "tag", "fee_mode", "budget_scale", "tx", "send_error",
                                                     "wait_error", "fatal", "appeal_error", "error")})
    os.makedirs(RES, exist_ok=True)
    with open(os.path.join(RES, "per_tx.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    summ = summarize(rows)
    json.dump({"per_type": summ, "not_finalized_or_failed": missing,
               "probes": [r for r in rows if r["tag"] != "main"]}, open(os.path.join(RES, "summary.json"), "w"), indent=1)
    print(f"{len(rows)} finalized rows, {len(missing)} without a finalized tx")
    print(f"{'type':14} {'n':>2} {'charged GEN (median)':>20} {'static/actual':>14} {'targeted/actual':>16} {'attempt/sim-point max':>22} {'tu share':>9}")
    for t, s in summ.items():
        print(f"{t:14} {s['n']:>2} {s['charged']['median']/GEN:>20.8f} {s['ratio_sdk_default']['median']:>14.0f} "
              f"{s.get('ratio_targeted', {}).get('median', float('nan')):>16.2f} "
              f"{s.get('ratio_exec_point_vs_max_attempt', {}).get('max', float('nan')):>22.3f} "
              f"{s['tu_share_of_charged']['max']:>9.2e}")
    write_md(summ, rows, missing)


def g(x, d=8):
    return f"{x / GEN:.{d}f}"


def write_md(summ, rows, missing):
    L = ["# Results (generated by scripts/analyze.py)", "",
         "## Per type (tag main, targeted estimate sent; deploy: SDK default estimate sent)", "",
         "| Type | n | Attempts per tx | Charged, median GEN | Per-attempt fee vs simulation point (max) | Targeted deposit / charged (min-max) | SDK static default / charged (median) | Studio default fee / charged (min-max) | Time units actual (min-max) | Simulator a priori | Simulator rebuilt, exact |",
         "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for t, s in summ.items():
        tg = s.get("ratio_targeted")
        pt = s.get("ratio_exec_point_vs_max_attempt")
        L.append(f"| {t} | {s['n']} | {', '.join(f'{k}: {v}' for k, v in sorted(s['attempts'].items()))} | {g(s['charged']['median'])} | "
                 f"{(f'{pt[chr(109)+chr(97)+chr(120)]:.6f}' if pt else 'n/a')} | "
                 f"{(f'{tg[chr(109)+chr(105)+chr(110)]:.2f}-{tg[chr(109)+chr(97)+chr(120)]:.2f}' if tg else 'n/a')} | "
                 f"{s['ratio_sdk_default']['median']:.0f} | "
                 f"{s['ratio_studio_default']['min']:.3f}-{s['ratio_studio_default']['max']:.3f} | "
                 f"{s['time_units']['min']}-{s['time_units']['max']} | {', '.join(map(str, s['sim_apriori_tu']))} | {s['sim_aposteriori_exact']} |")
    L += ["", "## Under-funding probes (not in the table above)", "",
          "| Tag | Type | Fee mode | tx | Rounds | Budget per round | Costliest attempt | Overrun | Charged | Uncollected |",
          "|---|---|---|---|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        if r["tag"] == "main":
            continue
        L.append(f"| {r['tag']} | {r['type']} | {r['fee_mode']} | `{r['tx']}` | {r['rounds']} | {r['budget_per_round']} | "
                 f"{r['max_attempt_fee']} | {r['budget_overrun']} | {r['charged']} | {r['exec_uncollected']} |")
    L += ["", "## Sends without a finalized transaction", ""]
    for m in missing:
        L.append(f"- {m['type']} #{m['i']} ({m['tag']}, {m['fee_mode']}): " + (m.get('send_error') or m.get('fatal') or m.get('appeal_error') or m.get('error') or m.get('wait_error') or "?")[:220])
    open(os.path.join(RES, "summary.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    if "--pack" in sys.argv:
        pack()
    main()
