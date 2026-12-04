#!/usr/bin/env python3
"""Send the plan to GenLayer studionet (resumable).

    /tmp/glv/bin/python scripts/run_live.py --caps      # free view calls only (deploy if needed)
    /tmp/glv/bin/python scripts/run_live.py             # the whole plan
    /tmp/glv/bin/python scripts/run_live.py --limit 5   # the next 5 jobs only

One lane, one throw-away account (role "pqcost-main" in GLKIT_KEYS, default
~/.config/glkit/keys.json). The key file is only ever written under an exclusive lock on
keys.json.lock, atomically (tmp + rename, mode 600), and no key is ever printed or logged.

Politeness: every HTTP request this process makes (the SDK's and our own) goes through one
sliding-window limiter, at most 22 requests per rolling minute (house limit 25), with the
User-Agent "glkit-research/1.0 (pq-verify-cost)". At most 100 transactions in total,
counting the deploy and every send recorded in data/raw/runs.jsonl. A job that already has a
hash in data/raw/runs.jsonl is skipped, so the script can be stopped and restarted.

Needs genlayer-py >= 0.19 (tested 0.19.2).
"""
import argparse
import base64
import collections
import fcntl
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import plan  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "raw", "runs.jsonl")
DEPLOY = os.path.join(DATA, "raw", "deployment.json")
CAPS = os.path.join(DATA, "raw", "caps.json")
CONTRACT = os.path.join(ROOT, "contracts", "pq_verify.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "pqcost-main"
RPC = "https://studio.genlayer.com/api"
UA = "glkit-research/1.0 (pq-verify-cost)"
PER_MIN = 22
DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT", "FINALIZED", "CANCELED")


class Limiter:
    def __init__(self, per_min):
        self.per_min = per_min
        self.t = collections.deque()
        self.lock = threading.Lock()
        self.total = 0

    def wait(self):
        with self.lock:
            while True:
                now = time.time()
                while self.t and now - self.t[0] > 60:
                    self.t.popleft()
                if len(self.t) < self.per_min:
                    self.t.append(now)
                    self.total += 1
                    return
                time.sleep(60 - (now - self.t[0]) + 0.1)


LIMIT = Limiter(PER_MIN)


class _Shim:
    """Stands in for `requests` inside genlayer_py's provider: rate limit + custom User-Agent."""
    exceptions = requests.exceptions

    @staticmethod
    def post(url, json=None, headers=None, **kw):  # noqa: A002 - mirrors requests.post
        LIMIT.wait()
        h = dict(headers or {})
        h["User-Agent"] = UA
        kw.setdefault("timeout", 120)
        return requests.post(url, json=json, headers=h, **kw)


def install_shim():
    import genlayer_py.provider.provider as prov
    prov.requests = _Shim


def rpc(method, params, tries=6):
    for i in range(tries):
        try:
            LIMIT.wait()
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              headers={"User-Agent": UA}, timeout=120)
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            slow = "32029" in str(e) or "429" in str(e)
            time.sleep((40 if slow else 6) + 4 * i)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def key_for(role):
    """Create the role's key if missing. Exclusive lock on keys.json.lock for read-modify-write."""
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role not in keys:
                keys[role] = Account.create().key.hex()
                tmp = KEYS + ".tmp-pqcost"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w") as f:
                    json.dump(keys, f)
                os.replace(tmp, KEYS)
            return keys[role]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def sent_count():
    if not os.path.exists(RUNS):
        return 0
    return sum(1 for line in open(RUNS) if json.loads(line).get("tx"))


def log(rec):
    with open(RUNS, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"{rec['job']:<28} {rec.get('status') or rec.get('send_error', '')[:60]} "
          f"{rec.get('decided_wall_s', '')}s ok={rec.get('result')} {str(rec.get('tx', ''))[:12]}", flush=True)


