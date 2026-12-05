#!/usr/bin/env python3
"""Deviation D3: deploy contracts/py_support_probe_v2.py and read behaviour() once (Q7, Q8).

    <venv with genlayer-py 0.19.2>/bin/python scripts/run_studionet_v2.py data/studionet

Brings the studionet total to 8 requests, the pre-registered hard cap. Same key role and
request counting as run_studionet.py. Writes data/studionet/run_v2.json and Q8_behaviour_v2.json.
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_studionet as base  # noqa: E402  (installs the request counter)

V2 = os.path.join(os.path.dirname(HERE), "contracts", "py_support_probe_v2.py")


def main():
    out_dir = sys.argv[1]
    v1 = json.load(open(os.path.join(out_dir, "run.json")))
    if len(v1["steps"]) != 6:
        raise SystemExit("expected the 6 planned v1 steps first")
    path = os.path.join(out_dir, "run_v2.json")
    d = json.load(open(path)) if os.path.exists(path) else {"steps": []}
    acct = base.create_account(base.key(base.ROLE))
    c = base.create_client(chain=base.studionet, account=acct)
    d["prober"] = acct.address

    def save():
        d["rpc_calls_by_method_this_session"] = dict(sorted(base.RPC.items()))
        json.dump(d, open(path, "w"), indent=1, sort_keys=True)

    names = [s["name"] for s in d["steps"]]
    if "Q7_deploy_v2" not in names:
        if len(v1["steps"]) + len(d["steps"]) >= base.MAX_REQUESTS:
            raise SystemExit("cap")
        src = open(V2, encoding="utf-8").read()
        t0 = time.time()
        rec = {"name": "Q7_deploy_v2", "at": base.now(), "kind": "transaction",
               "contract_sha256": hashlib.sha256(src.encode()).hexdigest()}
        try:
            fees = c.estimate_transaction_fees()
            h = c.deploy_contract(code=src, args=[], fees=fees)
            h = h if isinstance(h, str) else h.hex()
            r = dict(c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                    interval=3000, retries=200))
            leader = (r.get("consensus_data") or {}).get("leader_receipt")
            leader = leader[0] if isinstance(leader, list) and leader else leader
            rec.update(tx=h, result=str(r.get("result_name") or r.get("result")),
                       status=str(r.get("status_name") or r.get("status")),
                       address=(r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address"),
                       execution=str(leader.get("execution_result")) if isinstance(leader, dict) else None)
        except Exception as e:  # noqa: BLE001
            rec["error"] = (type(e).__name__ + ": " + str(e))[:1000]
        rec["seconds"] = round(time.time() - t0, 2)
        d["steps"].append(rec)
        save()
        print(json.dumps(rec)[:400], flush=True)
    dep = next(s for s in d["steps"] if s["name"] == "Q7_deploy_v2")
    if "Q8_behaviour_v2" not in [s["name"] for s in d["steps"]] and dep.get("address"):
        t0 = time.time()
        rec = {"name": "Q8_behaviour_v2", "at": base.now(), "kind": "read", "method": "behaviour"}
        try:
            v = c.read_contract(address=dep["address"], function_name="behaviour", args=[])
            v = v if isinstance(v, str) else json.dumps(v, default=str)
            open(os.path.join(out_dir, "Q8_behaviour_v2.json"), "w", encoding="utf-8").write(v)
            rec.update(file="Q8_behaviour_v2.json", value_bytes=len(v.encode()),
                       value_sha256=hashlib.sha256(v.encode()).hexdigest())
        except Exception as e:  # noqa: BLE001
            rec["error"] = (type(e).__name__ + ": " + str(e))[:1000]
        rec["seconds"] = round(time.time() - t0, 2)
        d["steps"].append(rec)
        save()
        print(json.dumps(rec)[:400], flush=True)
    save()


if __name__ == "__main__":
    main()
