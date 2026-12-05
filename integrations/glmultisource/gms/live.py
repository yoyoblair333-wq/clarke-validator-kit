"""Resumable studionet runner for glmultisource (hard cap: 89 transactions, counted from the run log).

    /tmp/glv/bin/python -m gms.live probe         deploy SourceProbe, send the source probe (data/probe/)
    /tmp/glv/bin/python -m gms.live deploy        deploy MultiSourceResolver twice (arm instances A and B)
    /tmp/glv/bin/python -m gms.live run           both arms over the 38 markets, in parallel, same order
    /tmp/glv/bin/python -m gms.live refresh       re-read every resolve transaction (after finality)

Every finished step is recorded in data/run_log.json and never re-sent; a transaction that was sent but
not yet read is resumed from its hash. Raw receipts: data/tx/<hash>.json (contract code dropped).
"""
import argparse
import hashlib
import json
import os
import random
import sys
import threading
import time

from . import DATA, ROOT
from .chain import client, dump, now, readable, returned_value, rpc

RUN = os.path.join(DATA, "run_log.json")
TXDIR = os.path.join(DATA, "tx")
CAP = 89
MAX_ROTATIONS = 3
_lock = threading.Lock()
_send_lock = threading.Lock()   # one sender key: submissions one at a time so nonces never collide


def trim(tx):
    t = dict(tx)
    for k in ("data", "calldata", "contract_snapshot", "raw", "contract_state"):
        t.pop(k, None)
    ch = t.get("consensus_history") or {}
    for cr in ch.get("consensus_results") or []:
        lr = cr.get("leader_result")
        sides = (lr if isinstance(lr, list) else [lr]) + list(cr.get("validator_results") or [])
        for side in sides:
            if isinstance(side, dict):
                for k in ("contract_state", "pending_transactions", "genvm_result", "calldata"):
                    side.pop(k, None)
    return t


