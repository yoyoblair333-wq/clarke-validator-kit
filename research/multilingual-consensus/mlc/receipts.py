"""Pure receipt parsing: trimmed studionet transaction -> one row per transaction.

No network and no genlayer-py needed, so the analysis and the tests run anywhere. Result decoding
follows research/jury-vs-single/jury/receipts.py (GenVM calldata string)."""
import base64
import json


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
    """First byte 0 = return (GenVM calldata follows), 1 = user error, 2 = VM error (studionet
    writes b'\\x02idle' for a seat that never ran). judge() returns a calldata string."""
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
            if v & 7 == 4:
                return {"status": "return", "value": body[j:j + (v >> 3)].decode("utf-8")}
        except Exception:
            pass
        return {"status": "return", "undecoded": "0x" + body[:40].hex()}
    return {"status": "user_error" if tag == 1 else "vm_error", "text": body.decode("utf-8", "replace")[:300]}


def _model(r):
    nc = r.get("node_config") or {}
    toks = (((r.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
    billed = []
    for k in toks:
        m = k.split("/", 1)[1] if "/" in k else k
        if m not in billed:
            billed.append(m)
    return nc.get("model") or (nc.get("primary_model") or {}).get("model"), billed


def slim_seat(r):
    nc = r.get("node_config") or {}
    cm, billed = _model(r)
    res = r.get("result")
    return {"mode": r.get("mode"), "vote": r.get("vote"), "address": nc.get("address"),
            "configured_model": cm, "billed_models": billed,
            "execution_result": r.get("execution_result"), "processing_time_ms": r.get("processing_time"),
            "result": decode_result(res) if isinstance(res, str) else {"status": "none"},
            "result_b64": res if isinstance(res, str) and len(res) < 4000 else None}


def slim(d):
    """Trimmed copy of a decided transaction: everything the analysis reads, nothing else."""
    d = dict(d)
    ch = d.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        mon = r.get("monitoring") or {}
        rounds.append({"consensus_round": r.get("consensus_round"),
                       "monitoring": {k: v for k, v in mon.items() if "." not in k},
                       "leader": [slim_seat(x) for x in (r.get("leader_result") or [])],
                       "validators": [slim_seat(x) for x in (r.get("validator_results") or [])]})
    keep = ("hash", "from_address", "to_address", "result_name", "txExecutionResultName", "created_at",
            "lifecycle", "appealed", "rotation_count", "num_of_initial_validators", "leader_only",
            "status_name")
    out = {k: jsonable(d.get(k)) for k in keep}
    out["rounds"] = jsonable(rounds)
    cd = d.get("consensus_data") or {}
    lr = cd.get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    if isinstance(lr, dict) and isinstance(lr.get("result"), str):
        out["final_leader_result"] = decode_result(lr["result"])
    out["final_votes"] = jsonable(cd.get("votes"))
    return out


# ------------------------------------------------------------------ reading a trimmed receipt
def parse_verdict(res):
    """Decoded leader result -> (outcome, reason). Outcome is one of YES/NO/UNCLEAR/INVALID, or
    None when the seat returned no verdict (error, idle, undecodable)."""
    if not res or res.get("status") != "return" or not isinstance(res.get("value"), str):
        return None, None
    try:
        d = json.loads(res["value"])
    except ValueError:
        return None, None
    o = d.get("outcome")
    return (o if o in ("YES", "NO", "UNCLEAR", "INVALID") else None), d.get("reason_short")


def last_round(t):
    rs = t.get("rounds") or []
    return rs[-1] if rs else {}


def round_votes(rd):
    v = [s.get("vote") for s in rd.get("validators") or []]
    return {k: v.count(k) for k in ("agree", "disagree", "timeout", "idle") if v.count(k)}


def final_outcome(t):
    """The accepted verdict: the leader output of the round that reached consensus. None when the
    transaction did not reach MAJORITY_AGREE (undetermined, disagreement, timeout)."""
    if t.get("result_name") != "MAJORITY_AGREE":
        return None
    rd = last_round(t)
    lead = (rd.get("leader") or [{}])[0] if rd.get("leader") else {}
    o, _ = parse_verdict(lead.get("result"))
    return o


def tx_row(run, t, case):
    rounds = t.get("rounds") or []
    first = rounds[0] if rounds else {}
    lead0 = (first.get("leader") or [{}])[0] if first.get("leader") else {}
    o0, _ = parse_verdict(lead0.get("result"))
    rd = last_round(t)
    leadN = (rd.get("leader") or [{}])[0] if rd.get("leader") else {}
    oN, reason = parse_verdict(leadN.get("result"))
    mon0 = first.get("monitoring") or {}
    monN = rd.get("monitoring") or {}
    start = mon0.get("PENDING")
    end = (monN.get("ACCEPTED") or monN.get("UNDETERMINED") or monN.get("LEADER_TIMEOUT")
           or monN.get("VALIDATORS_TIMEOUT"))
    v1 = round_votes(first)
    vN = round_votes(rd)
    final = final_outcome(t)
    exp = (case or {}).get("expected")
    return {"tx": t.get("hash") or run.get("tx"), "job": run["job"], "phase": run["job"].split("|")[0],
            "case": run["case"], "kind": (case or {}).get("kind"), "topic": (case or {}).get("topic"),
            "lang": run["lang"], "mode": run["mode"], "rep": run.get("rep", 0),
            "expected": exp, "result_name": t.get("result_name"),
            "rounds": len(rounds), "rotations": max(len(rounds) - 1, 0),
            "first_leader_outcome": o0, "final_leader_outcome": oN, "final_outcome": final,
            "reason_short": reason,
            "correct": (final == exp) if exp else None,
            "r1_agree": v1.get("agree", 0), "r1_disagree": v1.get("disagree", 0),
            "r1_timeout": v1.get("timeout", 0), "r1_idle": v1.get("idle", 0),
            "final_agree": vN.get("agree", 0), "final_disagree": vN.get("disagree", 0),
            "dissent_total": sum(round_votes(r).get("disagree", 0) for r in rounds),
            "timeout_total": sum(round_votes(r).get("timeout", 0) for r in rounds),
            "first_leader_correct": (o0 == exp) if exp else None,
            "leader_model": (leadN.get("billed_models") or [leadN.get("configured_model")])[0] if leadN else None,
            "t_decided_s": round(end - start, 2) if end and start else None,
            "wall_s": run.get("decided_wall_s")}
