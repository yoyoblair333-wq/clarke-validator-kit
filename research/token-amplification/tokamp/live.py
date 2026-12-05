"""Send the plan to studionet, one transaction at a time (resumable), then collect the receipts.

    /tmp/glv/bin/python -m tokamp.live send [--limit N] [--reserve]
    /tmp/glv/bin/python -m tokamp.live collect [--wait]

`send` appends one line per transaction to data/runs.jsonl as soon as it is decided; jobs that
already have a hash there are skipped. A hard cap (plan.TX_CAP, 40) counts every transaction ever
sent, the deploy included. `collect` stores each FINALIZED transaction exactly as
eth_getTransactionByHash returned it in data/raw_transactions.jsonl.gz (the input of both
tokamp.analyze and the independent verify.py). Needs genlayer-py >= 0.19 (tested 0.19.2).
"""
import argparse
import gzip
import json
import os
import time
from datetime import datetime, timezone

from tokamp import net, plan

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
DEPLOY = os.path.join(DATA, "deployment.json")
RAW = os.path.join(DATA, "raw_transactions.jsonl.gz")
CONTRACT = os.path.join(HERE, "contracts", "tok_amp.py")
FINAL = ("FINALIZED", "CANCELED")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def runs():
    if not os.path.exists(RUNS):
        return []
    return [json.loads(l) for l in open(RUNS) if l.strip()]


def log(rec):
    with open(RUNS, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"{rec['job']:<16} {rec.get('result_name') or rec.get('wait_error') or rec.get('send_error')} "
          f"{rec.get('decided_wall_s', '')}s {str(rec.get('tx', ''))[:12]}", flush=True)


def retry(fn, tries=6, wait=15):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:120], flush=True)
            time.sleep(wait + 5 * i)


class Sender:
    def __init__(self):
        self.t = net.install_throttle()
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        acct = net.account()
        self.addr = acct.address
        self.c = create_client(chain=studionet, account=create_account(acct.key.hex()))
        dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
        if dep.get("sender") != self.addr:
            try:
                self.c.fund_account(self.addr, 10 ** 21)
            except Exception as e:                      # Studio funds on request; not fatal
                print("fund:", str(e)[:80])

    def sent_count(self):
        return sum(1 for r in runs() if r.get("tx"))

    def cap(self):
        if self.sent_count() >= plan.TX_CAP:
            raise SystemExit(f"transaction cap {plan.TX_CAP} reached")

    def wait(self, h):
        return dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=8000, retries=200)))

    def contract(self):
        dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
        if dep.get("address"):
            return dep["address"]
        self.cap()
        src = open(CONTRACT).read()
        rec = {"job": "deploy", "cell": "deploy", "rep": 0, "method": "__deploy__", "sent_at": now()}
        t0 = time.time()
        h = retry(lambda: self.c.deploy_contract(code=src, args=[], fees=self.c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        rec["tx"] = h
        r = self.wait(h)
        rec["decided_wall_s"] = round(time.time() - t0, 1)
        rec["result_name"] = str(r.get("result_name"))
        addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        log(rec)
        import hashlib
        json.dump({"address": addr, "deploy_tx": h, "sender": self.addr, "at": rec["sent_at"],
                   "source_sha256": hashlib.sha256(src.encode()).hexdigest()}, open(DEPLOY, "w"), indent=1)
        return addr

    def call(self, addr, job, method, args):
        self.cap()
        rec = {"job": job["job"], "cell": job["cell"], "rep": job["rep"], "contract": addr,
               "method": method, "args": args, "sent_at": now()}
        t0 = time.time()
        try:
            h = retry(lambda: self.c.write_contract(address=addr, function_name=method, args=args,
                                                    fees=self.c.estimate_transaction_fees()))
            h = h if isinstance(h, str) else h.hex()
        except Exception as e:
            rec["send_error"] = str(e)[:300]
            log(rec)
            return
        rec["tx"] = h
        try:
            r = self.wait(h)
            rec["decided_wall_s"] = round(time.time() - t0, 1)
            rec["result_name"] = str(r.get("result_name"))
        except Exception as e:
            rec["wait_error"] = str(e)[:200]
        log(rec)


def send(limit=0, reserve=False):
    os.makedirs(DATA, exist_ok=True)
    s = Sender()
    addr = s.contract()
    done = {r["job"] for r in runs() if r.get("tx")}
    if reserve:
        todo = [{"job": f"{c}|{i}", "cell": c, "rep": i} for c, v in plan.RESERVE.items() for i in range(v[2])]
        cells = plan.RESERVE
    else:
        todo = plan.jobs()
        cells = plan.CELLS
    todo = [j for j in todo if j["job"] not in done]
    if limit:
        todo = todo[:limit]
    print(f"{len(todo)} jobs to send; {s.sent_count()} transactions sent so far; cap {plan.TX_CAP}", flush=True)
    for j in todo:
        method, args, _ = cells[j["cell"]]
        s.call(addr, j, method, list(args))
    print("finished", now(), "requests in this run:", s.t.count, flush=True)


def load_raw():
    out = {}
    if os.path.exists(RAW):
        with gzip.open(RAW, "rt") as f:
            for line in f:
                t = json.loads(line)
                out[t["hash"].lower()] = t
    return out


def collect(wait=False):
    store = load_raw()
    pending = []
    for r in runs():
        h = (r.get("tx") or "").lower()
        if not h or h in store:
            continue
        while True:
            t = net.rpc("eth_getTransactionByHash", [h])
            if t and t.get("status") in FINAL:
                store[h] = t
                break
            if not wait:
                pending.append(h)
                break
            time.sleep(20)
    tmp = RAW + ".tmp"
    with gzip.open(tmp, "wt") as f:
        for h in sorted(store):
            f.write(json.dumps(store[h], separators=(",", ":"), sort_keys=True) + "\n")
    os.replace(tmp, RAW)
    print(f"{len(store)} finalized transactions stored; {len(pending)} not final yet")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["send", "collect"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--reserve", action="store_true")
    ap.add_argument("--wait", action="store_true")
    a = ap.parse_args()
    if a.cmd == "send":
        send(a.limit, a.reserve)
    else:
        collect(a.wait)


if __name__ == "__main__":
    main()
