#!/usr/bin/env python3
"""Studionet run: 1 faucet call, 1 deploy, then one probe transaction per rule (R01-R11), then reads.

    /tmp/pfvenv/bin/python scripts/run_studionet.py data/studionet            # all rules
    /tmp/pfvenv/bin/python scripts/run_studionet.py data/studionet R04        # one rule (resumable)

Budget (PREREG.md): 13 transactions planned (faucet, deploy, R01-R11), hard cap 16 including retries.
The throw-away key lives outside the repository in GLKIT_KEYS (default ~/.config/glkit/keys.json)
under the role "web-render-rules"; it is created on first use and never printed. Fees come from
client.estimate_transaction_fees(). Every JSON-RPC call is counted by method and written to run.json.
Resumable: a finished step is never sent again.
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
sys.path.insert(0, HERE)
from common import load_plan, specs_for  # noqa: E402

CONTRACT = os.path.join(ROOT, "contracts", "render_rules_probe.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "web-render-rules"
TX_CAP = 16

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


def jsonable(x):
    return json.loads(json.dumps(x, default=str))


def main():
    out_dir = sys.argv[1]
    only = sys.argv[2:] or None
    os.makedirs(os.path.join(out_dir, "receipts"), exist_ok=True)
    run_path = os.path.join(out_dir, "run.json")
    d = json.load(open(run_path)) if os.path.exists(run_path) else {"network": "studionet", "steps": []}
    acct = create_account(key(ROLE))
    c = create_client(chain=studionet, account=acct)
    d["sender"] = acct.address
    d["genlayer_py"] = "0.19.2"
    plan = load_plan()

    def save():
        d["rpc_calls_by_method_this_session"] = dict(sorted(RPC.items()))
        json.dump(d, open(run_path, "w"), indent=1, sort_keys=True)

    def done(name):
        return next((s for s in d["steps"] if s["name"] == name and not s.get("error")), None)

    def txs():
        return sum(1 for s in d["steps"] if s.get("kind") == "transaction" or s.get("kind") == "faucet")

    def step(name, fn, kind):
        s = done(name)
        if s:
            return s
        if kind in ("transaction", "faucet") and txs() >= TX_CAP:
            raise SystemExit("transaction cap reached")
        t0 = time.time()
        rec = {"name": name, "at": now(), "kind": kind}
        try:
            rec.update(fn())
        except Exception as e:  # noqa: BLE001 - recorded once
            rec["error"] = (type(e).__name__ + ": " + str(e))[:1500]
        rec["seconds"] = round(time.time() - t0, 2)
        d["steps"].append(rec)
        save()
        print(name, json.dumps(rec)[:400], flush=True)
        return rec

    fees_cache = {}

    def fees():
        if "f" not in fees_cache:
            fees_cache["f"] = c.estimate_transaction_fees()
            d["fees"] = jsonable(fees_cache["f"])
        return fees_cache["f"]

    def wait(h, name):
        r = dict(c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=5000, retries=240))
        json.dump(jsonable(r), open(os.path.join(out_dir, "receipts", name + ".json"), "w"), indent=1, sort_keys=True)
        leader = (r.get("consensus_data") or {}).get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        res = {"tx": h, "result": str(r.get("result_name") or r.get("result")),
               "status": str(r.get("status_name") or r.get("status"))}
        if isinstance(leader, dict):
            res["execution"] = str(leader.get("execution_result"))
        return res, r

    def fund():
        h = c.fund_account(acct.address, 10 ** 20)
        return {"tx": h if isinstance(h, str) else (h.hex() if hasattr(h, "hex") else str(h))}

    def deploy():
        src = open(CONTRACT, encoding="utf-8").read()
        h = c.deploy_contract(code=src, args=[], fees=fees())
        h = h if isinstance(h, str) else h.hex()
        res, r = wait(h, "deploy")
        res["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        res["contract_sha256"] = hashlib.sha256(src.encode()).hexdigest()
        return res

    def probe(rule):
        def f():
            specs = specs_for(rule, plan)
            h = c.write_contract(address=d["address"], function_name="probe",
                                 args=[rule, json.dumps(specs, sort_keys=True)], fees=fees())
            h = h if isinstance(h, str) else h.hex()
            res, _ = wait(h, rule)
            res["specs"] = specs
            return res
        return f

    step("faucet", fund, "faucet")
    dep = step("deploy", deploy, "transaction")
    if not dep.get("address") or dep.get("error"):
        save()
        raise SystemExit("deploy failed; stopping (see run.json)")
    d["address"] = dep["address"]
    for rule in sorted(plan["rules"]):
        if only and rule not in only:
            continue
        step(rule, probe(rule), "transaction")

    def read_runs():
        v = c.read_contract(address=d["address"], function_name="get_runs", args=[])
        v = list(v)
        json.dump(v, open(os.path.join(out_dir, "runs.json"), "w"), indent=1)
        return {"n": len(v), "sha256": hashlib.sha256(json.dumps(v).encode()).hexdigest()}

    if not only:
        d["steps"] = [s for s in d["steps"] if s["name"] != "read_runs"]
        step("read_runs", read_runs, "read")
    save()


if __name__ == "__main__":
    main()
