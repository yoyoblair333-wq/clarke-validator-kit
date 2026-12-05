#!/usr/bin/env python3
"""Amendment A1: resume the studionet run without ever re-sending a transaction that already went out.

    /tmp/pfvenv/bin/python scripts/resume_studionet.py data/studionet ADOPT:R07:0x<hash> R08 R09 R10 R11 RETRY:R06

ADOPT:<rule>:<hash>  waits for a transaction sent by run_studionet.py whose receipt was never recorded (the
                     run was stopped while it waited); nothing is sent.
<rule>               sends the rule's probe once. The hash is written to run.json as a pending step before
                     waiting, so a stopped run can be adopted later instead of re-sent.
NEWCONTRACT          deploys a second copy of the same contract (amendment A3) and sends every later probe
                     to it; its address is kept in run.json as "address2" and in each step as "contract".
RETRY:<rule>         sends the rule's probe again under the name <rule>_retry (allowed by PREREG.md only
                     when the first attempt failed for a reason that is not the rule's outcome).
Same key role, fee estimate, contract and specs as run_studionet.py; the transaction cap (16) counts every
step in run.json, pending ones included.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_studionet as base  # noqa: E402  (reuses its key handling, client and RPC counter)
from common import load_plan, specs_for  # noqa: E402

from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

TX_CAP = 16


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    out_dir = sys.argv[1]
    run_path = os.path.join(out_dir, "run.json")
    d = json.load(open(run_path))
    acct = create_account(base.key(base.ROLE))
    c = create_client(chain=studionet, account=acct)
    plan = load_plan()
    fees = c.estimate_transaction_fees()

    def save():
        json.dump(d, open(run_path, "w"), indent=1, sort_keys=True)

    def wait_into(rec, h, name):
        rec["status_wait_started"] = now()
        r = dict(c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=10000, retries=540))
        json.dump(base.jsonable(r), open(os.path.join(out_dir, "receipts", name + ".json"), "w"), indent=1, sort_keys=True)
        leader = (r.get("consensus_data") or {}).get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        rec.update({"result": str(r.get("result_name") or r.get("result")),
                    "status": str(r.get("status_name") or r.get("status")), "pending": False})
        if isinstance(leader, dict):
            rec["execution"] = str(leader.get("execution_result"))

    target = d.get("address2") or d["address"]
    for arg in sys.argv[2:]:
        if arg == "NEWCONTRACT":
            if not d.get("address2"):
                if sum(1 for s in d["steps"] if s.get("kind") in ("transaction", "faucet")) >= TX_CAP:
                    raise SystemExit("transaction cap reached")
                src = open(base.CONTRACT, encoding="utf-8").read()
                h = c.deploy_contract(code=src, args=[], fees=fees)
                h = h if isinstance(h, str) else h.hex()
                rec = {"name": "deploy2", "kind": "transaction", "tx": h, "pending": True, "at": now(),
                       "contract_sha256": base.hashlib.sha256(src.encode()).hexdigest()}
                d["steps"].append(rec)
                save()
                wait_into(rec, h, "deploy2")
                r = json.load(open(os.path.join(out_dir, "receipts", "deploy2.json")))
                rec["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
                d["address2"] = rec["address"]
                save()
                print("deploy2", json.dumps(rec)[:300], flush=True)
            target = d["address2"]
            continue
        if arg.startswith("ADOPT:"):
            _, rule, h = arg.split(":", 2)
            if any(s["name"] == rule and s.get("result") for s in d["steps"]):
                continue
            rec = next((s for s in d["steps"] if s["name"] == rule), None)
            if rec is None:
                rec = {"name": rule, "kind": "transaction", "tx": h, "specs": specs_for(rule, plan),
                       "adopted": True, "pending": True, "at": now()}
                d["steps"].append(rec)
                save()
            wait_into(rec, h, rule)
            save()
            print(rule, json.dumps(rec)[:300], flush=True)
            continue
        retry = arg.startswith("RETRY:")
        rule = arg.split(":", 1)[1] if retry else arg
        name = rule + "_retry" if retry else rule
        rec = next((s for s in d["steps"] if s["name"] == name), None)
        if rec and rec.get("result"):
            continue
        if rec is None:
            if sum(1 for s in d["steps"] if s.get("kind") in ("transaction", "faucet")) >= TX_CAP:
                raise SystemExit("transaction cap reached")
            specs = specs_for(rule, plan)
            t0 = time.time()
            h = c.write_contract(address=target, function_name="probe",
                                 args=[rule, json.dumps(specs, sort_keys=True)], fees=fees)
            h = h if isinstance(h, str) else h.hex()
            rec = {"name": name, "kind": "transaction", "tx": h, "specs": specs, "pending": True, "at": now(), "contract": target,
                   "send_seconds": round(time.time() - t0, 2)}
            d["steps"].append(rec)
            save()
        wait_into(rec, rec["tx"], name)
        save()
        print(name, json.dumps(rec)[:300], flush=True)

    v = list(c.read_contract(address=d["address"], function_name="get_runs", args=[]))
    if d.get("address2"):
        v += list(c.read_contract(address=d["address2"], function_name="get_runs", args=[]))
    json.dump(v, open(os.path.join(out_dir, "runs.json"), "w"), indent=1)
    d["steps"] = [s for s in d["steps"] if s["name"] != "read_runs"]
    d["steps"].append({"name": "read_runs", "kind": "read", "at": now(), "n": len(v)})
    save()
    print("runs", len(v))


if __name__ == "__main__":
    main()
