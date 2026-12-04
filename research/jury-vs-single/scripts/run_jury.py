#!/usr/bin/env python3
"""
Send the benchmark transactions to GenLayer studionet.

    python scripts/run_jury.py --pilot              # 2 transactions: one jury, one leader-only
    python scripts/run_jury.py --lanes 3            # the full plan (resumes where it stopped)

Two arms, both calling JuryJudge.judge(question, text) on the same items:

    jury   every item once, normal consensus (leader + validators, strict_eq on the label)
    solo   a stratified subset once more with leader_only=True: one model, no validators.
           This is the on-chain price and latency of asking a single model.

Each lane is its own throw-away account and its own deployment, so lanes run in parallel without
nonce clashes. Jobs are shuffled with a fixed seed so both arms are spread over the whole run.

Every sent transaction is appended to data/runs.jsonl; jobs already there are skipped, so the
script can be stopped and restarted. Keys live OUTSIDE the repository in GLKIT_KEYS (default
~/.config/glkit/keys.json) under the role names "juryvs-<lane>" and are never printed.

Rate limit: studionet allows 300 requests a minute shared by everyone using this kit's agents.
Receipt polling is spaced (5 s), and any JSON-RPC error -32029 (rate limited) backs off
exponentially. A hard cap (--max-tx, default 140) stops the run before the 150-transaction budget.

Needs genlayer-py >= 0.19 (tested 0.19.2).
"""
import argparse
import hashlib
import json
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
DEPLOY = os.path.join(DATA, "deployments.json")
ITEMS = os.path.join(DATA, "items.jsonl")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = os.path.join(ROOT, "contracts", "jury_judge.py")
SEED = 20261204
SOLO_PER_TYPE = 8
LOCK = threading.Lock()
SENT = {"n": 0}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def load_items():
    return [json.loads(x) for x in open(ITEMS)]


def plan(items):
    """jury: every item; solo: the first SOLO_PER_TYPE items of each type in the corpus's own
    stable order (which is already pseudo-random and balanced enough to be a fair subset)."""
    jobs = [{"job": f"jury|{i['id']}", "arm": "jury", "item": i["id"]} for i in items]
    per = {}
    for i in items:
        if per.get(i["type"], 0) < SOLO_PER_TYPE:
            per[i["type"]] = per.get(i["type"], 0) + 1
            jobs.append({"job": f"solo|{i['id']}", "arm": "solo", "item": i["id"]})
    random.Random(SEED).shuffle(jobs)
    return jobs


def rate_limited(e):
    s = str(e)
    return "-32029" in s or "rate limit" in s.lower() or "429" in s


