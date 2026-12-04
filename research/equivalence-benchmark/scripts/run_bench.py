#!/usr/bin/env python3
"""
Send the benchmark transactions to GenLayer studionet.

    python scripts/run_bench.py --lanes 4 --reps 3          # full plan
    python scripts/run_bench.py --pilot                     # one tx per task x principle

Each lane is its own throw-away account and its own deployed EqBench, so lanes run in parallel
without nonce clashes. Jobs are interleaved (rep-major, then shuffled with a fixed seed) so every
principle is sampled across the whole run, not in one block of time.

Every sent transaction is appended to data/runs.jsonl (job, tx hash, local send / decided wall
clock). Resumable: jobs already in that file are skipped. Keys live OUTSIDE the repository in
GLKIT_KEYS (default ~/.config/glkit/keys.json) and are never printed.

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

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import corpus  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
DEPLOY = os.path.join(DATA, "deployments.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = os.path.join(ROOT, "contracts", "eq_bench.py")

PRINCIPLES = {
    "price": ["strict", "strict_canonical", "custom", "comparative", "noncomparative"],
    "classify": ["strict", "comparative", "noncomparative"],
    "summarize": ["strict", "custom", "comparative", "noncomparative"],
    "extract": ["strict", "strict_canonical", "custom", "comparative", "noncomparative"],
}
ITEMS = {"price": [{"id": "btc"}], "classify": corpus.CLASSIFY,
         "summarize": corpus.SUMMARY, "extract": corpus.EXTRACT}
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def retry(fn, tries=6, wait=10):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                       # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:100], flush=True)
            time.sleep(wait)


def key_for(role):
    with LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        return keys[role]


RUNS_PER_ITEM = {"price": 12, "classify": 3, "summarize": 4, "extract": 4}   # = 12 per cell per rep


def plan(reps):
    """Every task x principle cell gets 12 runs per rep, spread evenly over the task's items."""
    jobs = []
    rnd = random.Random(20261203)
    for rep in range(reps):
        block = []
        for task, ps in PRINCIPLES.items():
            items = ITEMS[task]
            k = RUNS_PER_ITEM[task]
            for p in ps:
                for it in items:
                    for j in range(k):
                        block.append({"job": f"{task}|{p}|{it['id']}|{rep}.{j}",
                                      "task": task, "principle": p, "item": it["id"]})
        rnd.shuffle(block)              # each rep completes before the next starts
        jobs += block
    return jobs


def args_for(job):
    if job["task"] == "price":
        return [job["principle"]]
    it = next(x for x in ITEMS[job["task"]] if x["id"] == job["item"])
    return [it["text"], job["principle"]]


class Lane:
    def __init__(self, idx):
        self.idx = idx
        self.role = f"eqbench-{idx}"
        acct = create_account(key_for(self.role))
        self.addr = acct.address
        self.c = create_client(chain=studionet, account=acct)
        try:
            self.c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print(f"lane {idx} fund:", str(e)[:80], flush=True)

    def contract(self):
        with LOCK:
            dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
        if self.role in dep:
            return dep[self.role]["address"]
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
            json.dump(dep, open(DEPLOY, "w"), indent=1)
        print(f"lane {self.idx} deployed {addr} {r.get('result_name')}", flush=True)
        return addr

    def run(self, jobs):
        addr = self.contract()
        for job in jobs:
            fn, a = job["task"], args_for(job)
            sent = now()
            t0 = time.time()
            try:
                h = retry(lambda: self.c.write_contract(
                    address=addr, function_name=fn, args=a, fees=self.c.estimate_transaction_fees()))
                h = h if isinstance(h, str) else h.hex()
            except Exception as e:
                rec = dict(job, lane=self.idx, contract=addr, sent_at=sent, send_error=str(e)[:200])
                self.log(rec)
                continue
            rec = dict(job, lane=self.idx, contract=addr, tx=h, sent_at=sent)
            try:
                r = dict(self.c.wait_for_transaction_receipt(
                    transaction_hash=h, wait_until="decided", interval=3000, retries=200))
                rec["decided_wall_s"] = round(time.time() - t0, 1)
                rec["result_name"] = str(r.get("result_name"))
            except Exception as e:
                rec["wait_error"] = str(e)[:200]
            self.log(rec)

    def log(self, rec):
        with LOCK:
            with open(RUNS, "a") as f:
                f.write(json.dumps(rec) + "\n")
        print(f"[{self.idx}] {rec['job']:<40} {rec.get('result_name') or rec.get('wait_error') or rec.get('send_error')} "
              f"{rec.get('decided_wall_s', '')}s {rec.get('tx', '')[:12]}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lanes", type=int, default=4)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    done = set()
    if os.path.exists(RUNS):
        for line in open(RUNS):
            r = json.loads(line)
            if r.get("tx"):
                done.add(r["job"])
    if a.pilot:
        jobs = [{"job": f"pilot|{t}|{p}", "task": t, "principle": p, "item": ITEMS[t][0]["id"]}
                for t, ps in PRINCIPLES.items() for p in ps]
    else:
        jobs = plan(a.reps)
    jobs = [j for j in jobs if j["job"] not in done]
    if a.limit:
        jobs = jobs[:a.limit]
    print(f"{len(jobs)} jobs to send over {a.lanes} lanes", flush=True)
    lanes = [Lane(i) for i in range(a.lanes)]
    queues = [jobs[i::a.lanes] for i in range(a.lanes)]
    ts = [threading.Thread(target=l.run, args=(q,)) for l, q in zip(lanes, queues)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print("finished", now(), flush=True)


if __name__ == "__main__":
    main()
