#!/usr/bin/env python3
"""
Live evaluation of ProposalGuard on GenLayer studionet with the real validator models.

    python scripts/live_run.py deploy             deploy contracts/proposal_guard.py (lane A, once)
    python scripts/live_run.py lanes B C D E      bench jobs not yet done, one contract per lane, in parallel
    python scripts/live_run.py extras F           check(), check_url() and a forged-signature check() on lane F
    python scripts/live_run.py collect NAME HASH [mode batch]   record a transaction sent earlier, by hash
    python scripts/live_run.py status

Why lanes: studionet runs the transactions sent to one contract one after another, and each bench
transaction here took several minutes, so the jobs are spread over identical deployments (same
source, same registry, same signature table), one sender per deployment.

Items go in 15 batches of 4 (seeded shuffle, so real and tampered proposals mix and the two
variants of one proposal rarely share a batch). Each batch is sent once with mode "guard" and
once with mode "raw", so both pipelines are judged by validators under the same conditions.
Every transaction hash, consensus result, vote and returned value goes to docs/live/run.json.
Resumable: finished steps are skipped. Hard cap: MAX_TX transactions in run.json.

Needs genlayer-py >= 0.19. Throw-away keys live OUTSIDE the repository (GLKIT_KEYS, default
~/.config/glkit/keys.json) under new role names "proposalguard-*"; they are never printed.
Pacing: studionet is shared (300 requests/min across all users), so each sender polls every 8 s
and backs off on JSON-RPC -32029 / HTTP 429.
"""
import hashlib
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
DATA = os.path.join(ROOT, "data")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
BATCH = 4
MAX_TX = 80
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    return json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": []}


def save(d):
    with LOCK:
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        tmp = RUN + ".tmp"
        json.dump(d, open(tmp, "w"), indent=1)
        os.replace(tmp, RUN)


def retry(fn, tries=10):
    delay = 8
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if i == tries - 1:
                raise
            limited = "-32029" in msg or "rate" in msg.lower() or "429" in msg
            print("  retry%s: %s" % (" (rate limited)" if limited else "", msg[:100]), flush=True)
            time.sleep(delay * (3 if limited else 1))
            delay = min(delay * 2, 60)


def client(role):
    with LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
    acct = create_account(keys[role])
    c = create_client(chain=studionet, account=acct)
    try:
        c.fund_account(acct.address, 10 ** 20)
    except Exception as e:
        print("fund:", str(e)[:80])
    return c, acct.address


def receipt_summary(r):
    out = {"result": str(r.get("result_name") or r.get("result"))}
    cd = r.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    if isinstance(leader, dict):
        out["execution"] = str(leader.get("execution_result"))
        res = leader.get("result")
        if isinstance(res, dict) and isinstance(res.get("payload"), dict):
            out["returned"] = res["payload"].get("readable")
        elif res is not None:
            out["error"] = json.dumps(res, default=str)[:400]
    votes = cd.get("votes")
    if isinstance(votes, dict):
        out["votes"] = sorted(str(v) for v in votes.values())
    vals = cd.get("validators")
    if isinstance(vals, list):
        vr = []
        for v in vals:
            if isinstance(v, dict):
                res = v.get("result")
                vr.append({"vote": str(v.get("vote")), "execution": str(v.get("execution_result")),
                           "returned": res["payload"].get("readable") if isinstance(res, dict) and isinstance(res.get("payload"), dict) else None})
        out["validators"] = vr
    rounds = r.get("rotation_count") if r.get("rotation_count") is not None else r.get("num_of_rounds")
    if rounds is not None:
        out["rounds"] = str(rounds)
    hist = cd.get("consensus_history") or r.get("consensus_history")
    if isinstance(hist, (list, dict)):
        out["history_len"] = len(hist)
    out["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    return out


def send(d, c, sender, name, fn, extra):
    with LOCK:
        if any(s["name"] == name for s in d["steps"]):
            return None
        if len(d["steps"]) >= MAX_TX:
            print("transaction cap reached; not sending", name)
            return None
    t0 = time.time()
    h = retry(fn)
    h = h if isinstance(h, str) else h.hex()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=8000, retries=120)))
    step = {"name": name, "tx": h, "at": now(), "sender": sender, "seconds": round(time.time() - t0, 1)}
    step.update(receipt_summary(r))
    step.update(extra)
    with LOCK:
        d["steps"].append(step)
    save(d)
    print(name, step["result"], step.get("votes"), str(step.get("returned"))[:160], flush=True)
    return step