class Runner:
    def __init__(self):
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "network": "studionet", "chain_id": 61999, "api": "https://studio.genlayer.com/api", "cap": CAP,
            "steps": []}
        self.c, acct = client()
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:  # noqa: BLE001
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        with _lock:
            dump(RUN, self.d)

    def n_tx(self):
        return sum(1 for s in self.d["steps"] if s.get("tx"))

    def step(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def send(self, name, fn, extra):
        with _lock:
            s = self.step(name)
            if s and s.get("decided_at"):
                return s
            if s is None:
                if self.n_tx() >= CAP:
                    raise SystemExit(f"transaction cap {CAP} reached")
                s = dict(extra, name=name, reserved_at=now())
                self.d["steps"].append(s)
                fresh = True
            else:
                fresh = not s.get("tx")
        if fresh:
            h = None
            for i in range(5):
                try:
                    with _send_lock:
                        h = fn()
                        time.sleep(3)
                    break
                except Exception as e:  # noqa: BLE001
                    print("  retry send", name, str(e)[:160], flush=True)
                    time.sleep(20 * (i + 1))
            if h is None:
                with _lock:
                    self.d["steps"].remove(s)
                self.save()
                return None
            h = h if isinstance(h, str) else h.hex()
            h = h if h.startswith("0x") else "0x" + h
            with _lock:
                s["tx"], s["sent_at"] = h, now()
            self.save()
        tx = self.wait(s["tx"])
        dump(os.path.join(TXDIR, s["tx"] + ".json"), trim(tx))
        with _lock:
            s.update({"status": tx.get("status_name") or tx.get("status"),
                      "result": tx.get("result_name"), "rotations": tx.get("rotation_count"),
                      "decided_at": now()})
            if extra.get("method") == "deploy":
                s["contract"] = tx.get("to_address") or (tx.get("data") or {}).get("contract_address")
        self.save()
        print(name, s.get("status"), s.get("result"), str(returned_value(tx))[:120], flush=True)
        return s

    def wait(self, h, limit=2400):
        t0 = time.time()
        done = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
        while True:
            time.sleep(10)
            try:
                t = rpc("eth_getTransactionByHash", [h])
            except RuntimeError as e:
                print("  poll:", str(e)[:100], flush=True)
                continue
            if (t or {}).get("status") in done or time.time() - t0 > limit:
                return readable(t)

    def deploy(self, name, path):
        src = open(path).read()
        s = self.send(name, lambda: self.c.deploy_contract(code=src, args=[],
                                                          fees=self.c.estimate_transaction_fees()),
                      {"method": "deploy", "source": os.path.relpath(path, ROOT),
                       "source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        return s and s.get("contract")

    def write(self, name, addr, fn, args, extra, rotations=MAX_ROTATIONS):
        return self.send(name, lambda: self.c.write_contract(address=addr, function_name=fn, args=args,
                                                             consensus_max_rotations=rotations,
                                                             fees=self.c.estimate_transaction_fees()),
                         dict(extra, method=fn, contract=addr, args=args))


# ------------------------------------------------------------------ probe
def probe_plan():
    return json.load(open(os.path.join(DATA, "probe", "probe_plan.json")))


def do_probe(which):
    run = Runner()
    addr = run.deploy("deploy_probe", os.path.join(ROOT, "contracts", "source_probe.py"))
    p = probe_plan()[which]
    s = run.write(which, addr, "probe", [json.dumps(p["urls"]), json.dumps(p["heads"])], {"arm": None},
                  rotations=0)
    tx = json.load(open(os.path.join(TXDIR, s["tx"] + ".json")))
    dump(os.path.join(DATA, "probe", which + "_result.json"), returned_value(tx))


# ------------------------------------------------------------------ resolve
def do_deploy():
    run = Runner()
    srcs = json.load(open(os.path.join(DATA, "sources.json")))
    path = os.path.join(ROOT, "contracts", "multisource_resolver.py")
    with _lock:
        run.d["sources_sha256"] = hashlib.sha256(open(os.path.join(DATA, "sources.json"), "rb").read()).hexdigest()
        run.d["sources_pinned_at"] = run.d.get("sources_pinned_at") or now()
        run.d["prereg_sha256"] = hashlib.sha256(open(os.path.join(DATA, "prereg.json"), "rb").read()).hexdigest()
    run.save()
    a = run.deploy("deploy_A", path)
    b = run.deploy("deploy_B", path)
    print("instances", a, b, "markets", len(srcs["markets"]))


def market_order():
    ids = sorted(json.load(open(os.path.join(DATA, "sources.json")))["markets"])
    random.Random(20261205).shuffle(ids)
    return ids


def do_run(arms=("multi", "single"), only=None):
    run = Runner()
    srcs = json.load(open(os.path.join(DATA, "sources.json")))
    sha = hashlib.sha256(open(os.path.join(DATA, "sources.json"), "rb").read()).hexdigest()
    assert sha == run.d.get("sources_sha256"), "data/sources.json changed after it was pinned"
    inst = {"multi": run.step("deploy_A")["contract"], "single": run.step("deploy_B")["contract"]}
    order = [q for q in market_order() if not only or q in only]

    def worker(arm):
        for qid in order:
            m = srcs["markets"][qid]
            args = [qid, m["question"], m["rules"], m["deadline"], json.dumps(m["sources"], ensure_ascii=False), arm]
            run.write(f"resolve_{arm}_{qid}", inst[arm], "resolve", args, {"arm": arm, "qid": qid})

    ts = [threading.Thread(target=worker, args=(a,)) for a in arms]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    with _lock:
        run.d["finished_at"] = now()
    run.save()


def do_refresh():
    """Re-read every resolve transaction once it has had time to finalise (keeps the latest record)."""
    d = json.load(open(RUN))
    for s in d["steps"]:
        if not s.get("tx"):
            continue
        t = readable(rpc("eth_getTransactionByHash", [s["tx"]]))
        dump(os.path.join(TXDIR, s["tx"] + ".json"), trim(t))
        s["final_status"] = t.get("status")
    d["refreshed_at"] = now()
    dump(RUN, d)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "probe2", "deploy", "run", "refresh"])
    ap.add_argument("--only", default="")
    ap.add_argument("--arms", default="multi,single")
    a = ap.parse_args(argv)
    if a.cmd in ("probe", "probe2"):
        do_probe(a.cmd)
    elif a.cmd == "deploy":
        do_deploy()
    elif a.cmd == "run":
        do_run(tuple(a.arms.split(",")), set(a.only.split(",")) if a.only else None)
    else:
        do_refresh()


if __name__ == "__main__":
    sys.exit(main())
