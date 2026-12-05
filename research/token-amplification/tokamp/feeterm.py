"""A token-aware fee term and the cross-subsidy it removes, computed on receipts-atlas's token-billed verdicts.

Inputs (read only): ../receipts-atlas/data/atlas_tx.csv.gz and atlas_seats.csv.gz (studionet,
2026-12-04). A verdict is a transaction decided MAJORITY_AGREE or MAJORITY_DISAGREE with a known
round count and at least one seat token bill, the same selection as receipts-atlas's
`tokens_per_verdict` (434 transactions).

Current fee (studionet policy): one receipt per round, gas_r = 314,512 + 16 x (receiptBytes - 1,032).
The atlas does not keep receipt bytes, so each round is charged the noop receipt (314,512 gas);
the agreed-output term this leaves out is under 0.2% of a round for small outputs
(../execution-benchmark) and identical in both arms of every comparison below.

Cross-subsidy (CS) of a fee schedule f against a cost c over n verdicts:
    CS = 0.5 x sum_i | f_i / F - c_i / C |
the share of all fees that would have to move between verdicts for each verdict's share of fees
to equal its share of cost. 0 = fees track cost exactly; cost here = billed LLM tokens (and, as a
second way, list-price dollars of those tokens).
"""
import csv
import gzip
import math
import os
import random

from tokamp.receipts import BASE_GAS

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ATLAS = os.path.join(HERE, "..", "receipts-atlas", "data")
DECIDED = ("MAJORITY_AGREE", "MAJORITY_DISAGREE")
PRICE_ALIAS = {"gemma-4-31b": "gemma-4-31b-it"}


def num(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def _rows(name):
    with gzip.open(os.path.join(ATLAS, name), "rt") as f:
        yield from csv.DictReader(f)


def verdicts(prices):
    """-> list of {hash, rounds, tokens, dollars, priced_share} for the atlas's token-billed verdicts."""
    tok = {}
    for s in _rows("atlas_seats.csv.gz"):
        ti, to = num(s["tokens_in"]), num(s["tokens_out"])
        if ti is None and to is None:
            continue
        d = tok.setdefault(s["hash"], {"tin": 0, "tout": 0, "calls": 0, "usd": 0.0, "unpriced": 0})
        ti, to = int(ti or 0), int(to or 0)
        d["tin"] += ti
        d["tout"] += to
        d["calls"] += 1 if ti + to > 0 else 0
        fam = PRICE_ALIAS.get(s["billed_family"], s["billed_family"])
        p = prices.get(fam)
        if p:
            d["usd"] += ti * p["in"] / 1e6 + to * p["out"] / 1e6
        elif ti + to:
            d["unpriced"] += 1
    out = []
    for t in _rows("atlas_tx.csv.gz"):
        d = tok.get(t["hash"])
        nr = num(t["n_rounds"])
        if d and d["calls"] and nr and t["result_name"] in DECIDED:
            out.append({"hash": t["hash"], "rounds": int(nr), "tokens": d["tin"] + d["tout"],
                        "tokens_in": d["tin"], "usd": d["usd"], "unpriced_seats": d["unpriced"]})
    return out


def cross_subsidy(fees, costs):
    F, C = sum(fees), sum(costs)
    return 0.5 * sum(abs(f / F - c / C) for f, c in zip(fees, costs))


def current_fees(v):
    return [r["rounds"] * BASE_GAS for r in v]


def token_term_fees(v, g_per_token):
    """Proposed: the current per-round receipt plus g gas for every billed token (input + output)."""
    return [r["rounds"] * BASE_GAS + g_per_token * r["tokens"] for r in v]


def revenue_neutral(v, alpha):
    """Same total fee as today, alpha of it collected per token and (1 - alpha) per round receipt."""
    F = sum(current_fees(v))
    T = sum(r["tokens"] for r in v)
    R = sum(r["rounds"] for r in v)
    per_round = (1 - alpha) * F / R
    per_token = alpha * F / T
    return [r["rounds"] * per_round + r["tokens"] * per_token for r in v], per_round, per_token


def bootstrap_cs(v, fee_fn, cost_key, n=2000, seed=20261205):
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        s = [v[rng.randrange(len(v))] for _ in v]
        vals.append(cross_subsidy(fee_fn(s), [r[cost_key] for r in s]))
    vals.sort()
    return [vals[int(0.025 * n)], vals[int(0.975 * n) - 1]]


def analyze(prices, receipt_parity_gas_per_token):
    v = verdicts(prices)
    toks = sorted(r["tokens"] for r in v)
    half = toks[len(toks) // 2]
    cur = current_fees(v)
    res = {"verdicts": len(v), "tokens_total": sum(toks), "rounds_total": sum(r["rounds"] for r in v),
           "unpriced_seats": sum(r["unpriced_seats"] for r in v)}
    # who pays for whom today
    by = sorted(v, key=lambda r: r["tokens"])
    k10 = max(1, len(by) // 10)
    top, bottom = by[-k10:], by[: len(by) // 2]
    F, T = sum(cur), sum(toks)
    res["top_decile_token_share"] = round(sum(r["tokens"] for r in top) / T, 4)
    res["top_decile_fee_share"] = round(sum(r["rounds"] * BASE_GAS for r in top) / F, 4)
    res["bottom_half_token_share"] = round(sum(r["tokens"] for r in bottom) / T, 4)
    res["bottom_half_fee_share"] = round(sum(r["rounds"] * BASE_GAS for r in bottom) / F, 4)
    res["max_over_min_tokens"] = round(toks[-1] / max(1, toks[0]), 1)
    res["max_over_min_fee"] = round(max(cur) / min(cur), 1)
    sched = {}
    sched["current"] = {"fees": cur, "desc": "one noop receipt per round (studionet today)"}
    for a in (0.5, 0.9):
        f, pr, pt = revenue_neutral(v, a)
        sched[f"neutral_alpha_{a}"] = {"fees": f, "desc": f"revenue-neutral, {int(a*100)}% per token",
                                       "gas_per_round": round(pr), "gas_per_token": round(pt, 2)}
    sched["receipt_parity"] = {"fees": token_term_fees(v, receipt_parity_gas_per_token),
                               "desc": "today's receipt plus prompt bytes priced like receipt bytes",
                               "gas_per_round": BASE_GAS, "gas_per_token": receipt_parity_gas_per_token}
    out = {}
    for name, s in sched.items():
        fees = s["fees"]
        alpha = None
        if name.startswith("neutral_alpha_"):
            alpha = float(name.split("_")[-1])
        if name == "current":
            fn = current_fees
        elif alpha is not None:
            fn = (lambda a: (lambda s_: revenue_neutral(s_, a)[0]))(alpha)
        else:
            fn = (lambda g: (lambda s_: token_term_fees(s_, g)))(receipt_parity_gas_per_token)
        out[name] = {k: s[k] for k in s if k != "fees"}
        out[name]["cs_tokens"] = round(cross_subsidy(fees, [r["tokens"] for r in v]), 4)
        out[name]["cs_tokens_ci95"] = [round(x, 4) for x in bootstrap_cs(v, fn, "tokens")]
        out[name]["cs_dollars"] = round(cross_subsidy(fees, [r["usd"] for r in v]), 4)
        out[name]["total_fee_vs_current"] = round(sum(fees) / F, 3)
        out[name]["max_over_min_fee"] = round(max(fees) / min(fees), 1)
    res["schedules"] = out
    res["median_tokens"] = half
    return res
