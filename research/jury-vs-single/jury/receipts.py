"""Pure receipt parsing: trimmed transaction -> per-seat answers with model labels.

No network and no genlayer-py needed, so the analysis and the tests run anywhere."""
import base64
import re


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


def _uleb(b, i=0):
    out = shift = 0
    while True:
        x = b[i]
        out |= (x & 0x7F) << shift
        i += 1
        if not x & 0x80:
            return out, i
        shift += 7


def decode_result(b64):
    """Receipt result bytes: first byte 0 = return (GenVM calldata follows), 1 = user error,
    2 = VM error (studionet writes b'\\x02idle' for a seat that never ran). Only the calldata
    string type is decoded, because judge() returns a string."""
    if not isinstance(b64, str) or not b64:
        return {"status": "none"}
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return {"status": "undecodable"}
    if not raw or raw[:1] not in (b"\x00", b"\x01", b"\x02"):
        return {"status": "other", "text": raw[:200].decode("utf-8", "replace")}
    tag, body = raw[0], raw[1:]
    if tag == 0:
        try:
            v, j = _uleb(body)
            if v & 7 == 4:                                   # calldata string: (len << 3) | 4
                return {"status": "return", "value": body[j:j + (v >> 3)].decode("utf-8")}
        except Exception:
            pass
        return {"status": "return", "undecoded": "0x" + body[:40].hex()}
    return {"status": "user_error" if tag == 1 else "vm_error", "text": body.decode("utf-8", "replace")[:300]}


