#!/usr/bin/env python3
"""Independent re-derivation of this study's numbers from the raw receipts.

Shares no code with tokamp/: its own JSON walk for token bills, its own fee arithmetic using the
constants each receipt carries in its policy_snapshot / locked_prices, NumPy / pandas for medians
and the atlas cross-subsidy. It then compares every recomputed value with data/summary.json.

    python verify.py               # writes data/verify_report.json, exit 1 on any FAIL
    python verify.py --show C3     # print the checks whose name contains "C3"
"""
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
BASE_GAS_FROM_EXEC_BENCHMARK = 314_512          # ../execution-benchmark, 132/132 receipts
BASE_BYTES = 1_032
checks = []


def check(name, ok, observed=None, expected=None):
    checks.append({"check": name, "result": "PASS" if ok else "FAIL", "observed": observed, "expected": expected})


def close(a, b, rel=1e-9):
    return a is not None and b is not None and abs(a - b) <= rel * max(1.0, abs(a), abs(b))


def walk_tokens(o, acc):
    """Every dict found under a key 'llm' -> 'tokens', anywhere in the object."""
    if isinstance(o, dict):
        llm = o.get("llm")
        if isinstance(llm, dict) and isinstance(llm.get("tokens"), dict):
            for v in llm["tokens"].values():
                acc.append((int(v.get("input", 0)), int(v.get("output", 0))))
        for k, v in o.items():
            if k != "llm":
                walk_tokens(v, acc)
    elif isinstance(o, list):
        for v in o:
            walk_tokens(v, acc)
    return acc


