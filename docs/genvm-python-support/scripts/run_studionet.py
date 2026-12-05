#!/usr/bin/env python3
"""Studionet run: 1 faucet call, 1 deploy, 4 view reads. Hard cap: 8 contract-level requests.

    <venv with genlayer-py 0.19.2>/bin/python scripts/run_studionet.py data/studionet

Plan (PREREGISTRATION.md section 6):
  Q1 fund_account(prober)                 faucet, so the deploy fee can be paid
  Q2 deploy contracts/py_support_probe.py  fees from client.estimate_transaction_fees()
  Q3 read imports()      Q4 read behaviour()
  Q5 read imports()      Q6 read behaviour()   (repeat: determinism control NC3)

The throw-away key lives outside the repository in GLKIT_KEYS (default
~/.config/glkit/keys.json) under the role "genvm-python-support"; it is created on first use
and never printed. Every JSON-RPC call made through genlayer-py is counted by method
(receipt polling included) and written to run.json. Resumable: finished steps are skipped,
and a finished step is never sent again.
"""
import hashlib
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet
from genlayer_py.provider import provider as gl_provider

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONTRACT = os.path.join(ROOT, "contracts", "py_support_probe.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "genvm-python-support"
MAX_REQUESTS = 8

RPC = Counter()
_orig = gl_provider.GenLayerProvider.make_request


def _counted(self, method, params):
    RPC[str(method)] += 1
    return _orig(self, method, params)


gl_provider.GenLayerProvider.make_request = _counted


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def key(role):
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(keys, fh)
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def main():
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    run_path = os.path.join(out_dir, "run.json")
    d = json.load(open(run_path)) if os.path.exists(run_path) else {"network": "studionet", "steps": []}
    acct = create_account(key(ROLE))
    c = create_client(chain=studionet, account=acct)
    d["prober"] = acct.address
    d["genlayer_py"] = "0.19.2"

    def save():
        d["rpc_calls_by_method_this_session"] = dict(sorted(RPC.items()))
        json.dump(d, open(run_path, "w"), indent=1, sort_keys=True)

    def done(name):
        return next((s for s in d["steps"] if s["name"] == name), None)

    def spent():
        return len(d["steps"])

    def step(name, fn):
        s = done(name)
        if s:
            return s
        if spent() >= MAX_REQUESTS:
            raise SystemExit("request cap reached")
        t0 = time.time()
        rec = {"name": name, "at": now()}
        try:
            rec.update(fn())
        except Exception as e:  # noqa: BLE001 - every outcome is recorded once, then never re-sent
            rec["error"] = (type(e).__name__ + ": " + str(e))[:1000]
        rec["seconds"] = round(time.time() - t0, 2)
        d["steps"].append(rec)
        save()
        print(name, json.dumps(rec)[:300], flush=True)
        return rec

    def fund():
        c.fund_account(acct.address, 10 ** 20)
        return {"kind": "faucet"}

    def deploy():
        src = open(CONTRACT, encoding="utf-8").read()
        fees = c.estimate_transaction_fees()
        h = c.deploy_contract(code=src, args=[], fees=fees)
        h = h if isinstance(h, str) else h.hex()
        r = dict(c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                interval=3000, retries=200))
        leader = (r.get("consensus_data") or {}).get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        res = {"kind": "transaction", "tx": h, "fees": json.loads(json.dumps(fees, default=str)),
               "result": str(r.get("result_name") or r.get("result")),
               "status": str(r.get("status_name") or r.get("status")),
               "address": (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address"),
               "contract_sha256": hashlib.sha256(src.encode()).hexdigest()}
        if isinstance(leader, dict):
            res["execution"] = str(leader.get("execution_result"))
            gr = leader.get("genvm_result")
            if gr is not None:
                res["leader_genvm_result"] = json.loads(json.dumps(gr, default=str))
        return res

    def read(name, method):
        def f():
            v = c.read_contract(address=d["address"], function_name=method, args=[])
            if not isinstance(v, str):
                v = json.dumps(v, default=str)
                kind = "non-string"
            else:
                kind = "string"
            open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8").write(v)
            return {"kind": "read", "method": method, "value_type": kind, "file": name + ".json",
                    "value_bytes": len(v.encode()), "value_sha256": hashlib.sha256(v.encode()).hexdigest()}
        return f

    step("Q1_fund", fund)
    dep = step("Q2_deploy", deploy)
    if not dep.get("address") or dep.get("error"):
        save()
        raise SystemExit("deploy failed; stopping (see run.json)")
    d["address"] = dep["address"]
    for name, method in (("Q3_imports", "imports"), ("Q4_behaviour", "behaviour"),
                         ("Q5_imports_repeat", "imports"), ("Q6_behaviour_repeat", "behaviour")):
        step(name, read(name, method))
    save()


if __name__ == "__main__":
    main()
