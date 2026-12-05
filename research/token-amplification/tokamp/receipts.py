"""Turn one raw studionet transaction (as eth_getTransactionByHash returned it) into seat rows and one tx row.

Fee parsing follows ../execution-benchmark/scripts/receipts.py (`fee_fields`: charged =
primary_fee_spent + message_fee_consumed; proposalReceipt for estimatedGas / receiptBytes /
eqBlocksOutputsLength; historical_execution_attempts per attempt). Token bills are read from each
seat receipt's execution_stats.llm.tokens (keys "node-<address>/<model>"), as in
../receipts-atlas/atlas/decode.py. Copied rather than imported so this folder runs on its own.
No network access here.
"""

GAS_PRICE = 250_000_000
BASE_GAS = 314_512
BASE_BYTES = 1_032
GAS_PER_BYTE = 16


def I(x):
    return int(x) if x not in (None, "") else None


def formula_gas(receipt_bytes):
    return BASE_GAS + GAS_PER_BYTE * (int(receipt_bytes) - BASE_BYTES)


def model_family(model_key):
    """'policy:prd-gpt-6.1-sol' / 'openai/gpt-6.1-sol' -> 'gpt-6.1-sol'; gemma ids carry '-it' in price lists."""
    m = str(model_key or "").split("/")[-1]
    m = m.replace("policy:prd-", "").replace("policy:", "")
    return m


def seat_rows(t):
    """One row per seat receipt: every leader_result entry and every validator_result, every round."""
    out = []
    ch = t.get("consensus_history") or {}
    for ri, r in enumerate(ch.get("consensus_results") or []):
        for role, key in (("leader", "leader_result"), ("validator", "validator_results")):
            for si, x in enumerate(r.get(key) or []):
                es = x.get("execution_stats") or {}
                toks = ((es.get("llm") or {}).get("tokens")) or {}
                tin = tout = 0
                node = model = None
                for k, v in toks.items():
                    tin += int(v.get("input") or 0)
                    tout += int(v.get("output") or 0)
                    node, _, model = k.partition("/")
                    node = node.replace("node-", "")
                out.append({
                    "round": ri, "round_label": r.get("consensus_round"), "role": role,
                    "seat": si if role == "validator" else ("leader_run" if si == 0 else "leader_check"),
                    "vote": x.get("vote"), "execution_result": x.get("execution_result"),
                    "processing_ms": x.get("processing_time"),
                    "node": node, "model": model_family(model) if model else None,
                    "configured_model": ((x.get("node_config") or {}).get("primary_model") or {}).get("model"),
                    "tokens_in": tin, "tokens_out": tout, "billed": bool(toks),
                })
    return out


def fee_fields(t):
    fa = ((t.get("data") or {}).get("fee_accounting")) or {}
    rep = fa.get("execution_fee_report") or {}
    pr = rep.get("proposalReceipt") or {}
    primary = I(fa.get("primary_fee_spent"))
    msg = I(fa.get("message_fee_consumed") or 0) or 0
    attempts = fa.get("historical_execution_attempts") or []
    settle = fa.get("settlement_rounds") or []
    return {
        "charged": (primary or 0) + msg if primary is not None else None,
        "paid_minus_refunded": (I(fa.get("paid_fee_value")) - I(fa.get("total_refunded")))
        if fa.get("paid_fee_value") is not None and fa.get("total_refunded") is not None else None,
        "proposal_fee": I(pr.get("fee")),
        "estimated_gas": I(pr.get("estimatedGas")),
        "receipt_bytes": I(pr.get("receiptBytes")),
        "eq_outputs_length": I(pr.get("eqBlocksOutputsLength")),
        "attempt_fees": [I(a.get("receiptFee")) for a in attempts],
        "attempt_receipt_bytes": [I((a.get("proposalReceipt") or {}).get("receiptBytes") or a.get("receiptBytes"))
                                  for a in attempts],
        "time_units": sum(int(r.get("timeUnitAmount", 0)) for r in settle),
        "settlement_rounds": len(settle),
        "rotations_in_settlement": [r.get("rotations") for r in settle],
    }


def tx_row(run, t):
    seats = seat_rows(t)
    rounds = (t.get("consensus_history") or {}).get("consensus_results") or []
    billed = [s for s in seats if s["billed"]]
    dedup = {}
    for s in billed:                                   # one bill per (round, node): conservative variant
        k = (s["round"], s["node"])
        dedup[k] = max(dedup.get(k, 0), s["tokens_in"] + s["tokens_out"])
    row = {
        "job": run["job"], "cell": run["cell"], "rep": run.get("rep"), "method": run.get("method"),
        "tx": t.get("hash"), "status": t.get("status"), "result_name": t.get("result_name"),
        "exec_result": t.get("txExecutionResultName"), "rotation_count": t.get("rotation_count"),
        "rounds": len(rounds), "round_labels": [r.get("consensus_round") for r in rounds],
        "seat_receipts": len(seats), "billed_receipts": len(billed),
        "idle": sum(1 for s in seats if s["vote"] == "idle"),
        "timeouts": sum(1 for s in seats if s["vote"] == "timeout"),
        "errors": sum(1 for s in seats if s["execution_result"] not in ("SUCCESS", None) and s["vote"] != "idle"),
        "bill_in": sum(s["tokens_in"] for s in billed), "bill_out": sum(s["tokens_out"] for s in billed),
        "bill_dedup": sum(dedup.values()), "billed_nodes_rounds": len(dedup),
        "decided_wall_s": run.get("decided_wall_s"),
    }
    row["bill"] = row["bill_in"] + row["bill_out"]
    row.update(fee_fields(t))
    return row, seats
