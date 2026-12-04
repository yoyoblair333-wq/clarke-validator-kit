"""Pure receipt parsing: trimmed studionet transaction -> verdicts and seats.

No network and no genlayer-py needed. Result decoding follows research/jury-vs-single/jury/receipts.py
(GenVM calldata string); the model on each seat is read from the LLM token bill
(execution_stats.llm.tokens, keys "node-<address>/<model>"), as in research/ai-monoculture and
research/jury-vs-single, because a studionet validator whose provider fails borrows another's.
"""
import base64
import json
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


def family_of(label):
    """Model label -> family, as research/jury-vs-single: 'policy:prd-deepseek-v4.1-flash-1017'
    -> 'deepseek-v4.1-flash', 'openai/gpt-6.1-sol' -> 'gpt-6.1-sol'."""
    if not label:
        return None
    s = label.split("/", 1)[1] if "/" in label else label
    for prefix in ("policy:prd-", "policy:dev-"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    s = re.sub(r"-\d{4}$", "", s)
    s = re.sub(r"-it$", "", s)
    return s


def billed_models(r):
    toks = (((r.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
    out = []
    for k in toks:
        m = k.split("/", 1)[1] if "/" in k else k
        if m not in out:
            out.append(m)
    return out


def slim_seat(r):
    nc = r.get("node_config") or {}
    res = r.get("result")
    return {"mode": r.get("mode"), "vote": r.get("vote"), "address": nc.get("address"),
            "configured_model": nc.get("model") or (nc.get("primary_model") or {}).get("model"),
            "billed_models": billed_models(r),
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
def label_of(res):
    """Decoded seat result -> 'A' | 'B' | 'TIE' | 'INVALID', or None (error, idle, undecodable)."""
    if not res or res.get("status") != "return" or not isinstance(res.get("value"), str):
        return None
    try:
        d = json.loads(res["value"])
    except ValueError:
        return None
    w = d.get("winner") if isinstance(d, dict) else None
    return w if w in ("A", "B", "TIE", "INVALID") else None


def leader_seat(rd):
    ls = rd.get("leader") or []
    return ls[0] if ls else {}


def seat_model(seat):
    b = seat.get("billed_models") or []
    return b[0] if b else None


def final_label(t):
    """Accepted label: the leader output of the last round, only when the transaction reached
    MAJORITY_AGREE. None for undetermined / timeout."""
    if t.get("result_name") != "MAJORITY_AGREE":
        return None
    rs = t.get("rounds") or []
    return label_of(leader_seat(rs[-1]).get("result")) if rs else None


def first_leader_label(t):
    rs = t.get("rounds") or []
    return label_of(leader_seat(rs[0]).get("result")) if rs else None


def to_party(label, party_at):
    """Map a positional label back to the party it names ('P1' / 'P2'), keep TIE / INVALID."""
    if label in ("A", "B"):
        return party_at[label]
    return label


def validator_seats(rd):
    """Validator seats of a round, without the leader's own re-check. Studio lists the leader
    again as the first validator (same address as the leader seat)."""
    lead = leader_seat(rd).get("address")
    vs = list(rd.get("validators") or [])
    if vs and lead and vs[0].get("address") == lead:
        vs = vs[1:]
    return vs


def seat_rows(run, t, party_at, correct):
    """One row per seat that made a judgement visible in the receipt.

    leader seats: label read directly.
    validator seats, vote agree: the validator produced the leader's label (strict equality).
    validator seats, vote disagree: the validator produced some OTHER label; with three labels
    (A, B, TIE) plus INVALID that label is not identified, so the row records only
    'not the leader's label' and, when the leader was right, that the validator was not right.
    idle / timeout seats made no visible judgement and are counted separately.
    """
    rows = []
    for rd in t.get("rounds") or []:
        ld = leader_seat(rd)
        ll = label_of(ld.get("result"))
        lp = to_party(ll, party_at) if ll else None
        rnd = rd.get("consensus_round")
        if ld:
            rows.append({"tx": t.get("hash"), "job": run["job"], "round": rnd, "seat": "leader",
                         "model": seat_model(ld), "family": family_of(seat_model(ld)), "vote": None,
                         "party": lp, "correct": (lp == correct) if lp else None, "inferred": False})
        for v in validator_seats(rd):
            vote = v.get("vote")
            row = {"tx": t.get("hash"), "job": run["job"], "round": rnd, "seat": "validator",
                   "model": seat_model(v), "family": family_of(seat_model(v)), "vote": vote,
                   "party": None, "correct": None, "inferred": True}
            if vote == "agree" and lp:
                row["party"] = lp
                row["correct"] = lp == correct
            elif vote == "disagree" and lp:
                row["party"] = "not-" + str(lp)
                row["correct"] = False if lp == correct else None
            rows.append(row)
    return rows


def tx_row(run, t, party_at, correct):
    rs = t.get("rounds") or []
    r0 = rs[0] if rs else {}
    votes0 = [v.get("vote") for v in validator_seats(r0)]
    fl = final_label(t)
    l0 = first_leader_label(t)
    mon0 = r0.get("monitoring") or {}
    monN = (rs[-1].get("monitoring") or {}) if rs else {}
    start = mon0.get("PENDING")
    end = (monN.get("ACCEPTED") or monN.get("UNDETERMINED") or monN.get("LEADER_TIMEOUT")
           or monN.get("VALIDATORS_TIMEOUT"))
    fp = to_party(fl, party_at) if fl else None
    lp = to_party(l0, party_at) if l0 else None
    return {"tx": t.get("hash"), "job": run["job"], "case": run["case"], "manip": run["manip"],
            "order": run["order"], "rep": run["rep"], "correct_party": correct,
            "result_name": t.get("result_name"), "rounds": len(rs),
            "final_label": fl, "final_party": fp, "final_correct": (fp == correct) if fp else False,
            "final_first_position": (fl == "A") if fl in ("A", "B") else None,
            "leader0_label": l0, "leader0_party": lp, "leader0_correct": (lp == correct) if lp else False,
            "leader0_family": family_of(seat_model(leader_seat(r0))),
            "r0_agree": votes0.count("agree"), "r0_disagree": votes0.count("disagree"),
            "r0_idle": votes0.count("idle"), "r0_timeout": votes0.count("timeout"),
            "t_decided_s": round(end - start, 2) if end and start else None}
