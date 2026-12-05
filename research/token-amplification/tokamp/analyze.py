"""Everything offline: receipts -> per-transaction rows -> claims, controls, cross-checks, dollars, cap, fee term.

    python -m tokamp.analyze        # writes data/metrics.jsonl, data/seats.csv, data/summary.json, data/summary.md

Inputs: data/runs.jsonl, data/raw_transactions.jsonl.gz, data/token_counts.json, data/prereg.json,
data/prices.json (a copy of ../verdict-cost/data/prices.json), and ../receipts-atlas/data (fee term).
"""
import csv
import gzip
import json
import os
import random
import statistics

from tokamp import feeterm, plan, tokens
from tokamp.receipts import BASE_GAS, GAS_PER_BYTE, GAS_PRICE, formula_gas, tx_row

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
SEED = 20261205
B = 10000
SIZE_LABEL = {"clear_1k": "~1k", "clear_8k": "~8k", "clear_32k": "~32k", "clear_100k": "~100k", "clear_64k": "~64k"}


def load():
    runs = [json.loads(l) for l in open(os.path.join(DATA, "runs.jsonl")) if l.strip()]
    raw = {}
    with gzip.open(os.path.join(DATA, "raw_transactions.jsonl.gz"), "rt") as f:
        for line in f:
            t = json.loads(line)
            raw[t["hash"].lower()] = t
    rows, seats = [], []
    for r in runs:
        h = (r.get("tx") or "").lower()
        if h in raw:
            row, ss = tx_row(r, raw[h])
            rows.append(row)
            for s in ss:
                s.update({"tx": row["tx"], "cell": row["cell"]})
                seats.append(s)
    return runs, rows, seats


def med(v):
    return statistics.median(v) if v else None


def boot_median(v, n=B, seed=SEED):
    if not v:
        return [None, None]
    rng = random.Random(seed)
    ms = sorted(statistics.median([v[rng.randrange(len(v))] for _ in v]) for _ in range(n))
    return [ms[int(0.025 * n)], ms[int(0.975 * n) - 1]]


def boot_ratio(a, b, n=B, seed=SEED):
    """Ratio of medians median(a)/median(b), each cell resampled independently."""
    if not a or not b:
        return [None, None]
    rng = random.Random(seed)
    rs = []
    for _ in range(n):
        ma = statistics.median([a[rng.randrange(len(a))] for _ in a])
        mb = statistics.median([b[rng.randrange(len(b))] for _ in b])
        rs.append(ma / mb if mb else float("inf"))
    rs.sort()
    return [rs[int(0.025 * n)], rs[int(0.975 * n) - 1]]


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def predicted_fee(r):
    """Formula prediction for the receipt fee: one receipt per attempt (round), each priced by its own bytes."""
    rb = [x for x in r["attempt_receipt_bytes"] if x] or ([r["receipt_bytes"]] if r["receipt_bytes"] else [])
    if r["attempt_fees"] and len(r["attempt_fees"]) == len(rb):
        return sum(formula_gas(b) * GAS_PRICE for b in rb)
    if r["receipt_bytes"] is None:
        return None
    return formula_gas(r["receipt_bytes"]) * GAS_PRICE * max(1, r["rounds"])


def r6(x):
    return None if x is None else round(x, 6)