def family_of(label):
    """Model label -> family, as in research/ai-monoculture (chains.family_of), plus dropping a
    four-digit date suffix and an '-it' suffix so one model is not split by its release tag:
    'policy:prd-deepseek-v4.1-flash-1017' -> 'deepseek-v4.1-flash'."""
    if not label:
        return None
    s = label.split("/", 1)[1] if "/" in label else label
    for prefix in ("policy:prd-", "policy:dev-"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    s = re.sub(r"-\d{4}$", "", s)
    s = re.sub(r"-it$", "", s)
    return s


def configured_model(rec):
    nc = rec.get("node_config") or {}
    return nc.get("model") or (nc.get("primary_model") or {}).get("model")


def billed_models(rec):
    """Models that actually consumed tokens for this seat: keys 'node-<addr>/<model>'."""
    toks = (((rec.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
    out = []
    for k in toks:
        m = k.split("/", 1)[1] if "/" in k else k
        if m not in out:
            out.append(m)
    return out


def slim_seat(r):
    nc = r.get("node_config") or {}
    return {"mode": r.get("mode"), "vote": r.get("vote"),
            "address": nc.get("address"),
            "configured_model": configured_model(r), "billed_models": billed_models(r),
            "execution_result": r.get("execution_result"), "processing_time_ms": r.get("processing_time"),
            "result": decode_result(r.get("result")) if isinstance(r.get("result"), str) else {"status": "none"}}


def slim(d):
    """Trimmed copy of a finalized transaction: everything the analysis reads, nothing else."""
    ch = d.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        mon = r.get("monitoring") or {}
        rounds.append({
            "consensus_round": r.get("consensus_round"),
            "monitoring": {k: v for k, v in mon.items() if "." not in k},
            "leader": [slim_seat(x) for x in (r.get("leader_result") or [])],
            "validators": [slim_seat(x) for x in (r.get("validator_results") or [])],
        })
    keep = ("hash", "from_address", "to_address", "result_name", "txExecutionResultName", "created_at",
            "lifecycle", "appealed", "rotation_count", "num_of_initial_validators", "fees",
            "leader_only", "execution_mode")
    out = {k: jsonable(d.get(k)) for k in keep}
    out["current_monitoring"] = jsonable(ch.get("current_monitoring"))
    out["rounds"] = jsonable(rounds)
    cd = d.get("consensus_data") or {}
    lr = cd.get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    if isinstance(lr, dict):
        res = lr.get("result")
        out["final_leader"] = {"configured_model": configured_model(lr), "billed_models": billed_models(lr),
                               "result": decode_result(res) if isinstance(res, str) else
                               {"status": "raw", "value": jsonable(res)}}
    out["final_votes"] = jsonable(cd.get("votes"))
    return out


def answer_of_result(res):
    if (res or {}).get("status") == "return" and isinstance(res.get("value"), str):
        return res["value"]
    return None


def seat_model(seat):
    """The model that answered: the single billed model if there is exactly one, else the
    configured one (and the row records that it was ambiguous)."""
    b = seat.get("billed_models") or []
    if len(b) == 1:
        return b[0], "billed"
    return seat.get("configured_model"), ("configured" if not b else "configured_multi_billed")


def seats_of(run, t, item):
    """One row per seat per round. A leader's answer is its decoded return value. A validator's
    answer is inferred from its vote under strict_eq on a binary label: agree -> the leader's
    label; disagree -> the other label ('yes' <-> 'no'), flagged as inferred, because a
    disagreeing validator could in principle have produced 'invalid'. Idle and timeout seats
    have no answer."""
    rows = []
    for ri, rd in enumerate(t.get("rounds") or []):
        lead = (rd.get("leader") or [{}])[0] if rd.get("leader") else {}
        la = answer_of_result(lead.get("result")) if lead else None
        base = {"tx": t.get("hash") or run.get("tx"), "job": run["job"], "arm": run["arm"], "item": run["item"],
                "type": (item or {}).get("type"), "gold": (item or {}).get("gold"), "round": ri,
                "round_result": rd.get("consensus_round")}
        if lead:
            m, how = seat_model(lead)
            rows.append(dict(base, role="leader", address=lead.get("address"), vote="leader",
                             model=m, family=family_of(m), model_source=how,
                             configured_model=lead.get("configured_model"),
                             answer=la, inferred=False))
        for v in rd.get("validators") or []:
            vote = v.get("vote")
            ans, inf = None, False
            if la in ("yes", "no") and vote == "agree":
                ans, inf = la, False
            elif la in ("yes", "no") and vote == "disagree":
                ans, inf = ("no" if la == "yes" else "yes"), True
            elif la == "invalid" and vote == "agree":
                ans = "invalid"
            m, how = seat_model(v)
            rows.append(dict(base, role="validator", address=v.get("address"), vote=vote,
                             model=m, family=family_of(m), model_source=how,
                             configured_model=v.get("configured_model"), answer=ans, inferred=inf))
    return rows


def tx_row(run, t, item):
    rounds = t.get("rounds") or []
    fees = (t.get("fees") or {}).get("consumed") or {}
    mon0 = (rounds[0].get("monitoring") or {}) if rounds else {}
    last = (rounds[-1].get("monitoring") or {}) if rounds else {}
    start = mon0.get("PENDING")
    decided = last.get("ACCEPTED") or last.get("UNDETERMINED") or last.get("LEADER_TIMEOUT") \
        or last.get("VALIDATORS_TIMEOUT")
    # The accepted answer is the last round's leader output (the round that reached consensus);
    # consensus_data.leader_receipt holds the same output in a different encoding.
    lr = (rounds[-1].get("leader") or [{}])[0] if rounds and rounds[-1].get("leader") else {}
    final = answer_of_result(lr.get("result")) if lr else None
    outcome = (t.get("lifecycle") or {}).get("outcome")
    first_leader = answer_of_result(((rounds[0].get("leader") or [{}])[0]).get("result")) if rounds and rounds[0].get("leader") else None
    return {"tx": t.get("hash") or run.get("tx"), "job": run["job"], "arm": run["arm"], "item": run["item"],
            "type": (item or {}).get("type"), "gold": (item or {}).get("gold"),
            "result_name": t.get("result_name"), "outcome": outcome,
            "leader_only": t.get("leader_only"),
            "rounds": len(rounds),
            "first_round": rounds[0].get("consensus_round") if rounds else None,
            "first_leader_answer": first_leader,
            "final_answer": final if outcome == "accepted" else None,
            "final_leader_answer": final,
            "t_decided_s": round(decided - start, 2) if decided and start else None,
            "execution_consumed": int(fees["executionConsumed"]) if fees.get("executionConsumed") else None,
            "per_round_leader_timeunits": [int(x.get("leaderTimeunits", 0)) for x in fees.get("perRound") or []],
            "leader_timeunits": int(fees.get("leaderTimeunitsUsed") or 0),
            "validator_timeunits": int(fees.get("validatorTimeunitsUsed") or 0)}
