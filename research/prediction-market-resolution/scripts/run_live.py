#!/usr/bin/env python3
"""Live run on GenLayer studionet: every question in data/questions.json through MarketResolver.

    python scripts/run_live.py [--dry-run] [--senders 3] [--only d01,d02] [--repeat TAG]

At most TX_BUDGET (80) transactions in all, counted from the run log. One deployment, then one
`resolve` transaction per question, sent by up to three throw-away senders in parallel (one
transaction in flight per sender), receipts polled every 8 s. All JSON-RPC goes through
pmr.chain.rpc: paced to at most ~170 requests/minute for this whole process and backing off on
-32029 (studionet's shared 300 requests/minute limit). Resumable: data/run_log.json records every
finished step and a restart skips it. Keys: GLKIT_KEYS (default ~/.config/glkit/keys.json), roles
"pmr-deploy", "pmr-s0".."pmr-s2"; never printed. The exact arguments sent are logged per step,
so the record does not depend on later edits to questions.json.
"""
import argparse
import hashlib
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pmr.chain import client, rpc  # noqa: E402

LOG = os.path.join(ROOT, "data", "run_log.json")
TXDIR = os.path.join(ROOT, "data", "tx")
TX_BUDGET = 80
MAX_ROTATIONS = 3
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
_lock = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    return json.load(open(LOG)) if os.path.exists(LOG) else {"network": "studionet", "chain_id": 61999, "steps": []}


def save(d):
    tmp = LOG + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, LOG)


def trim(tx):
    """Keep what the analysis needs; drop contract code and bulky blobs."""
    t = dict(tx)
    for k in ("data", "calldata", "contract_snapshot", "raw", "contract_state"):
        t.pop(k, None)
    ch = t.get("consensus_history") or {}
    for cr in ch.get("consensus_results") or []:
        for side in ([cr.get("leader_result")] if isinstance(cr.get("leader_result"), dict) else (cr.get("leader_result") or [])) \
                + list(cr.get("validator_results") or []):
            if isinstance(side, dict):
                for k in ("contract_state", "pending_transactions", "node_config", "genvm_result", "calldata"):
                    side.pop(k, None)
    return t


def wait(h, limit=1800):
    t0 = time.time()
    while True:
        time.sleep(8)
        t = rpc("eth_getTransactionByHash", [h])
        if t.get("status") in DONE or time.time() - t0 > limit:
            return t, round(time.time() - t0, 1)


class Runner:
    def __init__(self, dry):
        self.dry = dry
        self.d = load()

    def n_tx(self):
        return sum(1 for s in self.d["steps"] if s.get("tx"))

    def step(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def record(self, step, tx):
        os.makedirs(TXDIR, exist_ok=True)
        with open(os.path.join(TXDIR, step["tx"] + ".json"), "w") as f:
            json.dump(trim(tx), f, indent=1, default=str)
        with _lock:
            self.d["steps"].append(step)
            self.d.get("pending", {}).pop(step["name"], None)
            save(self.d)

    def send(self, c, name, fn, extra):
        with _lock:
            if self.step(name):
                return self.step(name)
            if self.n_tx() + len(getattr(self, "inflight", ())) >= TX_BUDGET:
                print("budget reached; skip", name, flush=True)
                return None
            self.inflight = getattr(self, "inflight", set()) | {name}
        try:
            pend = self.d.get("pending", {}).get(name)
            if pend and not self.dry:
                tx, waited = wait(pend["tx"])
                step = dict(pend["extra"], name=name, tx=pend["tx"], sent_at=pend["sent_at"], resumed=True,
                            decided_after_s=None, status=tx.get("status"), result_name=tx.get("result_name"),
                            polled_at=now())
                self.record(step, tx)
                print(f"{name} (resumed): {tx.get('status')}", flush=True)
                return step
            if self.dry:
                print("would send", name, json.dumps(extra)[:140])
                return None
            h = None
            for i in range(6):
                try:
                    h = fn()
                    break
                except Exception as e:
                    print("  retry send", name, str(e)[:120], flush=True)
                    time.sleep(15 * (i + 1))
            if h is None:
                return None
            h = h if isinstance(h, str) else h.hex()
            sent = now()
            with _lock:
                self.d.setdefault("pending", {})[name] = {"tx": h, "sent_at": sent, "extra": extra}
                save(self.d)
            t0 = time.time()
            tx, waited = wait(h)
            step = dict(extra, name=name, tx=h, sent_at=sent, decided_after_s=waited, status=tx.get("status"),
                        result_name=tx.get("result_name"), polled_at=now())
            self.record(step, tx)
            print(f"{name}: {tx.get('status')} {tx.get('result_name')} {waited}s", flush=True)
            return step
        finally:
            with _lock:
                self.inflight.discard(name)

    def deploy(self, name="deploy"):
        s = self.step(name)
        if s:
            return s["address"]
        c, acct = client("pmr-deploy")
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80])
        src = open(os.path.join(ROOT, "contracts", "market_resolver.py")).read()
        st = self.send(c, name, lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
                       {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        if self.dry:
            return "0xDRY"
        tx = json.load(open(os.path.join(TXDIR, st["tx"] + ".json")))
        addr = tx.get("to_address") or (tx.get("data") or {}).get("contract_address")
        with _lock:
            st["address"] = addr
            save(self.d)
        return addr


def worker(run, role, addr, queue, tag):
    """One sender: takes questions off the shared queue, one transaction in flight at a time."""
    if run.dry:
        c = None
    else:
        c, acct = client(role)
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80])
    while True:
        with _lock:
            if not queue:
                return
            q = queue.pop(0)
            fresh = {x["qid"]: x for x in json.load(open(os.path.join(ROOT, "data", "questions.json")))}
            q = fresh.get(q["qid"], q)
        name = f"resolve_{q['qid']}{tag}"
        args = [q["qid"] + tag.replace("_", "-"), q["question"], q["rules"], q["deadline"], json.dumps(q["evidence"])]
        run.send(c, name, lambda: c.write_contract(address=addr, function_name="resolve", args=args,
                                                   consensus_max_rotations=MAX_ROTATIONS,
                                                   fees=c.estimate_transaction_fees()),
                 {"qid": q["qid"], "repeat": tag or None, "args": args, "sender_role": role, "method": "resolve",
                  "contract": addr})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--senders", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--repeat", default="", help="tag for a second pass over --only (e.g. r2)")
    ap.add_argument("--deploy-as", default="deploy", help="deploy step name; a new name deploys the current contract again")
    a = ap.parse_args()
    run = Runner(a.dry_run)
    addr = run.deploy(a.deploy_as)
    qs = json.load(open(os.path.join(ROOT, "data", "questions.json")))
    if a.only:
        keep = a.only.split(",")
        qs = [q for q in qs if q["qid"] in keep]
    tag = ("_" + a.repeat) if a.repeat else ""
    order = {"clean": 0, "control_unrelated": 1, "control_stale": 1}
    qs = sorted(qs, key=lambda q: (order.get(q["cls"], 2), q["rules_src"] == "generic", q["qid"]))
    queue = [q for q in qs if not run.step(f"resolve_{q['qid']}{tag}")]
    from pmr.chain import account
    for i in range(a.senders):
        account(f"pmr-s{i}")
    ts = [threading.Thread(target=worker, args=(run, f"pmr-s{i}", addr, queue, tag)) for i in range(a.senders)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    with _lock:
        run.d["transactions"] = run.n_tx()
        run.d["updated_at"] = now()
        save(run.d)
    print("done:", run.n_tx(), "transactions")


if __name__ == "__main__":
    main()