def wait_decided(h, max_s=600):
    t0 = time.time()
    while time.time() - t0 < max_s:
        time.sleep(6)
        t = rpc("eth_getTransactionByHash", [h])
        st = (t or {}).get("status")
        if st in DECIDED:
            return t
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--caps", action="store_true")
    a = ap.parse_args()
    os.makedirs(os.path.join(DATA, "raw"), exist_ok=True)
    install_shim()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet

    acct = create_account(key_for(ROLE))
    c = create_client(chain=studionet, account=acct)
    fees = c.estimate_transaction_fees()
    payloads = {p["id"]: p for p in json.load(open(plan.PAYLOADS))["cases"]}

    dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
    if not dep.get("address"):
        try:
            c.fund_account(acct.address, 10 ** 21)
        except Exception as e:  # noqa: BLE001
            print("fund:", str(e)[:80])
        if sent_count() >= plan.BUDGET:
            sys.exit("budget exhausted")
        src = open(CONTRACT).read()
        t0 = time.time()
        h = c.deploy_contract(code=src, args=[], fees=fees)
        h = h if isinstance(h, str) else h.hex()
        rec = {"job": "deploy", "cell": "deploy", "rep": 0, "tx": h, "sent_at": now(), "code_bytes": len(src.encode())}
        t = wait_decided(h)
        rec["decided_wall_s"] = round(time.time() - t0, 1)
        rec["status"] = (t or {}).get("status")
        addr = ((t or {}).get("data") or {}).get("contract_address") or (t or {}).get("to_address")
        log(rec)
        dep = {"address": addr, "deploy_tx": h, "sender": acct.address, "at": rec["sent_at"],
               "code_bytes": rec["code_bytes"]}
        json.dump(dep, open(DEPLOY, "w"), indent=1)
    addr = dep["address"]
    print("contract", addr)

    if a.caps:
        caps = c.read_contract(address=addr, function_name="caps", args=[])
        checks = {}
        for pid, p in payloads.items():
            r = c.read_contract(address=addr, function_name="check",
                                args=[p["scheme"], p["param"]] + [base64.b64decode(p[k]) for k in ("pk", "msg", "sig", "ctx")])
            checks[pid] = dict(r)
        json.dump({"at": now(), "caps": dict(caps), "check": checks}, open(CAPS, "w"), indent=1, default=str)
        print(json.dumps({"caps": dict(caps), "check": checks}, default=str)[:1500])
        return

    done = set()
    if os.path.exists(RUNS):
        for line in open(RUNS):
            r = json.loads(line)
            if r.get("tx"):
                done.add(r["job"])
    todo = [j for j in plan.jobs() if j["job"] not in done]
    if a.limit:
        todo = todo[:a.limit]
    cells = plan.cells()
    print(len(todo), "jobs to send;", sent_count(), "already sent")
    for job in todo:
        if sent_count() >= plan.BUDGET:
            print("budget of", plan.BUDGET, "transactions reached; stopping")
            break
        spec = cells[job["cell"]]
        rec = dict(job)
        if spec["method"] == "noop":
            fn, args = "noop", []
        elif spec["method"] == "hash_loop":
            fn, args = "hash_loop", [spec["kind"], plan.HASH_N]
        else:
            p = payloads[spec["payload"]]
            sig = p["sig_tampered"] if spec["tampered"] else p["sig"]
            fn = "verify"
            args = [p["scheme"], p["param"], base64.b64decode(p["pk"]), base64.b64decode(p["msg"]),
                    base64.b64decode(sig), base64.b64decode(p["ctx"]), spec["reps"]]
            rec.update({"payload": p["id"], "reps": spec["reps"], "tampered": spec["tampered"],
                        "arg_bytes": sum(len(x) for x in args if isinstance(x, bytes))})
        rec["method"] = fn
        t0 = time.time()
        rec["sent_at"] = now()
        try:
            h = c.write_contract(address=addr, function_name=fn, args=args, fees=fees)
            h = h if isinstance(h, str) else h.hex()
        except Exception as e:  # noqa: BLE001
            rec["send_error"] = str(e)[:300]
            log(rec)
            time.sleep(20)
            continue
        rec["tx"] = h
        t = wait_decided(h)
        rec["decided_wall_s"] = round(time.time() - t0, 1)
        rec["status"] = (t or {}).get("status")
        log(rec)
    print("finished", now(), "requests made:", LIMIT.total)


if __name__ == "__main__":
    main()
