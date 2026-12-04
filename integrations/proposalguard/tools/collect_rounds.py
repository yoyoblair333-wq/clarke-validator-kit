#!/usr/bin/env python3
"""After the run: read every transaction in docs/live/run.json back from studionet and record its
final state, the number of consensus rounds, each round's result and votes, and the leader and
validator models. Writes docs/live/rounds.json. Read-only (no transactions). Needs genlayer-py >= 0.19.

    python tools/collect_rounds.py
"""
import base64
import json
import pathlib
import time

from genlayer_py import create_client
from genlayer_py.abi.calldata.decoder import decode
from genlayer_py.chains import studionet

HERE = pathlib.Path(__file__).resolve().parents[1]


def jsonable(x):
    return json.loads(json.dumps(x, default=str))


def model_of(rec):
    nc = rec.get("node_config") or {}
    return nc.get("model") or (nc.get("primary_model") or {}).get("model")


def leader_value(rec):
    """Receipt result: first byte 0 = return (calldata follows), 1 = user error, 2 = VM error."""
    b64 = rec.get("result")
    try:
        raw = base64.b64decode(b64)
        if raw[:1] == b"\x00":
            return jsonable(decode(raw[1:]))
        return {"status": {1: "user_error", 2: "vm_error"}.get(raw[0], "other")}
    except Exception:
        return None


def slim(d):
    ch = d.get("consensus_history") or {}
    rounds = []
    for r in ch.get("consensus_results") or []:
        rounds.append({"consensus_round": r.get("consensus_round"),
                       "leader_model": [model_of(x) for x in (r.get("leader_result") or [])],
                       "leader_returned": [leader_value(x) for x in (r.get("leader_result") or [])][:1],
                       "votes": [x.get("vote") for x in (r.get("validator_results") or [])],
                       "validator_models": [model_of(x) for x in (r.get("validator_results") or [])]})
    return {"hash": d.get("hash"), "status": str(d.get("status_name") or d.get("status")),
            "result_name": d.get("result_name"), "lifecycle": jsonable(d.get("lifecycle")),
            "rotation_count": d.get("rotation_count"), "appealed": d.get("appealed"),
            "rounds": jsonable(rounds), "n_rounds": len(rounds)}


def main():
    run = json.loads((HERE / "docs" / "live" / "run.json").read_text())
    c = create_client(chain=studionet)
    out = {}
    for s in run["steps"]:
        for i in range(5):
            try:
                out[s["name"]] = slim(dict(c.get_transaction(transaction_hash=s["tx"])))
                break
            except Exception as e:
                print("retry", s["name"], str(e)[:80])
                time.sleep(10 * (i + 1))
        time.sleep(0.5)          # pace: shared endpoint
        print(s["name"], out.get(s["name"], {}).get("status"), out.get(s["name"], {}).get("n_rounds"))
    (HERE / "docs" / "live" / "rounds.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