def dataset():
    return json.load(open(os.path.join(DATA, "dataset.json")))["items"]


def batches():
    items = sorted(dataset(), key=lambda x: x["id"])
    random.Random(4242).shuffle(items)
    return [("b%02d" % (k // BATCH), items[k:k + BATCH]) for k in range(0, len(items), BATCH)]


def wire(it):
    """What is sent: the description and only target / value / calldata per action."""
    return {"description": it["description"],
            "actions": [{k: a[k] for k in ("target", "value", "calldata")} for a in it["actions"]]}


def deploy(d, lane="A"):
    d.setdefault("lanes", {})
    if lane == "A" and d.get("contract"):
        d["lanes"]["A"] = d["contract"]
    if d["lanes"].get(lane):
        return d["lanes"][lane]
    c, a = client("proposalguard-deploy" if lane == "A" else "proposalguard-lane-" + lane)
    src = open(os.path.join(ROOT, "contracts", "proposal_guard.py")).read()
    reg = open(os.path.join(DATA, "registry.json")).read()
    sigs = open(os.path.join(DATA, "signatures.json")).read()
    s = send(d, c, a, "deploy_proposal_guard" + ("" if lane == "A" else "_" + lane),
             lambda: c.deploy_contract(code=src, args=[reg, sigs], fees=c.estimate_transaction_fees()),
             {"source_sha256": hashlib.sha256(src.encode()).hexdigest(), "lane": lane})
    d["lanes"][lane] = s["address"]
    if lane == "A":
        d["contract"] = s["address"]
    save(d)
    return s["address"]


def bench(d, workers):
    addr = deploy(d)
    jobs = [(mode, bid, items) for bid, items in batches() for mode in ("guard", "raw")]
    clients = [client("proposalguard-w%d" % k) for k in range(workers)]

    def work(k):
        c, a = clients[k]
        for i, (mode, bid, items) in enumerate(jobs):
            if i % workers != k:
                continue
            payload = json.dumps([wire(x) for x in items])
            try:
                send(d, c, a, "bench:%s:%s" % (mode, bid),
                     lambda: c.write_contract(address=addr, function_name="bench", args=[mode, payload],
                                              fees=c.estimate_transaction_fees()),
                     {"method": "bench", "mode": mode, "batch": bid, "items": [x["id"] for x in items]})
            except Exception as e:
                print("FAILED", mode, bid, str(e)[:200], flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, range(workers)))


def lanes(d, names):
    """Every bench job without a decided step goes to one of the lanes, round-robin; each lane has
    its own deployment and its own sender, so lanes run in parallel."""
    done = {s["name"] for s in d["steps"] if s.get("result") not in (None, "CANCELED", "None")}
    jobs = [(mode, bid, items) for bid, items in batches() for mode in ("guard", "raw")
            if "bench:%s:%s" % (mode, bid) not in done]
    extra = [n[len("--extras="):] for n in names if n.startswith("--extras=")]
    names = [n for n in names if not n.startswith("--")]
    print(len(jobs), "jobs over lanes", names, "extras lane", extra, flush=True)
    addrs = {}

    def work(k):
        if k == len(names):
            return extras(d, extra[0])
        n = names[k]
        addrs[n] = deploy(d, n)
        c, a = client("proposalguard-lane-" + n)
        for i, (mode, bid, items) in enumerate(jobs):
            if i % len(names) != k:
                continue
            payload = json.dumps([wire(x) for x in items])
            try:
                send(d, c, a, "bench:%s:%s" % (mode, bid),
                     lambda: c.write_contract(address=addrs[n], function_name="bench", args=[mode, payload],
                                              fees=c.estimate_transaction_fees()),
                     {"method": "bench", "mode": mode, "batch": bid, "items": [x["id"] for x in items], "lane": n})
            except Exception as e:
                print("FAILED", mode, bid, str(e)[:200], flush=True)

    with ThreadPoolExecutor(max_workers=len(names) + len(extra)) as ex:
        list(ex.map(work, range(len(names) + len(extra))))


def collect(d, name, h, mode=None, batch=None):
    """Record a transaction sent by an earlier, interrupted launch (its hash read back from studionet)."""
    if any(s["tx"] == h for s in d["steps"]):
        return
    c, a = client("proposalguard-extras")
    t0 = time.time()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=8000, retries=200)))
    step = {"name": name, "tx": h, "at": now(), "sender": r.get("from_address") or r.get("sender"),
            "seconds": None, "collected_by_hash": True}
    step.update(receipt_summary(r))
    if mode:
        items = dict(batches())[batch]
        step.update({"method": "bench", "mode": mode, "batch": batch, "items": [x["id"] for x in items], "lane": "A"})
    d["steps"].append(step)
    save(d)
    print(name, step["result"], step.get("votes"), str(step.get("returned"))[:160], flush=True)


