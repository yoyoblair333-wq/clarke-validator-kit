#!/usr/bin/env python3
"""
Send the execution benchmark to GenLayer studionet.

    python scripts/run_bench.py                 # full plan (resumable)
    python scripts/run_bench.py --limit 20      # first 20 jobs of the plan only

Four "main" lanes each deploy their own ExecBench and work through their share of the shuffled
plan; a fifth "fat" lane deploys one more ExecBench, fills it with 2,000 TreeMap entries and a
256 KB string, then runs the state-size cells and the padded deploys. Lanes are separate
throw-away accounts, so they run in parallel without nonce clashes.

Every transaction is appended to data/runs.jsonl as soon as it is decided (or fails). Jobs that
already have a hash there are skipped, so the script can be stopped and restarted. Keys live
OUTSIDE the repository in GLKIT_KEYS (default ~/.config/glkit/keys.json), roles "xbench-*",
and are never printed. Fees: the SDK's static estimate (`estimate_transaction_fees()`, the
deposit `genlayer deploy` / `write` send without flags); the charge depends on what is consumed,
not on the deposit (see ../fee-estimate-accuracy).

Needs genlayer-py >= 0.19 (tested 0.19.2).
"""
import argparse
import hashlib
import json
import os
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
import plan  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
DEPLOY = os.path.join(DATA, "deployments.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = os.path.join(ROOT, "contracts", "exec_bench.py")
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def retry(fn, tries=8, wait=8):
    """Studionet's RPC is shared (300 requests/min): back off harder on -32029 rate limits."""
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            s = str(e)
            if i == tries - 1:
                raise
            slow = "32029" in s or "rate" in s.lower() or "429" in s
            print("  retry:", s[:100], flush=True)
            time.sleep(wait * (4 if slow else 1) + i * 3)


def key_for(role):
    with LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".tmp"
            json.dump(keys, open(tmp, "w"))
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return keys[role]


def padded_source(pad_bytes):
    """The same contract followed by a comment block of pad_bytes bytes (code size only)."""
    src = open(CONTRACT).read()
    if not pad_bytes:
        return src
    line = "# " + "padding-for-the-deploy-size-cell-" * 3 + "\n"
    body = (line * (pad_bytes // len(line) + 1))[:pad_bytes]
    return src + "\n" + body[: body.rfind("\n") + 1]


def log(rec):
    with LOCK:
        with open(RUNS, "a") as f:
            f.write(json.dumps(rec) + "\n")
    print(f"[{rec.get('lane')}] {rec['job']:<22} {rec.get('result_name') or rec.get('wait_error') or rec.get('send_error')} "
          f"{rec.get('decided_wall_s', '')}s {str(rec.get('tx', ''))[:12]}", flush=True)


class Lane:
    def __init__(self, name):
        self.name = name
        self.role = f"xbench-{name}"
        acct = create_account(key_for(self.role))
        self.addr = acct.address
        self.c = create_client(chain=studionet, account=acct)
        try:
            retry(lambda: self.c.fund_account(acct.address, 10 ** 21), tries=3)
        except Exception as e:
            print(f"lane {name} fund:", str(e)[:80], flush=True)
        self.contract = None

    def _wait(self, h):
        return dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=4000, retries=250)))

    def deploy(self, job, pad=0, register=True):
        src = padded_source(pad)
        t0 = time.time()
        sent = now()
        rec = {"job": job["job"], "cell": job["cell"], "rep": job.get("rep", 0), "lane": self.name,
               "method": "__deploy__", "code_bytes": len(src.encode()), "sent_at": sent,
               "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        try:
            h = retry(lambda: self.c.deploy_contract(code=src, args=[], fees=self.c.estimate_transaction_fees()))
            h = h if isinstance(h, str) else h.hex()
        except Exception as e:
            rec["send_error"] = str(e)[:200]
            log(rec)
            return None
        rec["tx"] = h
        try:
            r = self._wait(h)
            rec["decided_wall_s"] = round(time.time() - t0, 1)
            rec["result_name"] = str(r.get("result_name"))
            addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
            rec["contract"] = addr
        except Exception as e:
            rec["wait_error"] = str(e)[:200]
            addr = None
        log(rec)
        if register and addr:
            with LOCK:
                dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
                dep[self.role] = {"address": addr, "deploy_tx": h, "sender": self.addr, "at": sent,
                                  "result": rec.get("result_name"), "source_sha256": rec["source_sha256"]}
                json.dump(dep, open(DEPLOY, "w"), indent=1)
        return addr

    def ensure_contract(self):
        with LOCK:
            dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
        if self.role in dep and dep[self.role].get("address"):
            self.contract = dep[self.role]["address"]
        else:
            self.contract = self.deploy({"job": f"deploy_base|{self.name}", "cell": "deploy_base"})
        return self.contract

    def call(self, job, method, args):
        a = [plan.expand_arg(x) for x in args]
        rec = {"job": job["job"], "cell": job["cell"], "rep": job.get("rep", 0), "lane": self.name,
               "contract": self.contract, "method": method,
               "args": [x if not (isinstance(x, str) and len(x) > 64) else f"<{len(x)} chars>" for x in a],
               "arg_chars": sum(len(x) for x in a if isinstance(x, str))}
        fees = self.c.estimate_transaction_fees()
        if method == "emit_self":
            try:      # the targeted estimate may carry message allocations; fall back to static
                fees = self.c.estimate_transaction_fees_for_write(address=self.contract, function_name=method, args=a)
                rec["fee_mode"] = "targeted"
            except Exception as e:
                rec["fee_mode"] = "static (targeted failed: " + str(e)[:80] + ")"
        t0 = time.time()
        rec["sent_at"] = now()
        try:
            h = retry(lambda: self.c.write_contract(address=self.contract, function_name=method, args=a, fees=fees))
            h = h if isinstance(h, str) else h.hex()
        except Exception as e:
            rec["send_error"] = str(e)[:300]
            log(rec)
            return
        rec["tx"] = h
        try:
            r = self._wait(h)
            rec["decided_wall_s"] = round(time.time() - t0, 1)
            rec["result_name"] = str(r.get("result_name"))
        except Exception as e:
            rec["wait_error"] = str(e)[:200]
        log(rec)

    def run(self, jobs, done):
        if not self.ensure_contract():
            print(f"lane {self.name}: no contract, stopping", flush=True)
            return
        if self.name == "fat" and "fat_fill" not in done:
            self.call({"job": "fat_fill", "cell": "fat_fill"}, "fill", [plan.FAT_FILL["k"], plan.FAT_FILL["n"]])
        for job in jobs:
            spec = plan.CELLS[job["cell"]]
            if spec["method"] == "__deploy__":
                self.deploy(job, pad=spec["args"][0], register=False)
            else:
                self.call(job, spec["method"], spec["args"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lanes", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    done = set()
    if os.path.exists(RUNS):
        for line in open(RUNS):
            r = json.loads(line)
            if r.get("tx"):
                done.add(r["job"])
    jobs = [j for j in plan.jobs() if j["job"] not in done]
    if a.limit:
        jobs = jobs[:a.limit]
    fat = [j for j in jobs if plan.CELLS[j["cell"]].get("lane") == "fat"]
    main_jobs = [j for j in jobs if plan.CELLS[j["cell"]].get("lane") != "fat"]
    print(f"{len(main_jobs)} main jobs over {a.lanes} lanes, {len(fat)} fat-lane jobs", flush=True)
    lanes = [Lane(f"main{i}") for i in range(a.lanes)]
    queues = [main_jobs[i::a.lanes] for i in range(a.lanes)]
    work = list(zip(lanes, queues))
    if fat or "fat_fill" not in done:
        work.append((Lane("fat"), fat))
    ts = [threading.Thread(target=l.run, args=(q, done)) for l, q in work]
    for t in ts:
        t.start()
        time.sleep(2)
    for t in ts:
        t.join()
    print("finished", now(), flush=True)


if __name__ == "__main__":
    main()
