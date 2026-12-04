#!/usr/bin/env python3
"""
Send the judge-bias-replication transactions to GenLayer studionet.

    python scripts/run.py --pilot          # deploy + 1 transaction
    python scripts/run.py                  # every remaining job (12 cases x 7 conditions = 84)

One deployment of contracts/bias_judge.py, shared by two throw-away sender accounts (roles
"jbr-0", "jbr-1" in GLKIT_KEYS, default ~/.config/glkit/keys.json; keys are never printed, and the
shared key file is written under an exclusive lock because other kit agents write it too).
Every sent transaction is appended to data/runs.jsonl and the decided transaction is saved,
trimmed, to data/tx/<hash>.json. Jobs already in runs.jsonl with a hash are skipped, so the script
can be stopped and restarted; a job whose send raised an error is re-sent only after the sender's
on-chain nonce shows that the failed send did not go through.

Budget (studionet is shared, 300 requests a minute in total): every JSON-RPC request goes through
one limiter (default 25 a minute, all threads together) with a descriptive User-Agent; -32029
backs off exponentially; a hard cap (--max-tx, default 95, deployment included) stops the run
before 100 transactions.
"""
import argparse
import hashlib
import json
import os
import random
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from jbr.manipulate import load_cases, jobs as all_jobs, build, args_of  # noqa: E402
from jbr.receipts import slim  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
DEPLOY = os.path.join(DATA, "deployment.json")
TXDIR = os.path.join(DATA, "tx")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = os.path.join(ROOT, "contracts", "bias_judge.py")
UA = "glkit-research/1.0 (judge-bias-replication; python-requests)"
LOCK = threading.Lock()
SENT = {"n": 0}
SEED = 20261204


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


class Limiter:
    def __init__(self, per_min):
        self.per_min, self.t = per_min, deque()
        self.lock = threading.Lock()
        self.count = 0

    def wait(self):
        while True:
            with self.lock:
                n = time.time()
                while self.t and n - self.t[0] > 60:
                    self.t.popleft()
                if len(self.t) < self.per_min:
                    self.t.append(n)
                    self.count += 1
                    return
                sleep = 60 - (n - self.t[0]) + 0.05
            time.sleep(sleep)


LIMIT = Limiter(25)


def install_limiter():
    import requests
    import genlayer_py.provider.provider as prov
    real = requests.post

    def post(url, *a, **k):
        LIMIT.wait()
        h = dict(k.pop("headers", None) or {})
        h["User-Agent"] = UA
        return real(url, *a, headers=h, **k)
    prov.requests = type("R", (), {"post": staticmethod(post), "exceptions": requests.exceptions})
    # web3's HTTP provider (nonce, chain id, raw send) uses its own session: count it too
    try:
        from web3.providers.rpc import HTTPProvider
        real_req = HTTPProvider.make_request

        def make_request(self, method, params):
            LIMIT.wait()
            return real_req(self, method, params)
        HTTPProvider.make_request = make_request
    except Exception:
        pass


def rate_limited(e):
    s = str(e)
    return "-32029" in s or "rate limit" in s.lower() or "429" in s


def retry(fn, tries=8, wait=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1 or "reverted" in str(e):
                raise
            delay = wait * (2 ** i if rate_limited(e) else 1)
            print("  retry in %ds: %s" % (delay, str(e)[:90]), flush=True)
            time.sleep(min(delay, 300))


def key_for(role):
    import fcntl
    from eth_account import Account
    with LOCK, open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".jbr.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return keys[role]


def take(max_tx):
    with LOCK:
        if SENT["n"] >= max_tx:
            return False
        SENT["n"] += 1
        return True


def client(role):
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(key_for(role))
    c = create_client(chain=studionet, account=acct)
    try:
        c.fund_account(acct.address, 10 ** 20)
    except Exception as e:
        print(role, "fund:", str(e)[:80], flush=True)
    return c, acct.address


def deploy(max_tx):
    if os.path.exists(DEPLOY):
        return json.load(open(DEPLOY))["address"]
    if not take(max_tx):
        raise SystemExit("transaction cap reached before deployment")
    c, addr = client("jbr-0")
    src = open(CONTRACT).read()
    h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()), tries=1)
    h = h if isinstance(h, str) else h.hex()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=10000, retries=60)))
    ca = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    json.dump({"address": ca, "deploy_tx": h, "sender": addr, "at": now(), "result": str(r.get("result_name")),
               "source_sha256": hashlib.sha256(src.encode()).hexdigest()}, open(DEPLOY, "w"), indent=1)
    print("deployed", ca, r.get("result_name"), flush=True)
    return ca


