#!/usr/bin/env python3
"""Arm B: studionet's own renderer. 1 deploy + 27 probe transactions, hard cap 30 transactions.

    /tmp/glsrc_venv/bin/python scripts/run_arm_b.py data/arm_b

Plan (PREREG.md section 9): faucet (RPC, not a transaction), deploy with the PREREG.md sha256,
then probe(C1) as a gate (stop if C1's canary is missing from its text output), then the other 26
pages in id order. Each probe passes all 26 canaries. Requests go one at a time, with a pause
between transactions and back-off on rate-limit answers. Resumable: a step recorded in run.json is
never sent again; a step that failed for an infrastructure reason may be re-sent with --retry <name>
while the transaction count stays within the cap. The key lives outside the repository under the role
"web-concealed-text" and is never printed. Every receipt is saved to data/arm_b/receipts/.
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
CONTRACT = os.path.join(ROOT, "contracts", "web_concealed_probe.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "web-concealed-text"
BASE = "https://yoyoblair333-wq.github.io/clarke-network-dashboard/webprobe/concealed/"
CAP = 30
PAUSE = 8

RPC = Counter()
_orig = gl_provider.GenLayerProvider.make_request


def _counted(self, method, params):
    RPC[str(method)] += 1
    for attempt in range(6):
        try:
            return _orig(self, method, params)
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            if ("429" in msg or "rate" in msg or "too many" in msg) and attempt < 5:
                time.sleep(15 * (attempt + 1))
                continue
            raise


gl_provider.GenLayerProvider.make_request = _counted


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def key(role):
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(keys, fh)
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def jsonable(x):
    return json.loads(json.dumps(x, default=lambda o: o.hex() if hasattr(o, "hex") else str(o)))


def main():
    out_dir = sys.argv[1]
    retry = sys.argv[sys.argv.index("--retry") + 1] if "--retry" in sys.argv else None
    os.makedirs(os.path.join(out_dir, "receipts"), exist_ok=True)
    run_path = os.path.join(out_dir, "run.json")
    d = json.load(open(run_path)) if os.path.exists(run_path) else {"network": "studionet", "steps": []}
    acct = create_account(key(ROLE))
    c = create_client(chain=studionet, account=acct)
    d.update(prober=acct.address, genlayer_py="0.19.2", page_base=BASE, cap_transactions=CAP)
    meta = json.load(open(os.path.join(ROOT, "data", "techniques.json")))
    canaries = [m["canary"] for m in meta if m["canary"]]
    prereg = open(os.path.join(ROOT, "PREREG.sha256")).read().split()[0]

    def save():
        d["rpc_calls_by_method_last_session"] = dict(sorted(RPC.items()))
        json.dump(d, open(run_path, "w"), indent=1, sort_keys=True)

    def ntx():
        return sum(1 for s in d["steps"] if s.get("kind") == "transaction" and s.get("tx_sent"))

    def last(name):
        return next((s for s in reversed(d["steps"]) if s["name"] == name), None)

    def step(name, fn, kind):
        s = last(name)
        if s and not (retry == name and s.get("error")):
            return s
        if kind == "transaction" and ntx() >= CAP:
            raise SystemExit("transaction cap reached")
        t0 = time.time()
        rec = {"name": name, "kind": kind, "at": now(), "attempt": 1 + sum(1 for x in d["steps"] if x["name"] == name)}
        try:
            rec.update(fn(rec))
        except Exception as e:  # noqa: BLE001 - recorded once
            rec["error"] = (type(e).__name__ + ": " + str(e))[:1500]
        rec["seconds"] = round(time.time() - t0, 2)
        d["steps"].append(rec)
        save()
        print(name, json.dumps({k: v for k, v in rec.items() if k != "result_json"})[:300], flush=True)
        if kind == "transaction":
            time.sleep(PAUSE)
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

    def fund(rec):
        h = c.fund_account(acct.address, 10 ** 20)
        return {"tx": h if isinstance(h, str) else (h.hex() if hasattr(h, "hex") else str(h))}

    def deploy(rec):
        src = open(CONTRACT, encoding="utf-8").read()
        h = c.deploy_contract(code=src, args=[prereg], fees=fees())
        h = h if isinstance(h, str) else h.hex()
        rec["tx_sent"] = True
        res, r = wait(h, "deploy")
        res["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        res["contract_sha256"] = hashlib.sha256(src.encode()).hexdigest()
        res["prereg_sha256_arg"] = prereg
        return res

    def probe(m):
        def f(rec):
            url = BASE + m["file"]
            h = c.write_contract(address=d["address"], function_name="probe",
                                 args=[m["id"], url, json.dumps(canaries)], fees=fees())
            h = h if isinstance(h, str) else h.hex()
            rec["tx_sent"] = True
            res, _ = wait(h, "probe_" + m["id"])
            res["url"] = url
            v = c.read_contract(address=d["address"], function_name="get", args=[m["id"]])
            res["stored"] = v
            res["stored_sha256"] = hashlib.sha256(str(v).encode()).hexdigest()
            return res
        return f

    step("faucet", fund, "faucet")
    dep = step("deploy", deploy, "transaction")
    if not dep.get("address") or dep.get("error"):
        save()
        raise SystemExit("deploy failed; stopping (see run.json)")
    d["address"] = dep["address"]
    order = [m for m in meta if m["id"] == "C1"] + [m for m in meta if m["id"] != "C1"]
    for m in order:
        s = step("probe_" + m["id"], probe(m), "transaction")
        if m["id"] == "C1":
            stored = s.get("stored") or ""
            c1 = next(x["canary"] for x in meta if x["id"] == "C1")
            ok = False
            try:
                ok = c1 in json.loads(stored)["text"]["hits"]
            except Exception:  # noqa: BLE001
                ok = False
            d["gate_c1_ok"] = ok
            save()
            if not ok:
                raise SystemExit("gate failed: C1 canary not in studionet text output; stopping")
    d["finished_at"] = now()
    save()


if __name__ == "__main__":
    main()
