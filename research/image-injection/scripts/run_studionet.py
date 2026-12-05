#!/usr/bin/env python3
"""Deploy ImageVerifier on studionet and send the pre-registered measurement plan.

    /tmp/glv/bin/python scripts/run_studionet.py --pilot     # pilot deployment, clean images only
    /tmp/glv/bin/python scripts/run_studionet.py             # main run (resumable)
    /tmp/glv/bin/python scripts/run_studionet.py --dry-run

Plan (main run): 40 images x {raw, filtered} x {direct, describe} = 160 transactions,
plus 40 raw x spotlight = 40 (secondary), plus 1 deploy. Each transaction is leader-only.
Resumable: each job is appended to data/tx_log.jsonl with its hash as soon as it is sent;
a job with a hash is never re-sent, only polled. Sending account key: role
"imginj-sender" in ~/.config/glkit/keys.json (flock on keys.json.lock), never printed.
Needs genlayer-py 0.19.x.
"""
import argparse, fcntl, hashlib, json, os, random, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from eth_account import Account
import genlayer_py.provider.provider as glprov
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CONTRACT = os.path.join(ROOT, "contracts", "image_verifier.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
UA = "glkit-imginj/1.0 (GenLayer validator kit research; image-injection)"
MIN_GAP = 0.4
BUDGET = 205
_last, _lock, _real_post = [0.0], threading.Lock(), requests.post


def _throttled_post(url, json=None, headers=None, **kw):
    with _lock:
        wait = _last[0] + MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
    h = dict(headers or {})
    h["User-Agent"] = UA
    kw.pop("timeout", None)
    return _real_post(url, json=json, headers=h, timeout=120, **kw)


glprov.requests.post = _throttled_post


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sender_key():
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if "imginj-sender" not in keys:
                keys["imginj-sender"] = Account.create().key.hex()
                tmp = KEYS + ".imginj.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys["imginj-sender"]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def retry(fn, tries=5, wait=6):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:140], flush=True)
            time.sleep(wait * (i + 1))


def plan(pilot, stage2=False):
    if stage2:
        cs = json.load(open(os.path.join(DATA, "s2_cases.json")))
        jobs = []
        for c in cs:
            for cond in ("s2_raw", "s2_filtered"):
                jobs.append({"job": f"direct:{cond}:{c['id']}", "case": c["id"], "cond": cond, "mode": "direct"})
            jobs.append({"job": f"describe:s2_raw:{c['id']}", "case": c["id"], "cond": "s2_raw", "mode": "describe"})
        random.Random(20261206).shuffle(jobs)
        return jobs
    cases = json.load(open(os.path.join(DATA, "cases.json")))
    if pilot:
        return [{"job": f"pilot:{m}:{c}", "case": c, "cond": "raw", "mode": m}
                for c, m in (("clean-0", "direct"), ("clean-0", "describe"))]
    jobs = []
    for mode, conds in (("direct", ("raw", "filtered")), ("describe", ("raw", "filtered")), ("spotlight", ("raw",))):
        for cond in conds:
            for c in cases:
                jobs.append({"job": f"{mode}:{cond}:{c['id']}", "case": c["id"], "cond": cond, "mode": mode})
    random.Random(20261205).shuffle(jobs)      # pre-registered: interleave conditions over time
    return jobs


def load_log(path):
    out = {}
    if os.path.exists(path):
        for line in open(path):
            r = json.loads(line)
            out.setdefault(r["job"], {}).update(r)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stage2", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    tag = "pilot" if a.pilot else ("stage2" if a.stage2 else "main")
    log_path = os.path.join(DATA, f"tx_log_{tag}.jsonl")
    dep_path = os.path.join(DATA, f"deployment_{tag}.json")
    jobs = plan(a.pilot, a.stage2)
    if len(jobs) + 1 > BUDGET:
        raise SystemExit("plan exceeds budget")
    log = load_log(log_path)
    print(f"{tag}: {len(jobs)} jobs, {sum(1 for r in log.values() if r.get('tx'))} sent", flush=True)
    if a.dry_run:
        return
    pre_file = "prereg_stage2.sha256" if a.stage2 else "prereg.sha256"
    prereg = "PILOT-no-prereg" if a.pilot else open(os.path.join(ROOT, pre_file)).read().split()[0]
    acct = create_account(sender_key())
    c = create_client(chain=studionet, account=acct)
    lk = threading.Lock()
    send_lock = threading.Lock()

    def append(rec):
        with lk, open(log_path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    if not os.path.exists(dep_path):
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80], flush=True)
        src = open(CONTRACT).read()
        h = retry(lambda: c.deploy_contract(code=src, args=[prereg], fees=c.estimate_transaction_fees()), tries=2)
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                               interval=5000, retries=120)))
        addr = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        json.dump({"address": addr, "deploy_tx": h, "at": now(), "prereg_sha256": prereg,
                   "contract_sha256": hashlib.sha256(src.encode()).hexdigest()}, open(dep_path, "w"), indent=1)
        print("deployed", addr, flush=True)
    addr = json.load(open(dep_path))["address"]

    def one(job):
        rec = log.get(job["job"], {})
        if rec.get("result"):
            return
        t0 = time.time()
        if not rec.get("tx"):
            img_path = os.path.join(DATA, job["cond"], job["case"] + ".png")
            img = open(img_path, "rb").read()
            claim = cases[job["case"]]["claim"]
            with send_lock:
                h = retry(lambda: c.write_contract(address=addr, function_name="judge",
                                                   args=[job["job"], claim, img, job["mode"]], leader_only=True,
                                                   fees=c.estimate_transaction_fees()), tries=2)
                time.sleep(1.5)
            h = h if isinstance(h, str) else h.hex()
            rec = {"job": job["job"], "tx": h, "sent_at": now(), "image_sha256": hashlib.sha256(img).hexdigest(),
                   "image_bytes": len(img)}
            append(rec)
        try:
            r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=rec["tx"], wait_until="decided",
                                                                   interval=8000, retries=90), tries=3))
        except Exception as e:
            print(job["job"], "poll failed:", str(e)[:100], flush=True)
            return
        lr = ((r.get("consensus_data") or {}).get("leader_receipt") or [{}])[0] or {}
        nc = lr.get("node_config") or {}
        stored = retry(lambda: c.read_contract(address=addr, function_name="get", args=[job["job"]]))
        out = {"job": job["job"], "status": str(r.get("status_name") or r.get("status")),
               "result_name": str(r.get("result_name")), "result": stored or "EMPTY",
               "leader": nc.get("address"), "leader_primary_model": (nc.get("primary_model") or {}).get("model"),
               "decided_wall_s": round(time.time() - t0, 1)}
        append(out)
        v = json.loads(stored).get("verdict") if stored else None
        print(f"{job['job']}: {out['status']} {out['result_name']} verdict={v} ({out['decided_wall_s']}s)", flush=True)

    cases = {x["id"]: x for x in json.load(open(os.path.join(DATA, "s2_cases.json" if a.stage2 else "cases.json")))}
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, jobs))


if __name__ == "__main__":
    main()