def extras(d, lane="A"):
    addr = deploy(d, lane)
    c, a = client("proposalguard-extras")
    items = {x["id"]: x for x in dataset()}
    for name, iid, forge in (("check:real-EP6.37", "real-EP6.37", False),
                             ("check:tamper-EP5.25-recipient_known", "tamper-EP5.25-recipient_known", False),
                             ("check:forged-signature-EP5.28", "real-EP5.28", True)):
        it = items[iid]
        acts = wire(it)["actions"]
        if forge:
            acts[0]["signature"] = "approve(address,uint256)"
        send(d, c, a, name, lambda it=it, acts=acts: c.write_contract(
            address=addr, function_name="check", args=[it["description"], json.dumps(acts)],
            fees=c.estimate_transaction_fees()), {"method": "check", "item": iid, "forged_signature": forge})
    it = items["tamper-EP6.20-amount_x1000"]
    send(d, c, a, "check_url:tamper-EP6.20-amount_x1000", lambda: c.write_contract(
        address=addr, function_name="check_url", args=[it["raw_url"], json.dumps(wire(it)["actions"])],
        fees=c.estimate_transaction_fees()), {"method": "check_url", "item": it["id"], "url": it["raw_url"]})
    for i in range(1, 5):
        try:
            v = json.loads(json.dumps(retry(lambda i=i: c.read_contract(address=addr, function_name="get", args=[i]), 3), default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        d["reads"] = [x for x in d["reads"] if x["name"] != "get:%d" % i] + [{"name": "get:%d" % i, "at": now(), "value": v}]
    try:
        v = json.loads(json.dumps(retry(lambda: c.read_contract(address=addr, function_name="info", args=[]), 3), default=str))
        d["reads"] = [x for x in d["reads"] if x["name"] != "info"] + [{"name": "info", "at": now(), "value": v}]
    except Exception as e:
        print("info read failed", str(e)[:100])
    save(d)


def main():
    d = load()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    d.setdefault("started_at", now())
    if cmd == "deploy":
        print(deploy(d))
    elif cmd == "bench":
        bench(d, int(sys.argv[2]) if len(sys.argv) > 2 else 4)
    elif cmd == "lanes":
        lanes(d, sys.argv[2:])
    elif cmd == "collect":
        collect(d, *sys.argv[2:])
    elif cmd == "extras":
        extras(d, sys.argv[2] if len(sys.argv) > 2 else "A")
    else:
        print(len(d["steps"]), "steps;", len(batches()) * 2, "bench jobs planned")
    d["finished_at"] = now()
    save(d)


if __name__ == "__main__":
    main()
