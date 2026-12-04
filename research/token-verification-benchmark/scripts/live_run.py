#!/usr/bin/env python3
"""Run the benchmark on GenLayer studionet: deploy TokenVerifier once, then one `verify` transaction
per case and mode (code, llm). At most 80 transactions (this run's count is in data/live_run.json).

Paced: three senders, each with its own throw-away key and one transaction in flight at a time;
receipts polled every 8 s; JSON-RPC backoff on -32029 / HTTP 429 (studionet's shared limit of 300
requests a minute). Resumable: finished steps are skipped. Keys live outside the repository
(GLKIT_KEYS, default ~/.config/glkit/keys.json) under the roles "tvb-0", "tvb-1", "tvb-2" and are
never printed.

    python scripts/live_run.py [--dry-run] [--only L01,I01] [--modes code,llm]
"""
import argparse
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN = os.path.join(ROOT, "data", "live_run.json")
CASES = os.path.join(ROOT, "data", "cases.json")
RPC = "https://studio.genlayer.com/api"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLES = ("tvb-0", "tvb-1", "tvb-2")
TX_BUDGET = 80
MAX_ROTATIONS = 2
FINAL = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=8):
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
            if r.status_code == 429:
                time.sleep(15 * (i + 1))
                continue
            j = r.json()
            if "error" in j:
                if j["error"].get("code") == -32029:
                    time.sleep(15 * (i + 1))
                    continue
                raise RuntimeError(str(j["error"])[:200])
            return j["result"]
        except (requests.RequestException, ValueError):
            time.sleep(10)
    raise RuntimeError(f"{method} failed after {tries} tries")


def summarise_tx(h):
    t = rpc("eth_getTransactionByHash", [h])
    rounds = []
    for cr in (t.get("consensus_history") or {}).get("consensus_results") or []:
        lr = cr.get("leader_result") or []
        lr = lr[0] if isinstance(lr, list) and lr else (lr if isinstance(lr, dict) else {})
        rounds.append({
            "round": cr.get("consensus_round"),
            "leader": {"exec": lr.get("execution_result"), "s": lr.get("processing_time"),
                       "nondet_disagree": lr.get("nondet_disagree")},
            "validators": [{"vote": v.get("vote"), "nondet_disagree": v.get("nondet_disagree"),
                            "s": v.get("processing_time"), "exec": v.get("execution_result")}
                           for v in cr.get("validator_results") or []],
        })
    return {"status": t.get("status"), "result_name": t.get("result_name"), "exec": t.get("txExecutionResultName"),
            "rounds": rounds, "created_at": t.get("created_at"), "to": t.get("to_address")}


class Run:
    def __init__(self, dry):
        self.dry = dry
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "chain_id": 61999,
                                                                     "steps": [], "senders": {}}
        self.clients = {}
        if dry:
            return
        from eth_account import Account
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        changed = False
        for role in ROLES:
            if role not in keys:
                keys[role] = Account.create().key.hex()
                changed = True
        if changed:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        for role in ROLES:
            acct = create_account(keys[role])
            c = create_client(chain=studionet, account=acct)
            if self.d["senders"].get(role) != acct.address:
                try:
                    c.fund_account(acct.address, 10 ** 20)
                except Exception as e:
                    print("fund:", str(e)[:80])
                self.d["senders"][role] = acct.address
            self.clients[role] = c
        self.save()

    def save(self):
        with LOCK:
            tmp = RUN + ".tmp"
            json.dump(self.d, open(tmp, "w"), indent=1)
            os.replace(tmp, RUN)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def send(self, role, name, fn, extra):
        s = self.done(name)
        if s:
            return s
        with LOCK:
            n = sum(1 for s in self.d["steps"] if s.get("tx")) + sum(1 for v in self.d.get("inflight", {}).values() if v)
            if n >= TX_BUDGET:
                raise SystemExit(f"transaction budget {TX_BUDGET} reached")
            self.d.setdefault("inflight", {})[name] = True
        if self.dry:
            print("would send", role, name, json.dumps(extra)[:160])
            return {"name": name, "dry": True}
        h = None
        for i in range(6):
            try:
                h = fn(self.clients[role])
                break
            except Exception as e:
                print("  retry send:", name, str(e)[:100], flush=True)
                time.sleep(15 * (i + 1))
        if h is None:
            with LOCK:
                self.d["inflight"][name] = False
            raise RuntimeError("could not send " + name)
        h = h if isinstance(h, str) else h.hex()
        t0 = time.time()
        while True:
            time.sleep(8)
            t = rpc("eth_getTransactionByHash", [h])
            if t.get("status") in FINAL or time.time() - t0 > 1500:
                break
        step = {"name": name, "role": role, "tx": h, "sent_at": now(), "waited_s": round(time.time() - t0)}
        step.update(extra)
        step["receipt"] = summarise_tx(h)
        with LOCK:
            self.d["steps"].append(step)
            self.d["inflight"][name] = False
        self.save()
        r = step["receipt"]
        votes = [v["vote"] for v in (r["rounds"][-1]["validators"] if r["rounds"] else [])]
        print(f"{name}: {r['status']} {r['result_name']} rounds={len(r['rounds'])} votes={votes} {step['waited_s']}s",
              flush=True)
        return step

    def deploy(self):
        src = open(os.path.join(ROOT, "contracts", "token_verifier.py")).read()
        s = self.send(ROLES[0], "deploy", lambda c: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
                      {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        if self.dry:
            return "0xDRY"
        if not s.get("address"):
            s["address"] = s["receipt"]["to"]
            if not s["address"]:
                r = dict(self.clients[ROLES[0]].get_transaction(transaction_hash=s["tx"]))
                s["address"] = (r.get("data") or {}).get("contract_address") or r.get("to_address")
            self.d["contract"] = s["address"]
            self.save()
        return s["address"]


def run_case(run, role, addr, c, modes):
    for mode in modes:
        args = [c["id"], c["symbol"], json.dumps(c["names"]), c["chain"], c["address"], json.dumps(c["urls"]), mode]
        try:
            run.send(role, f"{c['id']}/{mode}", lambda cl, a=args: cl.write_contract(
                address=addr, function_name="verify", args=a, consensus_max_rotations=MAX_ROTATIONS,
                fees=cl.estimate_transaction_fees()), {"case": c["id"], "mode": mode})
        except RuntimeError as e:
            print("skip", c["id"], mode, str(e)[:100], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--modes", default="code,llm")
    a = ap.parse_args()
    cases = json.load(open(CASES))["cases"]
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c["id"] in keep]
    modes = [m for m in a.modes.split(",") if m]
    run = Run(a.dry_run)
    run.d.setdefault("started_at", now())
    addr = run.deploy()
    queues = {r: [] for r in ROLES}
    for i, c in enumerate(cases):
        queues[ROLES[i % len(ROLES)]].append(c)

    def worker(role):
        for c in queues[role]:
            run_case(run, role, addr, c, modes)

    with ThreadPoolExecutor(len(ROLES)) as ex:
        list(ex.map(worker, ROLES))
    if not a.dry_run:
        stored = {}
        for k in run.clients[ROLES[0]].read_contract(address=addr, function_name="keys", args=[]):
            stored[k] = run.clients[ROLES[0]].read_contract(address=addr, function_name="get", args=[k])
            time.sleep(0.3)
        run.d["stored"] = stored
    run.d["finished_at"] = now()
    run.d["transactions"] = sum(1 for s in run.d["steps"] if s.get("tx"))
    run.d.pop("inflight", None)
    run.save()
    print("done:", run.d["transactions"], "transactions")


if __name__ == "__main__":
    main()
