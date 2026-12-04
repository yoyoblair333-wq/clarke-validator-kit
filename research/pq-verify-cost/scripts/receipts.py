"""Read a finalized studionet transaction: trim it for storage and turn it into one metrics row.

Copied from ../execution-benchmark/scripts/receipts.py (4 Dec 2026) so this folder runs on its
own; additions: each seat's node address (`node`), the leader's full return value (`result_b64`, a few bytes) and `returned`,
its decoded boolean/int, so the success rate can be read from the receipts themselves.

The fee parsing follows ../fee-estimate-accuracy/scripts/analyze.py (`row_for`: charged =
primary_fee_spent + message_fee_consumed, which equals paid_fee_value - total_refunded; buckets
from execution_fee_report.chargeableExecution; per-attempt fees from
historical_execution_attempts). The consensus/timing parsing follows
../equivalence-benchmark/scripts/collect.py (`slim`, `metrics`: node monitoring timestamps,
PENDING of round 0 to the decision of the last round). Both are copied rather than imported so
this folder runs on its own; the field names are studionet's as of 4 Dec 2026.

No network access here except `rpc`.
"""
import json
import statistics
import time

RPC = "https://studio.genlayer.com/api"
UA = "glkit-research/1.0 (pq-verify-cost)"
DECISIONS = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")


def rpc(method, params, tries=8):
    import requests
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              headers={"User-Agent": UA}, timeout=120)
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:
            if i == tries - 1:
                raise
            slow = "32029" in str(e) or "429" in str(e)
            time.sleep((30 if slow else 5) + 3 * i)


def I(x):
    return int(x) if x not in (None, "") else None


# ------------------------------------------------------------------ trimming

def _slim_receipt(r):
    gr = r.get("genvm_result") or {}
    return {
        "mode": r.get("mode"), "vote": r.get("vote"), "execution_result": r.get("execution_result"),
        "processing_time_ms": r.get("processing_time"), "gas_used": r.get("gas_used"),
        "nondet_disagree": r.get("nondet_disagree"),
        "model": ((r.get("node_config") or {}).get("primary_model") or {}).get("model"),
        "node": (r.get("node_config") or {}).get("address"),
        "execution_stats": r.get("execution_stats"),
        "eq_outputs_n": len(r.get("eq_outputs") or {}),
        "eq_outputs_chars": sum(len(str(v)) for v in (r.get("eq_outputs") or {}).values()),
        "data_fees_consumed": gr.get("data_fees_consumed"),
        "error_description": gr.get("error_description"),
        "result_head": str(r.get("result"))[:200],
        "result_b64": r.get("result") if isinstance(r.get("result"), str) and len(r.get("result")) <= 64 else None,
        "calldata_chars": len(str(r.get("calldata") or "")),
    }


def trim(t):
    """Everything the analysis reads, without calldata, contract code/state or signed rollups."""
    ch = t.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        rounds.append({
            "consensus_round": r.get("consensus_round"),
            "monitoring": r.get("monitoring"),
            "status_changes": r.get("status_changes"),
            "leader": [_slim_receipt(x) for x in (r.get("leader_result") or [])],
            "validators": [_slim_receipt(x) for x in (r.get("validator_results") or [])],
        })
    data = t.get("data") or {}
    keep = ("hash", "type", "status", "result_name", "txExecutionResultName", "from_address", "to_address",
            "created_at", "appealed", "rotation_count", "num_of_initial_validators", "triggered_by",
            "triggered_transactions", "messages", "num_of_rounds")
    out = {k: t.get(k) for k in keep}
    out["tx_data_chars"] = len(str(t.get("tx_data") or ""))
    out["calldata_chars"] = len(str(data.get("calldata") or ""))
    out["contract_address"] = data.get("contract_address")
    out["fee_accounting"] = data.get("fee_accounting")
    out["current_monitoring"] = ch.get("current_monitoring")
    out["latest_decision"] = ch.get("latestDecision")
    out["rounds"] = rounds
    return out


# ------------------------------------------------------------------ metrics

def _span(mon, a, b):
    if mon and mon.get(a) is not None and mon.get(b) is not None:
        return round(float(mon[b]) - float(mon[a]), 3)
    return None


def _decided_at(mon):
    for k in DECISIONS:
        if mon.get(k) is not None:
            return float(mon[k])
    return None


def validator_run_times(mon):
    """Seconds each validator spent executing (RUN_START to RUN_END), from the monitoring keys."""
    out = []
    i = 0
    while f"COMMITTING.VALIDATOR_{i}.RUN_START" in (mon or {}):
        s = _span(mon, f"COMMITTING.VALIDATOR_{i}.RUN_START", f"COMMITTING.VALIDATOR_{i}.RUN_END")
        if s is not None:
            out.append(s)
        i += 1
    return out


