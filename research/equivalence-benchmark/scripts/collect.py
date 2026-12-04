#!/usr/bin/env python3
"""
Fetch every benchmark transaction back from studionet once it is final, keep a trimmed copy of
the raw transaction (data/tx/<hash>.json) and write one metrics row per transaction
(data/metrics.jsonl).

    python scripts/collect.py [--runs data/runs.jsonl] [--wait]

Read-only: no key needed. Transactions that are not final yet are skipped (re-run later), or
waited for with --wait.
"""
import argparse
import base64
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from genlayer_py import create_client
from genlayer_py.abi.calldata.decoder import decode
from genlayer_py.chains import studionet

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
TXDIR = os.path.join(DATA, "tx")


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
    except Exception:
        return {"status": "undecodable"}
    if raw == b"idle" or raw[:1] not in (b"\x00", b"\x01", b"\x02"):
        return {"status": "other", "text": raw[:200].decode("utf-8", "replace")}
    tag, body = raw[0], raw[1:]
    if tag == 0:
        try:
            return {"status": "return", "value": jsonable(decode(body))}
        except Exception as e:
            return {"status": "return", "undecoded": str(e)[:80]}
    return {"status": "user_error" if tag == 1 else "vm_error", "text": body.decode("utf-8", "replace")[:300]}


def model_of(rec):
    nc = rec.get("node_config") or {}
    return nc.get("model") or (nc.get("primary_model") or {}).get("model")


def slim_receipt(r):
    return {"mode": r.get("mode"), "vote": r.get("vote"), "model": model_of(r),
            "execution_result": r.get("execution_result"), "processing_time_ms": r.get("processing_time"),
            "nondet_disagree": r.get("nondet_disagree"), "result": decode_result(r.get("result")),
            "result_b64": r.get("result") if isinstance(r.get("result"), str) else None}


def slim(d):
    ch = d.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        mon = r.get("monitoring") or {}
        rounds.append({
            "consensus_round": r.get("consensus_round"),
            "status_changes": r.get("status_changes"),
            "monitoring": {k: v for k, v in mon.items() if "." not in k or k.startswith("PROPOSING.LEADER.RUN")},
            "leader": [slim_receipt(x) for x in (r.get("leader_result") or [])],
            "validators": [slim_receipt(x) for x in (r.get("validator_results") or [])],
        })
    keep = ("hash", "from_address", "to_address", "result_name", "txExecutionResultName", "created_at",
            "created_timestamp", "lifecycle", "appealed", "rotation_count", "config_rotation_rounds",
            "num_of_initial_validators", "fees", "last_round", "leader_only", "execution_mode")
    out = {k: jsonable(d.get(k)) for k in keep}
    out["latest_decision"] = jsonable(ch.get("latestDecision"))
    out["current_monitoring"] = jsonable(ch.get("current_monitoring"))
    out["rounds"] = jsonable(rounds)
    cd = d.get("consensus_data") or {}
    lr = cd.get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) and lr else lr
    if isinstance(lr, dict):
        res = lr.get("result") or {}
        out["final_leader"] = {"model": model_of(lr), "execution_result": lr.get("execution_result"),
                               "processing_time_ms": lr.get("processing_time"),
                               "readable": (res.get("payload") or {}).get("readable") if isinstance(res, dict) else None,
                               "status": res.get("status") if isinstance(res, dict) else None,
                               "result_b64": res.get("raw") if isinstance(res, dict) else None,
                               "genvm_error": jsonable((lr.get("genvm_result") or {}).get("error_description"))}
    out["final_votes"] = jsonable(cd.get("votes"))
    return out


def metrics(run, t):
    rounds = t["rounds"]
    r0 = rounds[0] if rounds else {}
    mon0 = r0.get("monitoring") or {}
    start = mon0.get("PENDING")
    last_mon = rounds[-1]["monitoring"] if rounds else {}
    decided = last_mon.get("ACCEPTED") or last_mon.get("UNDETERMINED") or last_mon.get("LEADER_TIMEOUT") \
        or last_mon.get("VALIDATORS_TIMEOUT")
    fin = (t.get("current_monitoring") or {}).get("FINALIZED")
    votes0 = {}
    for v in r0.get("validators") or []:
        votes0[v["vote"]] = votes0.get(v["vote"], 0) + 1
    fees = (t.get("fees") or {}).get("consumed") or {}
    fl = t.get("final_leader") or {}
    final_res = decode_result(fl.get("result_b64")) if fl.get("result_b64") else {"status": fl.get("status")}
    first_res = (r0.get("leader") or [{}])[0].get("result") if r0.get("leader") else None
    lead0 = (r0.get("leader") or [{}])[0]
    return {
        "job": run["job"], "task": run["task"], "principle": run["principle"], "item": run["item"],
        "lane": run["lane"], "tx": run["tx"], "sent_at": run["sent_at"],
        "result_name": t.get("result_name"),
        "outcome": (t.get("lifecycle") or {}).get("outcome"),
        "state": (t.get("lifecycle") or {}).get("state"),
        "first_round": r0.get("consensus_round"),
        "rounds": len(rounds),
        "votes_round0": votes0,
        "t_decided_s": round(decided - start, 2) if decided and start else None,
        "t_finalized_s": round(fin - start, 2) if fin and start else None,
        "t_leader_round0_s": round((lead0.get("processing_time_ms") or 0) / 1000, 2) if lead0 else None,
        "execution_consumed": int(fees["executionConsumed"]) if fees.get("executionConsumed") else None,
        "leader_timeunits": int(fees["leaderTimeunitsUsed"]) if fees.get("leaderTimeunitsUsed") else None,
        "validator_timeunits": int(fees["validatorTimeunitsUsed"]) if fees.get("validatorTimeunitsUsed") else None,
        "leader_model_final": fl.get("model"),
        "leader_model_round0": lead0.get("model") if lead0 else None,
        "final_execution": fl.get("execution_result"),
        "final_output": final_res,
        "round0_output": first_res,
        "nondet_disagree_round0": [v.get("nondet_disagree") for v in r0.get("validators") or []],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=os.path.join(DATA, "runs.jsonl"))
    ap.add_argument("--out", default=os.path.join(DATA, "metrics.jsonl"))
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--threads", type=int, default=12)
    a = ap.parse_args()
    os.makedirs(TXDIR, exist_ok=True)
    c = create_client(chain=studionet)
    runs = [r for r in (json.loads(x) for x in open(a.runs)) if r.get("tx")]

    def fetch(run):
        """Trimmed final transaction, or None if it is not final yet (studionet's RPC can take
        a minute per call under load, hence the thread pool)."""
        path = os.path.join(TXDIR, run["tx"] + ".json")
        if os.path.exists(path):
            return json.load(open(path))
        while True:
            try:
                d = dict(c.get_transaction(transaction_hash=run["tx"]))
            except Exception as e:
                print("fetch", run["tx"][:12], str(e)[:80], file=sys.stderr)
                time.sleep(5)
                continue
            if (d.get("lifecycle") or {}).get("state") == "finalized":
                t = slim(d)
                json.dump(t, open(path, "w"), indent=1)
                return t
            if not a.wait:
                return None
            time.sleep(15)

    with ThreadPoolExecutor(max_workers=a.threads) as ex:
        got = list(ex.map(fetch, runs))
    rows = [metrics(run, t) for run, t in zip(runs, got) if t is not None]
    pending = sum(1 for t in got if t is None)
    with open(a.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"{len(rows)} finalized rows -> {a.out}; {pending} not final yet")


if __name__ == "__main__":
    main()
