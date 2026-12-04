#!/usr/bin/env python3
"""
Turn data/metrics.jsonl into the results: per-cell tables, deltas against the noop baseline,
the fee formula check and the dose-response slopes. Writes data/summary.json and
data/summary.md (the tables the README quotes).

    python scripts/analyze.py

Statistics: 95% Wilson score intervals for proportions; 95% percentile bootstrap intervals
(10,000 resamples, fixed seed) for medians, differences of medians and regression slopes.
Fees are studionet base units (the chain's smallest unit), never converted to money.
"""
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import plan  # noqa: E402

DATA = os.path.join(ROOT, "data")
B = 10_000
SEED = 7
G9 = 10 ** 9

BASE_GAS = 314_512          # proposalReceipt.estimatedGas of a 1,032-byte receipt (observed)
BASE_RECEIPT_BYTES = 1_032
GAS_PER_BYTE = 16           # policy_snapshot.calldata_gas_per_byte
WRAPPER_BYTES = 1_024       # policy_snapshot.receipt_wrapper_bytes

ORDER = ["base", "deploy_base", "deploy_pad64k", "blob_64k", "tm_put_10", "tm_put_200", "arr_push_200",
         "fat_noop", "fat_scan", "calldata_1k", "calldata_16k", "calldata_64k", "burn_100k", "burn_1m",
         "web_1", "web_2", "web_3", "llm_1", "both_1", "web_1_out4k", "emit_1"]
LABEL = {
    "base": "noop() baseline", "deploy_base": "deploy, 6.8 KB source", "deploy_pad64k": "deploy, +64 KB source",
    "blob_64k": "rewrite a 64 KB string", "tm_put_10": "TreeMap +10 entries", "tm_put_200": "TreeMap +200 entries",
    "arr_push_200": "DynArray +200 values", "fat_noop": "noop() on 2,000-entry/256 KB contract",
    "fat_scan": "scan 2,000 TreeMap entries", "calldata_1k": "1 KB argument", "calldata_16k": "16 KB argument",
    "calldata_64k": "64 KB argument", "burn_100k": "100k-step Python loop", "burn_1m": "1M-step Python loop",
    "web_1": "1 web block", "web_2": "2 web blocks", "web_3": "3 web blocks", "llm_1": "1 LLM block",
    "both_1": "1 block: web + LLM", "web_1_out4k": "1 web block, 4 KB agreed output", "emit_1": "emit 1 message",
}


# ------------------------------------------------------------------ statistics