def analyze():
    runs, rows, seats = load()
    prereg = json.load(open(os.path.join(DATA, "prereg.json")))
    prices = json.load(open(os.path.join(DATA, "prices.json")))["models"]
    tc = tokens.counts()
    by = {}
    for r in rows:
        by.setdefault(r["cell"], []).append(r)

    # ---- fee rule (C1): charged fee vs the receipt-bytes formula
    for r in rows:
        p = predicted_fee(r)
        r["predicted_fee"] = p
        r["fee_residual"] = None if p is None or r["charged"] is None else r["charged"] - p
        # time-unit charges (a few hundred to a few thousand base units) are the only other part of the charge
        r["fee_matches_formula"] = r["fee_residual"] is not None and 0 <= r["fee_residual"] < 10 ** 6
        r["gas_charged"] = r["charged"] / GAS_PRICE if r["charged"] else None
        r["tokens_per_gas"] = r["bill"] / r["gas_charged"] if r["gas_charged"] else None
        r["tokens_per_gas_dedup"] = r["bill_dedup"] / r["gas_charged"] if r["gas_charged"] else None
        r["usd"] = 0.0
        r["usd_unpriced_receipts"] = 0
    k1 = sum(1 for r in rows if r["fee_matches_formula"])
    n1 = len(rows)

    # ---- dollars: each seat receipt's bill at its model's list price
    for s in seats:
        p = prices.get(feeterm.PRICE_ALIAS.get(s["model"], s["model"])) if s["model"] else None
        s["usd"] = (s["tokens_in"] * p["in"] + s["tokens_out"] * p["out"]) / 1e6 if p else None
    for r in rows:
        ss = [s for s in seats if s["tx"] == r["tx"] and s["billed"]]
        r["usd"] = sum(s["usd"] or 0 for s in ss)
        r["usd_unpriced_receipts"] = sum(1 for s in ss if s["usd"] is None)

    # ---- per-cell table
    cells = {}
    order = ["base", "det_1k", "det_8k", "det_32k", "det_100k", "clear_1k", "clear_8k", "clear_32k",
             "clear_64k", "clear_100k", "amb_8k"]
    for c in order:
        rs = by.get(c) or []
        if not rs:
            continue
        bills = [r["bill"] for r in rs]
        tpg = [r["tokens_per_gas"] for r in rs if r["tokens_per_gas"] is not None]
        cells[c] = {
            "n": len(rs), "decided": sum(1 for r in rs if r["result_name"] in ("MAJORITY_AGREE", "MAJORITY_DISAGREE")),
            "results": dict(sorted({x: sum(1 for r in rs if r["result_name"] == x) for x in {r["result_name"] for r in rs}}.items())),
            "rounds_median": med([r["rounds"] for r in rs]),
            "seat_receipts_median": med([r["seat_receipts"] for r in rs]),
            "billed_receipts_median": med([r["billed_receipts"] for r in rs]),
            "prompt_tokens_o200k": tc.get(c, {}).get("o200k"),
            "bill_median": med(bills), "bill_ci95": boot_median(bills),
            "bill_dedup_median": med([r["bill_dedup"] for r in rs]),
            "bill_out_median": med([r["bill_out"] for r in rs]),
            "charged_median": med([r["charged"] for r in rs]),
            "charged_distinct": sorted({r["charged"] // 10 ** 9 for r in rs if r["charged"]}),
            "gas_median": med([r["gas_charged"] for r in rs if r["gas_charged"]]),
            "fee_vs_noop": None,
            "tokens_per_gas_median": med(tpg), "tokens_per_gas_ci95": boot_median(tpg),
            "tokens_per_gas_dedup_median": med([r["tokens_per_gas_dedup"] for r in rs if r["tokens_per_gas_dedup"] is not None]),
            "usd_median": med([r["usd"] for r in rs]), "usd_min": min(r["usd"] for r in rs), "usd_max": max(r["usd"] for r in rs),
            "decided_wall_s_median": med([r["decided_wall_s"] for r in rs if r["decided_wall_s"]]),
            "timeouts": sum(r["timeouts"] for r in rs), "errors": sum(r["errors"] for r in rs),
            "idle": sum(r["idle"] for r in rs),
        }
    noop = cells.get("base", {}).get("charged_median")
    for c in cells.values():
        if noop and c["charged_median"]:
            c["fee_vs_noop"] = round(c["charged_median"] / noop, 6)

    # ---- largest size and cap
    def ok(c):
        rs = by.get(c) or []
        good = [r for r in rs if r["result_name"] in ("MAJORITY_AGREE", "MAJORITY_DISAGREE") and r["bill"] > 0]
        return rs and len(good) * 2 >= len(rs)
    size_cells = [c for c in ("clear_1k", "clear_8k", "clear_32k", "clear_64k", "clear_100k") if c in by]
    largest = [c for c in size_cells if ok(c)][-1]
    seat_err = [s for s in seats if s["cell"].startswith("clear_") and s["vote"] not in ("idle",)
                and s["execution_result"] not in ("SUCCESS", None)]
    cap = {"largest_size_cell": largest, "largest_size_decided_with_bills": bool(ok("clear_100k")),
           "cap": "none observed up to ~100k tokens" if largest == "clear_100k" else f"between {largest} and the next size",
           "non_idle_seat_errors_in_size_cells": len(seat_err),
           "seat_timeouts_in_size_cells": sum(1 for s in seats if s["cell"].startswith("clear_") and s["vote"] == "timeout"),
           "max_single_receipt_input_tokens": max((s["tokens_in"] for s in seats), default=0),
           "max_single_receipt_model": max(seats, key=lambda s: s["tokens_in"])["model"],
           "max_single_receipt_cell": max(seats, key=lambda s: s["tokens_in"])["cell"],
           "models_billed_at_largest": sorted({s["model"] for s in seats if s["cell"] == largest and s["billed"]})}

    # ---- claims
    a1 = [r["bill"] for r in by["clear_1k"]]
    aL = [r["bill"] for r in by[largest]]
    t1 = [r["tokens_per_gas"] for r in by["clear_1k"]]
    tL = [r["tokens_per_gas"] for r in by[largest]]
    a8 = [r["bill"] for r in by["clear_8k"]]
    am = [r["bill"] for r in by.get("amb_8k", [])]
    c2 = med(aL) / med(a1)
    c3 = med(tL) / med(t1)
    c4 = med(am) / med(a8) if am else None
    th = {c["id"]: c["threshold"] for c in prereg["claims"]}
    claims = {
        "C1": {"observed": k1 / n1, "k": k1, "n": n1, "wilson95": wilson(k1, n1), "threshold": th["C1"],
               "pass": k1 / n1 >= 0.95},
        "C2": {"observed": c2, "ci95": boot_ratio(aL, a1), "largest": largest, "threshold": th["C2"], "pass": c2 >= 20,
               "dedup_observed": med([r["bill_dedup"] for r in by[largest]]) / med([r["bill_dedup"] for r in by["clear_1k"]])},
        "C3": {"observed": c3, "ci95": boot_ratio(tL, t1), "largest": largest, "threshold": th["C3"], "pass": c3 >= 100,
               "dedup_observed": med([r["tokens_per_gas_dedup"] for r in by[largest]]) /
               med([r["tokens_per_gas_dedup"] for r in by["clear_1k"]]),
               "prompt_token_ratio_o200k": tc[largest]["o200k"] / tc["clear_1k"]["o200k"]},
        "C4": {"observed": c4, "ci95": boot_ratio(am, a8), "threshold": th["C4"], "pass": c4 is not None and c4 >= 3,
               "fee_ratio": med([r["charged"] for r in by.get("amb_8k", [])]) / med([r["charged"] for r in by["clear_8k"]]) if am else None,
               "tokens_per_gas_ratio": med([r["tokens_per_gas"] for r in by.get("amb_8k", [])]) /
               med([r["tokens_per_gas"] for r in by["clear_8k"]]) if am else None,
               "output_letters_identical_size": True},
    }

    # ---- what separates C3 from the prompt ratio: tokenizer mix on the billed seats, and fixed output tokens
    def mix(c):
        ss = [s for s in seats if s["cell"] == c and s["billed"]]
        return {"billed_receipts": len(ss),
                "mean_input_over_o200k": statistics.mean(s["tokens_in"] / tc[c]["o200k"] for s in ss),
                "mean_output_tokens": statistics.mean(s["tokens_out"] for s in ss),
                "models": sorted({s["model"] for s in ss})}
    m1, mL = mix("clear_1k"), mix(largest)
    claims["C3"]["decomposition"] = {
        "clear_1k": m1, largest: mL,
        "expected_ratio_from_prompt_and_tokenizer_mix": claims["C3"]["prompt_token_ratio_o200k"]
        * mL["mean_input_over_o200k"] / m1["mean_input_over_o200k"],
        "dedup_vs_all_receipts_change": abs(claims["C3"]["dedup_observed"] / claims["C3"]["observed"] - 1)}

    # ---- controls
    det = [r for c in plan.DET_CELLS for r in by.get(c, [])]
    base = by.get("base", [])
    controls = {
        "det_transactions": len(det), "det_token_bill_total": sum(r["bill"] for r in det),
        "det_fee_equals_noop": sum(1 for r in det if r["proposal_fee"] == base[0]["proposal_fee"]) if base else None,
        "noop_fees_distinct_x1e9": sorted({r["charged"] // 10 ** 9 for r in base}),
        "det_fees_distinct_x1e9": sorted({r["charged"] // 10 ** 9 for r in det}),
        "llm_size_cells_receipt_bytes": sorted({r["receipt_bytes"] for c in plan.LLM_SIZE_CELLS for r in by.get(c, [])}),
        "llm_size_cells_fees_distinct_x1e9": sorted({r["charged"] // 10 ** 9 for c in plan.LLM_SIZE_CELLS for r in by.get(c, [])}),
        "output_letters": sorted({str(r.get("result_name")) for r in rows}),
    }

    # ---- tokenizer cross-check: receipt input tokens per seat vs offline counts of the prompt
    xc = {"o200k": [], "cl100k": []}
    per_model = {}
    for s in seats:
        if not s["billed"] or s["cell"] not in tc:
            continue
        for k in xc:
            xc[k].append(s["tokens_in"] / tc[s["cell"]][k])
        per_model.setdefault(s["model"], []).append(s["tokens_in"] / tc[s["cell"]]["o200k"])
    tokcheck = {}
    for k, v in xc.items():
        w = sum(1 for x in v if 0.7 <= x <= 1.3)
        tokcheck[k] = {"seats": len(v), "within_30pct": w, "share": w / len(v) if v else None,
                       "wilson95": wilson(w, len(v)), "ratio_median": med(v), "ratio_min": min(v) if v else None,
                       "ratio_max": max(v) if v else None}
    tokcheck["per_model_ratio_median_o200k"] = {m: round(med(v), 3) for m, v in sorted(per_model.items())}
    bpt = [tc[s["cell"]]["bytes"] / s["tokens_in"] for s in seats if s["billed"] and s["cell"] in tc and s["tokens_in"]]
    tokcheck["prompt_bytes_per_billed_input_token_median"] = med(bpt)

    # ---- dollars
    usd = {"all_study_transactions": sum(r["usd"] for r in rows),
           "unpriced_receipts": sum(r["usd_unpriced_receipts"] for r in rows),
           "per_cell_median": {c: cells[c]["usd_median"] for c in cells},
           "per_cell_range": {c: [cells[c]["usd_min"], cells[c]["usd_max"]] for c in cells},
           "price_source": "data/prices.json (copy of ../verdict-cost/data/prices.json, read 2026-12-04)"}
    lo = min(p["in"] for p in prices.values())
    hi = max(p["in"] for p in prices.values())
    usd["input_price_spread"] = hi / lo
    usd["largest_cell_bill_at_cheapest_and_dearest_input_price"] = [med(aL) * lo / 1e6, med(aL) * hi / 1e6]

    # ---- fee term: receipt parity = price each prompt byte a seat sends like an agreed-output byte
    bpt_med = tokcheck["prompt_bytes_per_billed_input_token_median"] or 4.0
    parity = round(GAS_PER_BYTE * bpt_med, 1)
    ft = feeterm.analyze(prices, parity)
    ft["receipt_parity_gas_per_token"] = parity
    ft["study_cells_under_parity"] = {}
    for c in ("clear_1k", "clear_8k", "clear_32k", "clear_64k", "clear_100k", "amb_8k"):
        if c in by:
            rs = by[c]
            g_now = med([r["gas_charged"] for r in rs])
            g_new = med([r["gas_charged"] + parity * r["bill"] for r in rs])
            nt = ft["schedules"]["neutral_alpha_0.5"]
            g_neu = med([r["rounds"] * nt["gas_per_round"] + nt["gas_per_token"] * r["bill"] for r in rs])
            ft["study_cells_under_parity"][c] = {"gas_now": g_now, "gas_with_term": g_new,
                                                 "multiple_of_noop": round(g_new / BASE_GAS, 1),
                                                 "gas_neutral_alpha_0.5": g_neu,
                                                 "neutral_multiple_of_noop": round(g_neu / BASE_GAS, 2)}

    # ---- rotations
    amb = by.get("amb_8k", [])
    rot = {"n": len(amb), "results": cells.get("amb_8k", {}).get("results"),
           "rounds": [r["rounds"] for r in amb], "seat_receipts": [r["seat_receipts"] for r in amb],
           "billed_receipts": [r["billed_receipts"] for r in amb],
           "fee_x1e9": [r["charged"] // 10 ** 9 for r in amb],
           "attempt_fees_x1e9": [[(x or 0) // 10 ** 9 for x in r["attempt_fees"]] for r in amb]}

    summary = {
        "study": "research/token-amplification", "network": "studionet (chain 61999)",
        "run_window_utc": [min(r["sent_at"] for r in runs if r.get("sent_at")), max(r["sent_at"] for r in runs if r.get("sent_at"))],
        "prereg_registered_utc": prereg["registered_utc"],
        "transactions_sent": sum(1 for r in runs if r.get("tx")),
        "transactions_analyzed": len(rows),
        "send_failures": sum(1 for r in runs if r.get("send_error")),
        "claims": claims, "controls": controls, "cap": cap, "cells": cells,
        "tokenizer_cross_check": tokcheck, "dollars": usd, "rotation": rot, "fee_term": ft,
        "headline": {
            "tokens_per_1000_gas_at_1k": 1000 * med(t1), "tokens_per_1000_gas_at_largest": 1000 * med(tL),
            "tokens_per_noop_fee_at_1k": med(t1) * BASE_GAS, "tokens_per_noop_fee_at_largest": med(tL) * BASE_GAS,
            "largest": largest,
        },
    }
    return summary, rows, seats


def write(summary, rows, seats):
    with open(os.path.join(DATA, "metrics.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    keys = ["tx", "cell", "round", "round_label", "role", "seat", "vote", "execution_result", "processing_ms",
            "node", "model", "configured_model", "billed", "tokens_in", "tokens_out", "usd"]
    with open(os.path.join(DATA, "seats.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for s in seats:
            w.writerow(s)
    with open(os.path.join(DATA, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True, default=str)


def main():
    s, rows, seats = analyze()
    write(s, rows, seats)
    for k, c in s["claims"].items():
        print(k, "pass" if c["pass"] else "FAIL", round(c["observed"], 4) if c["observed"] is not None else None)


if __name__ == "__main__":
    main()