def retry(fn, tries=8, wait=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                       # studionet RPC hiccups are transient
            if i == tries - 1 or "reverted" in str(e):   # a revert is not transient: do not resend
                raise
            delay = wait * (2 ** i if rate_limited(e) else 1)
            print("  retry in %ds: %s" % (delay, str(e)[:90]), flush=True)
            time.sleep(min(delay, 300))


def key_for(role):
    from eth_account import Account
    with LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            with open(KEYS, "w") as f:
                json.dump(keys, f)
            os.chmod(KEYS, 0o600)
        return keys[role]


class Lane:
    def __init__(self, idx, max_tx):
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        self.idx, self.max_tx = idx, max_tx
        self.role = f"juryvs-{idx}"
        acct = create_account(key_for(self.role))
        self.addr = acct.address
        self.c = create_client(chain=studionet, account=acct)
        try:
            self.c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print(f"lane {idx} fund:", str(e)[:80], flush=True)

    def take(self):
        with LOCK:
            if SENT["n"] >= self.max_tx:
                return False
            SENT["n"] += 1
            return True

    def contract(self):
        with LOCK:
            dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
        if self.role in dep:
            return dep[self.role]["address"]
        if not self.take():
            raise SystemExit("transaction cap reached before deployment")
        src = open(CONTRACT).read()
        h = retry(lambda: self.c.deploy_contract(code=src, args=[], fees=self.c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=5000, retries=120)))
        addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        with LOCK:
            dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
            dep[self.role] = {"address": addr, "deploy_tx": h, "sender": self.addr, "at": now(),
                              "result": str(r.get("result_name")),
                              "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
            with open(DEPLOY, "w") as f:
                json.dump(dep, f, indent=1)
        print(f"lane {self.idx} deployed {addr} {r.get('result_name')}", flush=True)
        return addr

    def run(self, jobs, items):
        addr = self.contract()
        for job in jobs:
            if not self.take():
                print(f"lane {self.idx}: transaction cap reached", flush=True)
                return
            it = items[job["item"]]
            sent = now()
            t0 = time.time()
            try:
                h = retry(lambda: self.c.write_contract(
                    address=addr, function_name="judge", args=[it["question"], it["text"]],
                    leader_only=(job["arm"] == "solo"), fees=self.c.estimate_transaction_fees()))
                h = h if isinstance(h, str) else h.hex()
            except Exception as e:
                self.log(dict(job, lane=self.idx, contract=addr, sent_at=sent, send_error=str(e)[:200]))
                continue
            rec = dict(job, lane=self.idx, contract=addr, tx=h, sent_at=sent)
            try:
                r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
                    transaction_hash=h, wait_until="decided", interval=5000, retries=120)))
                rec["decided_wall_s"] = round(time.time() - t0, 1)
                rec["result_name"] = str(r.get("result_name"))
            except Exception as e:
                rec["wait_error"] = str(e)[:200]
            self.log(rec)

    def log(self, rec):
        with LOCK:
            with open(RUNS, "a") as f:
                f.write(json.dumps(rec) + "\n")
        print(f"[{self.idx}] {rec['job']:<24} {rec.get('result_name') or rec.get('wait_error') or rec.get('send_error')} "
              f"{rec.get('decided_wall_s', '')}s {rec.get('tx', '')[:12]}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lanes", type=int, default=3)
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--redo", default="", help="comma-separated item ids to send again in both arms they "
                    "were sent in (job '<arm>-redo|<id>'); used once, for the two items whose first calls "
                    "failed the contract's input check")
    ap.add_argument("--max-tx", type=int, default=140, help="hard cap on transactions sent, deployments included")
    a = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    items = {i["id"]: i for i in load_items()}
    done, sent_before = set(), 0
    if os.path.exists(RUNS):
        for line in open(RUNS):
            r = json.loads(line)
            if r.get("tx"):
                done.add(r["job"])
                sent_before += 1
    if os.path.exists(DEPLOY):
        sent_before += len(json.load(open(DEPLOY)))
    SENT["n"] = sent_before
    first = next(iter(items))
    if a.pilot:
        jobs = [{"job": f"pilot-jury|{first}", "arm": "jury", "item": first},
                {"job": f"pilot-solo|{first}", "arm": "solo", "item": first}]
        a.lanes = 1
    elif a.redo:
        want = set(a.redo.split(","))
        jobs = [{"job": f"{j['arm']}-redo|{j['item']}", "arm": j["arm"], "item": j["item"]}
                for j in plan(list(items.values())) if j["item"] in want]
    else:
        jobs = plan(list(items.values()))
    jobs = [j for j in jobs if j["job"] not in done]
    if a.limit:
        jobs = jobs[:a.limit]
    print(f"{len(jobs)} jobs to send over {a.lanes} lanes; {sent_before} transactions already sent", flush=True)
    lanes = [Lane(i, a.max_tx) for i in range(a.lanes)]
    queues = [jobs[i::a.lanes] for i in range(a.lanes)]
    ts = [threading.Thread(target=lane.run, args=(q, items)) for lane, q in zip(lanes, queues)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print("finished", now(), flush=True)


if __name__ == "__main__":
    sys.exit(main())