def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def quantile(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def median(xs):
    return quantile(xs, 0.5)


def boot(fn, samples, b=B, seed=SEED):
    """Percentile bootstrap: fn(*resampled) over independent resamples of each sample."""
    rnd = random.Random(seed)
    vals = []
    for _ in range(b):
        rs = [[s[rnd.randrange(len(s))] for _ in s] for s in samples]
        v = fn(*rs)
        if v is not None:
            vals.append(v)
    return (quantile(vals, 0.025), quantile(vals, 0.975))


def fisher(a, n1, b, n2):
    """Two-sided Fisher exact test for a/n1 vs b/n2 (sum of tables at most as likely)."""
    k, n = a + b, n1 + n2

    def pr(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(n, k)
    p0 = pr(a)
    return min(1.0, sum(pr(x) for x in range(max(0, k - n2), min(k, n1) + 1) if pr(x) <= p0 * (1 + 1e-9)))


HEAVY = ("fat_scan", "burn_1m", "llm_1", "both_1")       # leader run > 1 s median


def ols_slope(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx


def slope_ci(groups, field):
    """Slope of field on the group level x, bootstrapped by resampling within each level."""
    levels = sorted(groups)
    samples = [[r[field] for r in groups[x] if r.get(field) is not None] for x in levels]

    def fit(*ss):
        xs = [x for x, s in zip(levels, ss) for _ in s]
        ys = [y for s in ss for y in s]
        return ols_slope(xs, ys)
    return fit(*samples), boot(fit, samples)


def diff_median_ci(a, b):
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    if not a or not b:
        return None, (None, None)
    return median(a) - median(b), boot(lambda x, y: median(x) - median(y), [a, b])


# ------------------------------------------------------------------ fee model

def predicted_gas(receipt_bytes):
    return BASE_GAS + GAS_PER_BYTE * (receipt_bytes - BASE_RECEIPT_BYTES)


def fee_model_check(rows):
    """Does every proposal receipt follow gas = 314,512 + 16 x (receiptBytes - 1,032) and
    receiptBytes = 1,024 + eqBlocksOutputsLength, and fee = gas x receiptGasPrice?"""
    ok_gas = ok_bytes = ok_fee = n = 0
    misses = []
    for r in rows:
        if r.get("estimated_gas") is None:
            continue
        n += 1
        g = r["estimated_gas"] == predicted_gas(r["receipt_bytes"])
        b = r["receipt_bytes"] == WRAPPER_BYTES + r["eq_outputs_length"]
        f = r["proposal_fee"] == r["estimated_gas"] * 250_000_000
        ok_gas += g
        ok_bytes += b
        ok_fee += f
        if not (g and b and f):
            misses.append(r["tx"])
    return {"n": n, "gas_formula_exact": ok_gas, "receipt_bytes_formula_exact": ok_bytes,
            "fee_equals_gas_times_price": ok_fee, "misses": misses}


# ------------------------------------------------------------------ cells

def cell_stats(rows, base_rows):
    n = len(rows)
    acc = sum(1 for r in rows if r["result_name"] == "MAJORITY_AGREE")
    first = sum(1 for r in rows if r["accepted_first_round"])
    vseats = sum(r["validator_seats"] for r in rows)
    idle = sum(r["idle_seats"] for r in rows)
    charged = [r["charged"] for r in rows]
    primary = [r["primary_fee"] for r in rows]
    base_primary = median([r["primary_fee"] for r in base_rows])
    td = [r["t_decided_s"] for r in rows]
    d, dci = diff_median_ci(td, [r["t_decided_s"] for r in base_rows])
    kid_charged = [sum(k["charged"] or 0 for k in r.get("children") or []) for r in rows]
    # time-matched comparison: baseline runs from the same reps as this cell only
    reps = {r["rep"] for r in rows}
    matched = [r["t_decided_s"] for r in base_rows if r["rep"] in reps]
    dm, dmci = diff_median_ci(td, matched) if len(matched) >= 2 else (None, (None, None))
    return {
        "n": n,
        "accepted": acc, "accepted_ci": wilson(acc, n),
        "accepted_first_round": first, "first_round_ci": wilson(first, n),
        "rounds_mean": sum(r["rounds"] for r in rows) / n,
        "seats_mean": sum(r["seats"] for r in rows) / n,
        "validator_seats": vseats, "idle_seats": idle, "idle_share": idle / vseats if vseats else None,
        "idle_ci": wilson(idle, vseats),
        "t_decided_median": median(td), "t_decided_median_ci": boot(median, [td]) if n > 1 else (None, None),
        "t_decided_p90": quantile(td, 0.9),
        "t_decided_delta_vs_base": d, "t_decided_delta_ci": dci,
        "t_decided_delta_vs_base_same_reps": dm, "t_decided_delta_same_reps_ci": dmci,
        "t_finalized_median": median([r["t_finalized_s"] for r in rows]),
        "t_leader_run_median": median([r["t_leader_run_s"] for r in rows]),
        "t_validator_run_median": median([r["t_validator_run_median_s"] for r in rows]),
        "leader_processing_ms_median": median([r["leader_processing_ms"] for r in rows]),
        "storage_reads_median": median([(r["host_calls"] or {}).get("STORAGE_READ") for r in rows]),
        "charged_values": sorted(Counter(charged).items()),
        "exec_values": sorted(set(r["exec_consumed"] for r in rows)),
        "charged_median": median(charged),
        "primary_median": median(primary),
        "primary_delta_vs_base": median(primary) - base_primary,
        "primary_ratio_vs_base": median(primary) / base_primary,
        "children_charged_median": median(kid_charged),
        "message_fee_median": median([r["message_fee"] for r in rows]),
        "receipt_bytes": sorted(set(r["receipt_bytes"] for r in rows)),
        "eq_outputs_length": sorted(set(r["eq_outputs_length"] for r in rows)),
        "storage_fee_max": max(r["storage_fee"] or 0 for r in rows),
        "time_units": sorted(set(r["time_units"] for r in rows)),
        "models": dict(Counter(r["leader_model"] for r in rows)),
        "lanes": dict(Counter(r["lane"] for r in rows)),
    }


def load():
    rows = [json.loads(x) for x in open(os.path.join(DATA, "metrics.jsonl"))]
    return rows


def fmt_ci(v, ci, nd=1):
    if v is None:
        return "n/a"
    if ci[0] is None:
        return f"{v:.{nd}f}"
    return f"{v:.{nd}f} [{ci[0]:.{nd}f}, {ci[1]:.{nd}f}]"


def pct(k, n, ci):
    return f"{k}/{n} ({100 * ci[0]:.0f}–{100 * ci[1]:.0f}%)"


def main():
    rows = load()
    by = defaultdict(list)
    for r in rows:
        by[r["cell"]].append(r)
    base = by["base"]
    cells = {c: cell_stats(by[c], base) for c in ORDER if by.get(c)}
    measured = [r for r in rows if r["cell"] in plan.CELLS or r["cell"] in ("deploy_base", "fat_fill")]

    # dose-response: web blocks 0..3 (0 = baseline noop)
    k_groups = {0: base, 1: by["web_1"], 2: by["web_2"], 3: by["web_3"]}
    slopes = {}
    for f in ("t_decided_s", "t_leader_run_s", "t_validator_run_median_s", "primary_fee"):
        s, ci = slope_ci(k_groups, f)
        slopes["web_blocks:" + f] = {"slope": s, "ci": ci}
    burn = {0: base, 100_000: by["burn_100k"], 1_000_000: by["burn_1m"]}
    for f in ("t_leader_run_s", "t_decided_s", "leader_processing_ms"):
        s, ci = slope_ci(burn, f)
        slopes["burn_per_1m:" + f] = {"slope": s * 1e6 if s is not None else None,
                                      "ci": tuple(x * 1e6 for x in ci) if ci[0] is not None else ci}
    calld = {0: base, 1024: by["calldata_1k"], 16384: by["calldata_16k"], 65536: by["calldata_64k"]}
    s, ci = slope_ci(calld, "t_decided_s")
    slopes["calldata_per_64k:t_decided_s"] = {"slope": s * 65536, "ci": tuple(x * 65536 for x in ci)}

    # whole-run figures
    all_vs = sum(r["validator_seats"] for r in measured)
    all_idle = sum(r["idle_seats"] for r in measured)
    multi = [r for r in measured if r["rounds"] > 1]
    kids = [k for r in rows for k in r.get("children") or []]
    early = [r["t_decided_s"] for r in base if r["rep"] < 5]
    late = [r["t_decided_s"] for r in base if r["rep"] >= 5]
    drift, drift_ci = diff_median_ci(late, early)
    hv = [r for r in measured if r["cell"] in HEAVY]
    lt = [r for r in measured if r["cell"] not in HEAVY]
    hi_i, hi_n = sum(r["idle_seats"] for r in hv), sum(r["validator_seats"] for r in hv)
    lo_i, lo_n = sum(r["idle_seats"] for r in lt), sum(r["validator_seats"] for r in lt)
    summary = {
        "idle_heavy_vs_light": {"heavy_cells": HEAVY, "heavy": [hi_i, hi_n, wilson(hi_i, hi_n)],
                                "light": [lo_i, lo_n, wilson(lo_i, lo_n)], "fisher_p": fisher(hi_i, hi_n, lo_i, lo_n)},
        "drift_base_late_minus_early": {"delta": drift, "ci": drift_ci, "early_median": median(early),
                                        "late_median": median(late)},
        "n_rows": len(rows),
        "n_measured_cells": sum(len(by[c]) for c in plan.CELLS if c in by),
        "window": [min(r["sent_at"] for r in rows if r.get("sent_at")), max(r["sent_at"] for r in rows if r.get("sent_at"))],
        "cells": cells,
        "slopes": slopes,
        "fee_model": fee_model_check(rows),
        "all_accepted": sum(1 for r in measured if r["result_name"] == "MAJORITY_AGREE"),
        "all_n": len(measured),
        "multi_round": [r["tx"] for r in multi],
        "idle": {"idle": all_idle, "validator_seats": all_vs, "share": all_idle / all_vs, "ci": wilson(all_idle, all_vs)},
        "seats_per_round": dict(Counter(r["seats"] // max(r["rounds"], 1) for r in measured)),
        "storage_fee_nonzero": sum(1 for r in rows if r["storage_fee"]),
        "time_units": dict(Counter(r["time_units"] for r in rows)),
        "charged_check_ok": sum(1 for r in rows if r["charged_check"]),
        "children": kids,
        "models": dict(Counter(r["leader_model"] for r in rows)),
    }
    json.dump(summary, open(os.path.join(DATA, "summary.json"), "w"), indent=1, default=list)

    # markdown tables
    L = []
    L.append("| Cell | What it varies | n | Accepted (round 1) | Rounds | Idle validator seats | Decided median [95% CI] (s) | Δ vs noop [95% CI] (s) | Leader run (s) | Validator run (s) | Fee, median (×10⁹) | Fee vs noop |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in ORDER:
        if c not in cells:
            continue
        s = cells[c]
        fee = s["primary_median"] / G9
        extra = ""
        if s["message_fee_median"]:
            extra = f" + child {s['children_charged_median'] / G9:,.0f}"
        rel = (s["primary_ratio_vs_base"] - 1) * 100
        L.append(f"| `{c}` | {LABEL[c]} | {s['n']} | {pct(s['accepted_first_round'], s['n'], s['first_round_ci'])} | "
                 f"{s['rounds_mean']:.2f} | {s['idle_seats']}/{s['validator_seats']} | "
                 f"{fmt_ci(s['t_decided_median'], s['t_decided_median_ci'])} | "
                 f"{'—' if c == 'base' else fmt_ci(s['t_decided_delta_vs_base'], s['t_decided_delta_ci'])} | "
                 f"{s['t_leader_run_median'] if s['t_leader_run_median'] is None else round(s['t_leader_run_median'], 2)} | "
                 f"{s['t_validator_run_median'] if s['t_validator_run_median'] is None else round(s['t_validator_run_median'], 2)} | "
                 f"{fee:,.0f}{extra} | {'+' if rel >= 0 else ''}{rel:.2f}% |")
    L.append("")
    L.append("| Cell | Receipt bytes | eq output length | Storage fee | Storage reads (leader) | Time units | Execution fee values seen (×10⁹) |")
    L.append("|---|---|---|---|---|---|---|")
    for c in ORDER:
        if c not in cells:
            continue
        s = cells[c]
        vals = ", ".join(f"{v / G9:,.0f}" for v in s["exec_values"])
        L.append(f"| `{c}` | {', '.join(map(str, s['receipt_bytes']))} | {', '.join(map(str, s['eq_outputs_length']))} | "
                 f"{s['storage_fee_max']} | {s['storage_reads_median']} | {', '.join(map(str, s['time_units']))} | {vals} |")
    L.append("")
    L.append("| Slope | Estimate [95% CI] |")
    L.append("|---|---|")
    for k, v in slopes.items():
        L.append(f"| {k} | {fmt_ci(v['slope'], v['ci'], 3)} |")
    open(os.path.join(DATA, "summary.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))
    fm = summary["fee_model"]
    print(f"\nfee model: gas {fm['gas_formula_exact']}/{fm['n']}, bytes {fm['receipt_bytes_formula_exact']}/{fm['n']}, "
          f"fee {fm['fee_equals_gas_times_price']}/{fm['n']}; accepted {summary['all_accepted']}/{summary['all_n']}; "
          f"idle {all_idle}/{all_vs}; multi-round {len(multi)}; storage fee nonzero {summary['storage_fee_nonzero']}")


if __name__ == "__main__":
    main()