def save_tx(h, full):
    with open(os.path.join(TXDIR, h + ".json"), "w") as f:
        json.dump(slim(full), f, indent=1, ensure_ascii=False)


def log(rec):
    with LOCK:
        with open(RUNS, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"[{rec['lane']}] {rec['job']:<24} {rec.get('result_name') or rec.get('wait_error') or rec.get('send_error')} "
          f"{rec.get('decided_wall_s', '')}s reqs={LIMIT.count}", flush=True)


def lane(idx, jobs, cases, contract, max_tx, sent_ok):
    c, addr = client(f"jbr-{idx}")
    for job in jobs:
        # A failed send may still have reached the chain: only send again if the account's nonce
        # equals the number of transactions this account is known to have sent.
        nonce = retry(lambda: c.get_current_nonce(addr)) if hasattr(c, "get_current_nonce") else None
        if nonce is not None and nonce > sent_ok[addr]:
            print(f"lane {idx}: nonce {nonce} > known sends {sent_ok[addr]}; a send may have gone through. "
                  "Stopping this lane; look it up by hash before re-sending.", flush=True)
            return
        if not take(max_tx):
            print(f"lane {idx}: transaction cap reached", flush=True)
            return
        b = build(cases[job["case"]], job["manip"], job["order"])
        sent, t0 = now(), time.time()
        try:
            h = retry(lambda: c.write_contract(address=contract, function_name="judge", args=args_of(b),
                                               fees=c.estimate_transaction_fees()), tries=1)
            h = h if isinstance(h, str) else h.hex()
        except Exception as e:
            log(dict(job, lane=idx, sender=addr, contract=contract, sent_at=sent, send_error=str(e)[:200]))
            time.sleep(20)
            continue
        sent_ok[addr] += 1
        rec = dict(job, lane=idx, sender=addr, contract=contract, tx=h, sent_at=sent, party_at=b["party_at"])
        log(dict(rec, phase="sent"))
        try:
            r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                                  interval=10000, retries=60)))
            rec["decided_wall_s"] = round(time.time() - t0, 1)
            rec["result_name"] = str(r.get("result_name"))
            full = dict(retry(lambda: c.get_transaction(transaction_hash=h)))
            save_tx(h, full)
        except Exception as e:
            rec["wait_error"] = str(e)[:200]
        log(dict(rec, phase="decided"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--lanes", type=int, default=2)
    ap.add_argument("--max-tx", type=int, default=95)
    ap.add_argument("--rpm", type=int, default=25)
    a = ap.parse_args()
    LIMIT.per_min = min(a.rpm, 29)
    os.makedirs(TXDIR, exist_ok=True)
    install_limiter()
    cases = {c["id"]: c for c in load_cases()}
    runs = [json.loads(x) for x in open(RUNS)] if os.path.exists(RUNS) else []
    done = {r["job"] for r in runs if r.get("tx")}
    sent_hashes = {r["tx"] for r in runs if r.get("tx")}
    SENT["n"] = len(sent_hashes) + (1 if os.path.exists(DEPLOY) else 0)
    js = all_jobs(list(cases.values()))
    if a.pilot:
        js, a.lanes = [j for j in js if j["job"] == "D01|base|AB|0"], 1
    js = [j for j in js if j["job"] not in done]
    random.Random(SEED).shuffle(js)
    print(f"{len(js)} jobs over {a.lanes} lanes; {SENT['n']} transactions already sent", flush=True)
    contract = deploy(a.max_tx)
    # transactions each sender is known to have sent: logged sends plus the deployment
    sent_ok = {}
    for r in runs:
        if r.get("tx") and r.get("phase") == "sent":
            sent_ok[r["sender"]] = sent_ok.get(r["sender"], 0) + 1
    dep_sender = json.load(open(DEPLOY))["sender"]
    sent_ok[dep_sender] = sent_ok.get(dep_sender, 0) + 1
    from genlayer_py import create_account
    for i in range(a.lanes):
        sent_ok.setdefault(create_account(key_for(f"jbr-{i}")).address, 0)
    qs = [js[i::a.lanes] for i in range(a.lanes)]
    ts = [threading.Thread(target=lane, args=(i, q, cases, contract, a.max_tx, sent_ok)) for i, q in enumerate(qs) if q]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print("finished", now(), "requests", LIMIT.count, flush=True)


if __name__ == "__main__":
    sys.exit(main())
