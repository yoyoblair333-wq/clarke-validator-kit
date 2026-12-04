"""Receipt parsing for studionet transactions: no network, no genlayer-py.

slim()   trims a full eth_getTransactionByHash record to what the analysis reads.
rounds() turns a slim record into one row per consensus round: size, leader, votes, models.

Decoding and model attribution follow research/jury-vs-single/jury/receipts.py (same rules,
re-implemented here so this folder stands alone)."""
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
    """First byte 0 = return (GenVM calldata), 1 = user error, 2 = VM error. Strings only."""
    if not isinstance(b64, str) or not b64:
        return {"status": "none"}
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return {"status": "undecodable"}
    if not raw or raw[:1] not in (b"\x00", b"\x01", b"\x02"):
        return {"status": "other"}
    tag, body = raw[0], raw[1:]
    if tag == 0:
        try:
            v, j = _uleb(body)
            if v & 7 == 4:
                return {"status": "return", "value": body[j:j + (v >> 3)].decode("utf-8")}
        except Exception:
            pass
        return {"status": "return"}
    return {"status": "user_error" if tag == 1 else "vm_error", "text": body.decode("utf-8", "replace")[:120]}


def family_of(label):
    """'policy:prd-deepseek-v4.1-flash-1017' -> 'deepseek-v4.1-flash' (jury-vs-single rule)."""
    if not label:
        return None
    s = label.split("/", 1)[1] if "/" in label else label
    for prefix in ("policy:prd-", "policy:dev-"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    s = re.sub(r"-\d{4}$", "", s)
    s = re.sub(r"-it$", "", s)
    return s


def _seat(r):
    nc = r.get("node_config") or {}
    toks = (((r.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
    billed = []
    for k in toks:
        m = k.split("/", 1)[1] if "/" in k else k
        if m not in billed:
            billed.append(m)
    res = r.get("result")
    return {"mode": r.get("mode"), "vote": r.get("vote"), "address": nc.get("address"),
            "configured_model": nc.get("model") or (nc.get("primary_model") or {}).get("model"),
            "billed_models": billed, "execution_result": r.get("execution_result"),
            "processing_time_ms": r.get("processing_time"),
            "result": decode_result(res) if isinstance(res, str) else {"status": "none"}}


KEEP = ("hash", "status", "result_name", "txExecutionResultName", "created_at", "appealed",
        "appeal_failed", "appeal_undetermined", "appeal_leader_timeout", "appeal_validators_timeout",
        "rotation_count", "config_rotation_rounds", "num_of_initial_validators", "leader_only",
        "execution_mode", "timestamp_awaiting_finalization", "timestamp_appeal",
        "appeal_processing_time", "last_vote_timestamp", "created_timestamp", "to_address")


def slim(d):
    out = {k: jsonable(d.get(k)) for k in KEEP}
    rounds = []
    for r in ((d.get("consensus_history") or {}).get("consensus_results") or []):
        mon = r.get("monitoring") or {}
        lr = r.get("leader_result") or []
        lr = lr if isinstance(lr, list) else [lr]
        rounds.append({
            "consensus_round": r.get("consensus_round"),
            "monitoring": {k: v for k, v in mon.items() if "." not in k},
            "status_changes": r.get("status_changes"),
            "leader": [_seat(x) for x in lr if isinstance(x, dict)],
            "validators": [_seat(x) for x in (r.get("validator_results") or [])],
        })
    out["rounds"] = jsonable(rounds)
    out["current_monitoring"] = jsonable((d.get("consensus_history") or {}).get("current_monitoring"))
    fa = (d.get("data") or {}).get("fee_accounting") or {}
    out["appeal_bonds"] = jsonable(fa.get("appeal_bonds"))
    out["final_votes"] = jsonable((d.get("consensus_data") or {}).get("votes"))
    return out


def seat_family(seat):
    b = seat.get("billed_models") or []
    return family_of(b[0] if len(b) == 1 else seat.get("configured_model"))


def rounds(tx):
    """One row per consensus round of a slim record.

    size       distinct addresses seated (leader + validators); the leader appears twice in
               Studio's receipts (its run and its own validation) and is counted once
    leader_vote  the leader's own validation vote, if Studio recorded one
    votes      validator votes (agree / disagree / idle / timeout), the leader's excluded
    """
    out = []
    for i, r in enumerate(tx.get("rounds") or []):
        leaders = r.get("leader") or []
        lead_addr = next((s.get("address") for s in leaders if s.get("address")), None)
        lead_vote = next((s.get("vote") for s in leaders if s.get("mode") == "validator" or s.get("vote")), None)
        lead_val = next((s["result"].get("value") for s in leaders
                         if s.get("mode") == "leader" and (s.get("result") or {}).get("status") == "return"), None)
        vals = [s for s in (r.get("validators") or []) if s.get("address") != lead_addr]
        addrs = {s.get("address") for s in vals} | ({lead_addr} if lead_addr else set())
        addrs.discard(None)
        votes = [s.get("vote") for s in vals]
        out.append({"index": i, "kind": r.get("consensus_round"), "size": len(addrs),
                    "has_leader": bool(lead_addr), "leader": lead_addr, "leader_vote": lead_vote,
                    "leader_value": lead_val, "leader_family": seat_family(leaders[0]) if leaders else None,
                    "addresses": sorted(addrs), "votes": votes,
                    "agree": votes.count("agree"), "disagree": votes.count("disagree"),
                    "idle": votes.count("idle"), "timeout": votes.count("timeout"),
                    "families": [seat_family(s) for s in vals]})
    return out