def fee_fields(fa):
    fa = fa or {}
    rep = fa.get("execution_fee_report") or {}
    ch = rep.get("chargeableExecution") or {}
    pr = rep.get("proposalReceipt") or {}
    gb = rep.get("genvmBuckets") or {}
    mr = rep.get("messageReveal") or {}
    primary = I(fa.get("primary_fee_spent"))
    msg = I(fa.get("message_fee_consumed") or 0)
    attempts = fa.get("historical_execution_attempts") or []
    tu = sum(int(r.get("timeUnitAmount", 0)) for r in fa.get("settlement_rounds") or [])
    return {
        "charged": (primary or 0) + (msg or 0) if primary is not None else None,
        "primary_fee": primary,
        "message_fee": msg,
        "charged_check": (I(fa.get("paid_fee_value")) - I(fa.get("total_refunded")) == (primary or 0) + (msg or 0))
        if fa.get("paid_fee_value") is not None else None,
        "exec_consumed": I(fa.get("execution_fee_consumed")),
        "receipt_fee": I(ch.get("receipt")),
        "storage_fee": I(ch.get("storage")),
        "proposal_fee": I(pr.get("fee")),
        "estimated_gas": I(pr.get("estimatedGas")),
        "receipt_bytes": I(pr.get("receiptBytes")),
        "eq_outputs_length": I(pr.get("eqBlocksOutputsLength")),
        "message_reveal_fee": I(mr.get("fee")),
        "nondet_output_bytes": I(gb.get("nondeterministicOutputBytes")),
        "time_units": tu,
        "overlay": I(fa.get("time_unit_overlay_spent")),
        "attempt_fees": [int(a.get("receiptFee", 0)) for a in attempts],
        "settlement_rules": [r.get("rule") for r in fa.get("settlement_rounds") or []],
    }


def metrics(run, t):
    rounds = t.get("rounds") or []
    r0 = rounds[0] if rounds else {}
    mon0 = r0.get("monitoring") or {}
    last = rounds[-1].get("monitoring") if rounds else {}
    start = mon0.get("PENDING")
    dec = _decided_at(last or {})
    fin = (t.get("current_monitoring") or {}).get("FINALIZED")
    seats = idle = timeouts = agree = disagree = 0
    for r in rounds:
        # leader_result holds the leader's receipt and its own validation receipt: one seat
        seats += (1 if r.get("leader") else 0) + len(r.get("validators") or [])
        for v in r.get("validators") or []:
            vote = v.get("vote")
            idle += vote == "idle"
            timeouts += vote == "timeout"
            agree += vote == "agree"
            disagree += vote == "disagree"
    lead0 = (r0.get("leader") or [{}])[0]
    stats = lead0.get("execution_stats") or {}
    vrt = validator_run_times(mon0)
    row = {
        "job": run["job"], "cell": run["cell"], "rep": run.get("rep"), "lane": run.get("lane"),
        "method": run.get("method"), "tx": t.get("hash"), "sent_at": run.get("sent_at"),
        "arg_chars": run.get("arg_chars"), "code_bytes": run.get("code_bytes"),
        "status": t.get("status"), "result_name": t.get("result_name"),
        "exec_result": t.get("txExecutionResultName"),
        "first_round": r0.get("consensus_round"),
        "rounds": len(rounds),
        "accepted_first_round": r0.get("consensus_round") == "Accepted",
        "seats": seats, "idle_seats": idle, "timeout_seats": timeouts,
        "validator_seats": sum(len(r.get("validators") or []) for r in rounds), "agree": agree, "disagree": disagree,
        "t_decided_s": round(dec - float(start), 3) if dec and start else None,
        "t_finalized_s": round(float(fin) - float(start), 3) if fin and start else None,
        "t_propose_s": _span(mon0, "PROPOSING", "COMMITTING"),
        "t_commit_s": _span(mon0, "COMMITTING", "REVEALING"),
        "t_reveal_s": _span(mon0, "REVEALING", "ACCEPTED"),
        "t_leader_run_s": _span(mon0, "PROPOSING.LEADER.RUN_START", "PROPOSING.LEADER.RUN_END"),
        "t_validator_run_median_s": statistics.median(vrt) if vrt else None,
        "t_validator_run_max_s": max(vrt) if vrt else None,
        "leader_processing_ms": lead0.get("processing_time_ms"),
        "leader_gas_used": lead0.get("gas_used"),
        "host_calls": stats.get("call_counts") or {},
        "eq_outputs_n": lead0.get("eq_outputs_n"),
        "eq_outputs_chars": lead0.get("eq_outputs_chars"),
        "calldata_chars": t.get("calldata_chars"),
        "triggered": len(t.get("triggered_transactions") or []),
        "leader_model": lead0.get("model"),
    }
    row["returned"] = decode_return(lead0.get("result_b64"))
    row.update(fee_fields(t.get("fee_accounting")))
    return row


def decode_return(b64):
    """GenVM result: 1 status byte (0 = return) + GenLayer calldata. Calldata encodes
    false/true as the single bytes 0x08/0x10 and non-negative ints as ULEB128(v << 3 | 1)."""
    import base64
    if not b64:
        return None
    raw = base64.b64decode(b64)
    if len(raw) < 2 or raw[0] != 0:
        return None
    body = raw[1:]
    if body == b"\x08":
        return False
    if body == b"\x10":
        return True
    v = shift = 0
    for b in body:
        v |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            break
    return v >> 3 if (v & 7) == 1 else None
