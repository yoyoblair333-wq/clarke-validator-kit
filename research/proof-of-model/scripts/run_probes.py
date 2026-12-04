#!/usr/bin/env python3
"""Send fingerprint-battery transactions to studionet.

    python scripts/run_probes.py --pilot          # deploy + 1 probe, to check stdout is recorded
    python scripts/run_probes.py --total 56       # probes, batteries interleaved

One contract (contracts/fingerprint_probe.py) is deployed once; two throw-away sender
accounts (roles "pom-probe-0", "pom-probe-1") call it, so sends run in two lanes without
nonce clashes. The study's budget is at most 60 studionet transactions in all, the
deployment included; --total is capped so that it cannot be exceeded.

Needs genlayer-py >= 0.19 (tested 0.19.2, as in equivalence-benchmark).

Every sent transaction is appended to data/probe_runs.jsonl. Resumable. Keys live in
GLKIT_KEYS (default ~/.config/glkit/keys.json), outside the repository, never printed.
"""
import argparse, hashlib, json, os, sys, threading, time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "probe_runs.jsonl")
DEPLOY = os.path.join(DATA, "probe_deployment.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = os.path.join(ROOT, "contracts", "fingerprint_probe.py")
BUDGET = 60
BATTERIES = "ABCD"
LANES = 3                # one contract per lane: Studio runs a contract's transactions one at a time
INTERRUPT_MARGIN = 2     # the first run (2 lanes, one contract) was stopped once to add lanes
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def retry(fn, tries=6, wait=10):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                   # -32029 and transient RPC errors: back off
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:100], flush=True)
            time.sleep(wait * (2 ** i if "32029" in str(e) or "rate" in str(e).lower() else 1))


def key_for(role):
    with LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        return keys[role]


def client(role):
    acct = create_account(key_for(role))
    c = create_client(chain=studionet, account=acct)
    try:
        c.fund_account(acct.address, 10 ** 20)
    except Exception as e:
        print(role, "fund:", str(e)[:80], flush=True)
    return c, acct


def deployments():
    """{lane: deployment record}. The first run wrote a single flat record (lane 0)."""
    dep = json.load(open(DEPLOY)) if os.path.exists(DEPLOY) else {}
    return {"0": dep} if "address" in dep else dep


def sent_count():
    """Transactions sent so far: probes logged plus deployments, plus a margin of one per
    lane for a probe that may have been sent but not logged when a run was interrupted."""
    n = 0
    if os.path.exists(RUNS):
        n += sum(1 for l in open(RUNS) if json.loads(l).get("tx"))
    return n + len(deployments()) + INTERRUPT_MARGIN


def deploy(c, idx):
    """Deploy (once) the contract that lane idx calls. Lane 0 reuses the first deployment."""
    dep = deployments()
    if str(idx) in dep:
        return dep[str(idx)]["address"]
    src = open(CONTRACT).read()
    h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
    h = h if isinstance(h, str) else h.hex()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=5000, retries=120)))
    addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    with LOCK:
        dep = deployments()
        dep[str(idx)] = {"address": addr, "deploy_tx": h, "at": now(), "result": str(r.get("result_name")),
                         "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        json.dump(dep, open(DEPLOY, "w"), indent=1)
    print("deployed", idx, addr, r.get("result_name"), flush=True)
    return addr


def lane(idx, jobs):
    c, acct = client(f"pom-probe-{idx}")
    addr = deploy(c, idx)
    for job in jobs:
        t0 = time.time()
        rec = {"job": job["job"], "battery": job["battery"], "lane": idx, "contract": addr, "sent_at": now()}
        try:
            h = retry(lambda: c.write_contract(address=addr, function_name="probe", args=[job["battery"]],
                                               fees=c.estimate_transaction_fees()))
            rec["tx"] = h if isinstance(h, str) else h.hex()
            r = dict(retry(lambda: c.wait_for_transaction_receipt(
                transaction_hash=rec["tx"], wait_until="decided", interval=4000, retries=150)))
            rec["result_name"] = str(r.get("result_name"))
            rec["decided_wall_s"] = round(time.time() - t0, 1)
        except Exception as e:
            rec["error"] = str(e)[:200]
        with LOCK:
            with open(RUNS, "a") as f:
                f.write(json.dumps(rec) + "\n")
        print(f"[{idx}] {rec['job']} {rec.get('result_name') or rec.get('error')} {rec.get('decided_wall_s', '')}s",
              flush=True)
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--total", type=int, default=56)
    a = ap.parse_args()
    os.makedirs(DATA, exist_ok=True)
    done = set()
    if os.path.exists(RUNS):
        done = {json.loads(l)["job"] for l in open(RUNS) if json.loads(l).get("tx")}
    if a.pilot:
        jobs = [{"job": "pilot|A", "battery": "A"}]
    else:
        jobs = [{"job": f"p{i:02d}|{BATTERIES[i % 4]}", "battery": BATTERIES[i % 4]} for i in range(a.total)]
    jobs = [j for j in jobs if j["job"] not in done]
    lanes = 1 if a.pilot else LANES
    new_deploys = sum(1 for i in range(lanes) if str(i) not in deployments())
    room = BUDGET - sent_count() - new_deploys
    jobs = jobs[:max(room, 0)]
    print(f"{len(jobs)} probes to send (budget left {room})", flush=True)
    ts = [threading.Thread(target=lane, args=(i, jobs[i::lanes])) for i in range(lanes)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()


if __name__ == "__main__":
    main()
