"""Turn a studionet transaction into the numbers preflight reports.

`slim()` and `decode_result()` are adapted from the benchmark's collector
(research/equivalence-benchmark/scripts/collect.py), so a preflight run and the benchmark
measure the same things the same way:

* round-1 agreement: round 0's `consensus_round` is "Accepted"
* final status: `lifecycle.outcome` (accepted / undetermined / ...)
* rounds: entries in `consensus_history.consensus_results`
* decided: round 0's PENDING timestamp to the ACCEPTED/UNDETERMINED timestamp of the last round
  (the node's own monitoring timestamps, not the client's clock)
* fee: `fees.consumed.executionConsumed`, in the base units studionet reports

Standard library only, except that decoding a raw calldata result needs genlayer-py; data
already slimmed (as in the benchmark's data/tx/) needs nothing.
"""
import base64
import json
import re

THINK = re.compile(r"</?think>", re.I)


def jsonable(v):
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def decode_result(b64):
    """Receipt result: first byte 0 = return (calldata follows), 1 = user error, 2 = VM error."""
    if not isinstance(b64, str) or not b64:
        return {"status": "none"}
    try:
        raw = base64.b64decode(b64)
    except ValueError:
        return {"status": "undecodable"}
    if raw == b"idle" or raw[:1] not in (b"\x00", b"\x01", b"\x02"):
        return {"status": "other", "text": raw[:200].decode("utf-8", "replace")}
    tag, body = raw[0], raw[1:]
    if tag == 0:
        try:
            from genlayer_py.abi.calldata.decoder import decode
            return {"status": "return", "value": jsonable(decode(body))}
        except Exception as e:                         # noqa: BLE001 - any decoder failure
            return {"status": "return", "undecoded": str(e)[:80]}
    return {"status": "user_error" if tag == 1 else "vm_error",
            "text": body.decode("utf-8", "replace")[:300]}


def model_of(rec):
    nc = rec.get("node_config") or {}
    return nc.get("model") or (nc.get("primary_model") or {}).get("model")


def short_model(name):
    """'policy:prd-gemini-3.5-flash-lite' and 'google/gemini-3.5-flash-lite' -> one name."""
    s = str(name or "unknown")
    s = s.split(":", 1)[1] if s.startswith("policy:") else s
    s = s[4:] if s.startswith("prd-") else s
    return s.rsplit("/", 1)[-1]


def _slim_receipt(r):
    return {"mode": r.get("mode"), "vote": r.get("vote"), "model": model_of(r),
            "execution_result": r.get("execution_result"),
            "processing_time_ms": r.get("processing_time"),
            "nondet_disagree": r.get("nondet_disagree"), "result": decode_result(r.get("result"))}


def slim(d):
    """Keep what the report needs from a raw `gen_getTransactionByHash` answer."""
    ch = d.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        mon = r.get("monitoring") or {}
        rounds.append({
            "consensus_round": r.get("consensus_round"),
            "monitoring": {k: v for k, v in mon.items() if "." not in k},
            "leader": [_slim_receipt(x) for x in (r.get("leader_result") or [])],
            "validators": [_slim_receipt(x) for x in (r.get("validator_results") or [])],
        })
    keep = ("hash", "to_address", "result_name", "lifecycle", "fees", "rotation_count",
            "num_of_initial_validators")
    out = {k: jsonable(d.get(k)) for k in keep}
    out["current_monitoring"] = jsonable(ch.get("current_monitoring"))
    out["rounds"] = jsonable(rounds)
    return out


def _leader_output(rnd):
    lead = rnd.get("leader") or []
    return lead[0].get("result") if lead else None


def tx_metrics(t):
    """One transaction (slimmed) -> the per-run numbers."""
    rounds = t.get("rounds") or []
    r0 = rounds[0] if rounds else {}
    start = (r0.get("monitoring") or {}).get("PENDING")
    last = (rounds[-1].get("monitoring") or {}) if rounds else {}
    decided = (last.get("ACCEPTED") or last.get("UNDETERMINED") or last.get("LEADER_TIMEOUT")
               or last.get("VALIDATORS_TIMEOUT"))
    fin = (t.get("current_monitoring") or {}).get("FINALIZED")
    fees = (t.get("fees") or {}).get("consumed") or {}
    seats = {"agree": 0, "disagree": 0, "idle": 0, "timeout": 0, "other": 0}
    seats0 = dict(seats)
    models = {}
    outputs = []
    validator_outputs = []
    for i, rnd in enumerate(rounds):
        lo = _leader_output(rnd)
        lead = (rnd.get("leader") or [{}])[0]
        outputs.append({"round": i, "model": short_model(lead.get("model")), "output": lo,
                        "consensus": rnd.get("consensus_round")})
        for v in rnd.get("validators") or []:
            vote = str(v.get("vote") or "other").lower()
            vote = vote if vote in seats else "other"
            seats[vote] += 1
            if i == 0:
                seats0[vote] += 1
            m = models.setdefault(short_model(v.get("model")), dict.fromkeys(seats, 0))
            m[vote] += 1
            res = v.get("result") or {}
            if vote == "disagree" and res.get("status") == "return":
                validator_outputs.append(res.get("value"))
    final = outputs[-1]["output"] if outputs else None
    outcome = (t.get("lifecycle") or {}).get("outcome")
    final_value = final.get("value") if isinstance(final, dict) else None
    return {
        "tx": t.get("hash"),
        "outcome": outcome,
        "result_name": t.get("result_name"),
        "round1_agreed": r0.get("consensus_round") == "Accepted",
        "rounds": len(rounds),
        "seats": seats,
        "seats_round1": seats0,
        "models": models,
        "leader_outputs": outputs,
        "final_output": final,
        "disagreeing_validator_outputs": validator_outputs,
        "malformed": outcome == "accepted" and _malformed(final_value),
        "rolled_back": isinstance(final, dict) and final.get("status") in ("user_error", "vm_error"),
        "t_decided_s": round(decided - start, 2) if decided and start else None,
        "t_finalized_s": round(fin - start, 2) if fin and start else None,
        "fee": int(fees["executionConsumed"]) if fees.get("executionConsumed") else None,
    }


def _malformed(value):
    """An accepted output that a contract would struggle to use: empty text or leaked model
    reasoning (the failure the benchmark saw an LLM judge accept)."""
    if isinstance(value, str):
        return not value.strip() or bool(THINK.search(value))
    if isinstance(value, dict):
        return any(isinstance(v, str) and THINK.search(v) for v in value.values())
    return False


def unwrap_harness(m):
    """A harness returns the agreed value as a JSON string; decode it back in place so reports
    show the function's own value ("Positive", not "\"Positive\"")."""
    def dec(v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except ValueError:
                return v
        return v

    for o in m["leader_outputs"]:
        out = o["output"]
        if isinstance(out, dict) and out.get("status") == "return":
            out["value"] = dec(out.get("value"))
    m["disagreeing_validator_outputs"] = [dec(v) for v in m["disagreeing_validator_outputs"]]
    final = m["final_output"]
    if isinstance(final, dict) and final.get("status") == "return" \
            and not (m["leader_outputs"] and final is m["leader_outputs"][-1]["output"]):
        final["value"] = dec(final.get("value"))
    return m