def main(argv):
    runs = [json.loads(l) for l in open(os.path.join(DATA, "runs.jsonl")) if l.strip()]
    raw = {}
    with gzip.open(os.path.join(DATA, "raw_transactions.jsonl.gz"), "rt") as f:
        for line in f:
            t = json.loads(line)
            raw[t["hash"].lower()] = t
    S = json.load(open(os.path.join(DATA, "summary.json")))
    pre = json.load(open(os.path.join(DATA, "prereg.json")))

    sent = [r for r in runs if r.get("tx")]
    check("transactions sent <= 40 (budget)", len(sent) <= 40, len(sent), "<= 40")
    check("every sent transaction has a raw FINALIZED receipt",
          all(raw.get(r["tx"].lower(), {}).get("status") == "FINALIZED" for r in sent), len(raw), len(sent))
    first_sent = min(r["sent_at"] for r in sent)
    check("pre-registration timestamp precedes the first transaction", pre["registered_utc"] < first_sent,
          pre["registered_utc"], "< " + first_sent)

    rows = []
    for r in sent:
        t = raw[r["tx"].lower()]
        fa = t["data"]["fee_accounting"]
        pol = fa["policy_snapshot"]
        price = int(fa["locked_prices"]["receiptGasPrice"])
        pr = fa["execution_fee_report"]["proposalReceipt"]
        rb, eq, gas = int(pr["receiptBytes"]), int(pr["eqBlocksOutputsLength"]), int(pr["estimatedGas"])
        ok_bytes = rb == int(pol["receipt_wrapper_bytes"]) + eq
        ok_gas = gas == BASE_GAS_FROM_EXEC_BENCHMARK + int(pol["calldata_gas_per_byte"]) * (rb - BASE_BYTES)
        ok_fee = int(pr["fee"]) == gas * price
        att = [int(a["receiptFee"]) for a in fa.get("historical_execution_attempts") or []]
        charged = int(fa["paid_fee_value"]) - int(fa["total_refunded"])
        resid = charged - sum(att)
        ok_att = all(a == int(pr["fee"]) for a in att) and 0 <= resid < 10 ** 6
        toks = walk_tokens(t.get("consensus_history"), [])
        rounds = len(t["consensus_history"]["consensus_results"])
        rows.append({"cell": r["cell"], "tx": t["hash"], "rb": rb, "gas": gas, "fee_ok": ok_bytes and ok_gas and ok_fee and ok_att,
                     "charged": charged, "attempts": len(att), "rounds": rounds,
                     "bill": sum(a + b for a, b in toks), "bill_in": [a for a, _ in toks], "receipts_billed": len(toks),
                     "result": t.get("result_name")})
    df = pd.DataFrame(rows)
    df["gas_charged"] = df.charged / 250_000_000
    df["tpg"] = df.bill / df.gas_charged

    # C1
    k = int(df.fee_ok.sum())
    check("C1 fee follows the receipt-bytes formula (share)", close(k / len(df), S["claims"]["C1"]["observed"]), k / len(df),
          S["claims"]["C1"]["observed"])
    check("C1 attempts == rounds in every transaction", bool((df.attempts == df.rounds).all()))
    m = lambda c, col: float(np.median(df[df.cell == c][col]))
    largest = S["claims"]["C2"]["largest"]
    c2 = m(largest, "bill") / m("clear_1k", "bill")
    check("C2 bill ratio largest / 1k", close(c2, S["claims"]["C2"]["observed"]), c2, S["claims"]["C2"]["observed"])
    check("C2 verdict (>= 20)", (c2 >= 20) == S["claims"]["C2"]["pass"], c2 >= 20, S["claims"]["C2"]["pass"])
    c3 = m(largest, "tpg") / m("clear_1k", "tpg")
    check("C3 tokens per gas ratio largest / 1k", close(c3, S["claims"]["C3"]["observed"]), c3, S["claims"]["C3"]["observed"])
    check("C3 verdict (>= 100)", (c3 >= 100) == S["claims"]["C3"]["pass"], c3 >= 100, S["claims"]["C3"]["pass"])
    c4 = m("amb_8k", "bill") / m("clear_8k", "bill")
    check("C4 bill ratio amb_8k / clear_8k", close(c4, S["claims"]["C4"]["observed"]), c4, S["claims"]["C4"]["observed"])
    check("C4 verdict (>= 3)", (c4 >= 3) == S["claims"]["C4"]["pass"], c4 >= 3, S["claims"]["C4"]["pass"])
    f4 = m("amb_8k", "charged") / m("clear_8k", "charged")
    check("C4 fee ratio amb_8k / clear_8k", close(f4, S["claims"]["C4"]["fee_ratio"], 1e-6), f4, S["claims"]["C4"]["fee_ratio"])

    # controls
    det = df[df.cell.str.startswith("det_")]
    base = df[df.cell == "base"]
    check("control: deterministic cells have no token bill", int(det.bill.sum()) == 0 and int(det.receipts_billed.sum()) == 0,
          int(det.bill.sum()), 0)
    check("control: deterministic fee == noop fee (gas)", set(det.gas) == set(base.gas) and len(set(base.gas)) == 1,
          sorted(set(det.gas)), sorted(set(base.gas)))
    llm = df[df.cell.isin(["clear_1k", "clear_8k", "clear_32k", "clear_100k"])]
    check("fixed output: one receipt size across every LLM size cell", llm.rb.nunique() == 1, sorted(set(llm.rb)))
    check("fixed output: one gas value across every LLM size cell", llm.gas.nunique() == 1, sorted(set(llm.gas)))
    for c in S["cells"]:
        check(f"cell {c}: median bill", close(m(c, "bill"), S["cells"][c]["bill_median"]), m(c, "bill"), S["cells"][c]["bill_median"])

    # tokenizer cross-check, from the counts registered before any transaction
    po = pre["prompt_tokens_offline"]
    for tk in ("o200k", "cl100k"):
        ratios = [x / po[r.cell][tk] for r in df.itertuples() if r.cell in po for x in r.bill_in]
        share = float(np.mean([(0.7 <= x <= 1.3) for x in ratios]))
        check(f"tokenizer cross-check {tk}: share within +-30%", close(share, S["tokenizer_cross_check"][tk]["share"]),
              share, S["tokenizer_cross_check"][tk]["share"])

    # atlas cross-subsidy of the flat fee (pandas, own selection code)
    adir = os.path.join(HERE, "..", "receipts-atlas", "data")
    seats = pd.read_csv(os.path.join(adir, "atlas_seats.csv.gz"), usecols=["hash", "tokens_in", "tokens_out"])
    seats = seats[seats.tokens_in.notna() | seats.tokens_out.notna()].fillna(0)
    per = seats.assign(tok=seats.tokens_in + seats.tokens_out, call=(seats.tokens_in + seats.tokens_out) > 0)
    per = per.groupby("hash").agg(tok=("tok", "sum"), calls=("call", "sum")).reset_index()
    tx = pd.read_csv(os.path.join(adir, "atlas_tx.csv.gz"), usecols=["hash", "n_rounds", "result_name"])
    v = per.merge(tx, on="hash")
    v = v[(v.calls > 0) & v.n_rounds.notna() & v.result_name.isin(["MAJORITY_AGREE", "MAJORITY_DISAGREE"])]
    check("atlas: token-billed verdicts", len(v) == S["fee_term"]["verdicts"], len(v), S["fee_term"]["verdicts"])
    fee = v.n_rounds * BASE_GAS_FROM_EXEC_BENCHMARK
    cs = 0.5 * float(np.abs(fee / fee.sum() - v.tok / v.tok.sum()).sum())
    check("atlas: cross-subsidy of the flat fee", close(cs, S["fee_term"]["schedules"]["current"]["cs_tokens"], 1e-3),
          round(cs, 4), S["fee_term"]["schedules"]["current"]["cs_tokens"])
    a = 0.5
    pr_ = (1 - a) * fee.sum() / v.n_rounds.sum()
    pt_ = a * fee.sum() / v.tok.sum()
    fee2 = v.n_rounds * pr_ + v.tok * pt_
    cs2 = 0.5 * float(np.abs(fee2 / fee2.sum() - v.tok / v.tok.sum()).sum())
    check("atlas: cross-subsidy, revenue-neutral 50% token term",
          close(cs2, S["fee_term"]["schedules"]["neutral_alpha_0.5"]["cs_tokens"], 1e-3),
          round(cs2, 4), S["fee_term"]["schedules"]["neutral_alpha_0.5"]["cs_tokens"])

    fails = [c for c in checks if c["result"] == "FAIL"]
    with open(os.path.join(DATA, "verify_report.json"), "w") as f:
        json.dump({"checks": checks, "passed": len(checks) - len(fails), "total": len(checks)}, f, indent=1, default=str)
    if "--show" in argv:
        key = argv[argv.index("--show") + 1].lower()
        for c in checks:
            if key in c["check"].lower():
                print(json.dumps(c, default=str))
    print(f"verify: {len(checks) - len(fails)} of {len(checks)} checks PASS")
    for c in fails:
        print("FAIL", c["check"], c["observed"], c["expected"])
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
