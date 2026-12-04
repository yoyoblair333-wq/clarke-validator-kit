"""Studionet transaction -> trimmed record -> observation.

`slim(tx)` keeps what the analysis reads from `gen_getTransaction`-style records (genlayer-py
`get_transaction`): outcome, per-round leader result and validator votes, the models that
answered, and the final readable result. No network here, so tests run on saved or mocked data.
"""
import json


def _jsonable(v):
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def _readable(res):
    """A receipt `result` -> (status, readable JSON text or None)."""
    if isinstance(res, dict):
        pl = res.get("payload")
        if isinstance(pl, dict):
            return res.get("status"), pl.get("readable")
        return res.get("status"), None
    return None, None


def _models(seat):
    toks = (((seat.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {})
    billed = []
    for k in toks:
        m = k.split("/", 1)[1] if "/" in k else k
        if m not in billed:
            billed.append(m)
    nc = seat.get("node_config") or {}
    conf = nc.get("model") or (nc.get("primary_model") or {}).get("model")
    return billed, conf


def _seat(s):
    st, rd = _readable(s.get("result"))
    billed, conf = _models(s)
    nc = s.get("node_config") or {}
    return {"vote": s.get("vote"), "execution_result": s.get("execution_result"), "status": st, "readable": rd,
            "address": nc.get("address"), "billed_models": billed, "configured_model": conf,
            "nondet_disagree": s.get("nondet_disagree"), "processing_time": s.get("processing_time")}


def slim(tx):
    d = dict(tx)
    ch = d.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        rounds.append({"consensus_round": r.get("consensus_round"),
                       "leader": [_seat(x) for x in (r.get("leader_result") or [])],
                       "validators": [_seat(x) for x in (r.get("validator_results") or [])]})
    cd = d.get("consensus_data") or {}
    lr = cd.get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    final_status, final_readable = _readable(lr.get("result")) if isinstance(lr, dict) else (None, None)
    keep = ("hash", "from_address", "to_address", "result_name", "txExecutionResultName", "created_at",
            "lifecycle", "appealed", "rotation_count", "num_of_initial_validators", "leader_only", "last_round")
    out = {k: _jsonable(d.get(k)) for k in keep}
    data = d.get("data") if isinstance(d.get("data"), dict) else {}
    cdata = data.get("calldata")
    out["calldata_readable"] = cdata.get("readable") if isinstance(cdata, dict) else None
    out["calldata_b64"] = cdata if isinstance(cdata, str) else (cdata.get("base64") if isinstance(cdata, dict) else None)
    out["final_status"], out["final_readable"] = final_status, final_readable
    out["final_votes"] = _jsonable(cd.get("votes"))
    out["rounds"] = _jsonable(rounds)
    return out


def is_decided(tx):
    """True once a transaction has a consensus outcome: genlayer-py's lifecycle state is
    "decided", "finalized" or "canceled" (genlayer_py/transactions/actions.py)."""
    life = tx.get("lifecycle") if isinstance(tx.get("lifecycle"), dict) else {}
    return life.get("state") in ("decided", "finalized", "canceled")


def vote_counts(slim_tx, round_index=0):
    rounds = slim_tx.get("rounds") or []
    c = {"agree": 0, "disagree": 0, "timeout": 0, "idle": 0, "other": 0}
    if len(rounds) > round_index:
        for v in rounds[round_index].get("validators") or []:
            k = v.get("vote") if v.get("vote") in c else "other"
            c[k] += 1
    return c


def consensus(slim_tx):
    """Outcome summary of one transaction: result name, rounds used, votes in every round."""
    rounds = slim_tx.get("rounds") or []
    dis = sum(vote_counts(slim_tx, i)["disagree"] for i in range(len(rounds)))
    r0 = vote_counts(slim_tx, 0)
    return {"result_name": slim_tx.get("result_name"), "rounds": len(rounds),
            "r0_agree": r0["agree"], "r0_disagree": r0["disagree"], "r0_timeout": r0["timeout"],
            "disagree_all_rounds": dis, "rotated": len(rounds) > 1,
            "outcome": (slim_tx.get("lifecycle") or {}).get("outcome"),
            "accepted": (slim_tx.get("lifecycle") or {}).get("outcome") == "accepted"}


def final_value(slim_tx):
    """The returned value (parsed JSON) of the accepted leader, or None."""
    rd = slim_tx.get("final_readable")
    if rd is None:
        return None
    try:
        return json.loads(rd)
    except (TypeError, ValueError):
        return rd
