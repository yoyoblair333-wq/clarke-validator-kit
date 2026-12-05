#!/usr/bin/env python3
"""Run every pre-registered case on studionet (GenVM): fresh deployment per case, then the call.

    python harness/run_studionet.py                 # all cases + repeat controls (resumable)
    python harness/run_studionet.py --cases ROLL01 --tag repro --out data/repro_studionet.jsonl
    python harness/run_studionet.py --dry-run

Needs genlayer-py 0.19.2. Sending account: role "dmf-runner" in ~/.config/glkit/keys.json
(created with flock on keys.json.lock if missing; the key is never printed or logged).
Log: data/studionet.jsonl, one JSON object per event ("deploy_sent", "deployed", "call_sent",
"called", "dump"). A job with a sent hash is never re-sent, only polled.
"""
import argparse
import fcntl
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from eth_account import Account
import genlayer_py.provider.provider as glprov
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "dmf-runner"
UA = "glkit-dmf/1.0 (GenLayer validator kit research; direct-mode-fidelity)"
MIN_GAP = 0.4
_last, _lock, _real_post = [0.0], threading.Lock(), requests.post
NREQ = [0]


def _throttled_post(url, json=None, headers=None, **kw):
    with _lock:
        wait = _last[0] + MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        NREQ[0] += 1
    h = dict(headers or {})
    h["User-Agent"] = UA
    kw.pop("timeout", None)
    return _real_post(url, json=json, headers=h, timeout=180, **kw)


glprov.requests.post = _throttled_post


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sender_key():
    with open(KEYS + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                keys[ROLE] = Account.create().key.hex()
                tmp = KEYS + ".dmf.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[ROLE]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def retry(fn, tries=4, wait=6):
    """Retry; studionet's shared-IP rate limit (-32029) gets a long back-off and does not use up a try."""
    i = 0
    while True:
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if "-32029" in str(e) or "Rate limit" in str(e):
                print("  rate limited; sleeping 120 s", flush=True)
                time.sleep(120)
                continue
            i += 1
            if i >= tries:
                raise
            print("  retry:", str(e)[:140], flush=True)
            time.sleep(wait * i)


def decode_args(a):
    if isinstance(a, dict) and "$bytes" in a:
        return bytes.fromhex(a["$bytes"])
    if isinstance(a, list):
        return [decode_args(x) for x in a]
    return a


def summarize(r):
    """Keep what the comparison needs, and the provenance; drop fee-policy noise."""
    r = dict(r)
    cd = r.get("consensus_data") or {}
    lr = (cd.get("leader_receipt") or [{}])[0] or {}
    g = lr.get("genvm_result") or {}
    nc = lr.get("node_config") or {}
    return {
        "status_name": str(r.get("status_name") or r.get("status")),
        "result_name": str(r.get("result_name")),
        "tx_execution_result": str(r.get("txExecutionResultName")),
        "leader_only": r.get("leader_only"),
        "num_of_rounds": r.get("num_of_rounds"),
        "leader_result": lr.get("result"),
        "leader_execution_result": lr.get("execution_result"),
        "genvm": {k: g.get(k) for k in ("stderr", "stdout", "raw_error", "error_code", "error_description")},
        "leader": nc.get("address"),
        "leader_model": (nc.get("primary_model") or {}).get("model"),
        "votes": cd.get("votes"),
        "validator_results": [((v or {}).get("result"), (v or {}).get("vote")) for v in (cd.get("validators") or [])],
        "contract_address": (r.get("data") or {}).get("contract_address") if isinstance(r.get("data"), dict) else None,
        "to_address": r.get("to_address") or r.get("recipient"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases")
    ap.add_argument("--tag", default="main")
    ap.add_argument("--out")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--contracts", default="v02")
    ap.add_argument("--contracts-root", default=os.path.join(ROOT, "contracts"))
    ap.add_argument("--prereg", default=os.path.join(ROOT, "prereg.json"))
    a = ap.parse_args()
    prereg = json.load(open(a.prereg))
    want = set(a.cases.split(",")) if a.cases else None
    jobs = []
    for c in prereg["cases"]:
        if want and c["id"] not in want:
            continue
        reps = 2 if (a.tag == "main" and c["id"] in prereg["repeat_on_studionet"]) else 1
        for rep in range(1, reps + 1):
            jobs.append((f"{c['id']}#{a.tag}{rep}", c))
    out = a.out or os.path.join(ROOT, "data", "studionet.jsonl")
    log = {}
    if os.path.exists(out):
        for line in open(out):
            e = json.loads(line)
            log.setdefault(e["job"], {}).setdefault(e["event"], e)
    print(f"{len(jobs)} jobs, {sum(1 for j, _ in jobs if 'dump' in log.get(j, {}))} complete", flush=True)
    if a.dry_run:
        return
    acct = create_account(sender_key())
    client = create_client(chain=studionet, account=acct)
    try:
        client.fund_account(acct.address, 10 ** 21)
    except Exception as e:  # noqa: BLE001
        print("fund:", str(e)[:100], flush=True)
    wlock, slock = threading.Lock(), threading.Lock()
    fees = retry(lambda: client.estimate_transaction_fees())  # one estimate per run, reused (rate limit)

    def emit(rec):
        rec["at"] = now()
        with wlock, open(out, "a") as f:
            f.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
        log.setdefault(rec["job"], {})[rec["event"]] = rec

    def wait(h):
        return dict(retry(lambda: client.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=25000, retries=60), tries=3))

    def one(job):
        jid, c = job
        st = log.get(jid, {})
        if "dump" in st:
            return
        src_path = os.path.join(a.contracts_root, a.contracts, c["id"] + ".py")
        src = open(src_path).read()
        if "deploy_sent" not in st:
            with slock:
                h = retry(lambda: client.deploy_contract(code=src, args=[], fees=fees), tries=2)
                time.sleep(1.0)
            h = h if isinstance(h, str) else h.hex()
            emit({"job": jid, "case": c["id"], "event": "deploy_sent", "tx": h, "contract": os.path.relpath(src_path, ROOT)})
        st = log[jid]
        if "deployed" not in st:
            r = wait(st["deploy_sent"]["tx"])
            s = summarize(r)
            emit({"job": jid, "case": c["id"], "event": "deployed", "tx": st["deploy_sent"]["tx"], "receipt": s})
        st = log[jid]
        dep = st["deployed"]["receipt"]
        addr = dep.get("contract_address") or dep.get("to_address")
        dlr = dep.get("leader_result") or {}
        dep_ok = (dlr.get("status") == "return") if isinstance(dlr, dict) else str(dlr).startswith("A")  # base64 of code byte 0
        call = c.get("call")
        if call and dep_ok and "called" not in st:
            if call["mode"] == "read":
                try:
                    v = retry(lambda: client.read_contract(address=addr, function_name=call["method"],
                                                           args=decode_args(call["args"])), tries=2)
                    emit({"job": jid, "case": c["id"], "event": "called", "mode": "read", "ok": True, "value_repr": repr(v),
                          "value_py": v if isinstance(v, (int, str, bool, type(None))) else repr(v)})
                except Exception as e:  # noqa: BLE001
                    emit({"job": jid, "case": c["id"], "event": "called", "mode": "read", "ok": False,
                          "error": str(e)[:2000]})
            else:
                if "call_sent" not in st:
                    with slock:
                        h = retry(lambda: client.write_contract(
                            address=addr, function_name=call["method"], args=decode_args(call["args"]),
                            value=call.get("value", 0), leader_only=call.get("leader_only", False),
                            fees=fees), tries=2)
                        time.sleep(1.0)
                    h = h if isinstance(h, str) else h.hex()
                    emit({"job": jid, "case": c["id"], "event": "call_sent", "tx": h})
                st = log[jid]
                r = wait(st["call_sent"]["tx"])
                emit({"job": jid, "case": c["id"], "event": "called", "mode": "write", "tx": st["call_sent"]["tx"],
                      "receipt": summarize(r)})
        dump = None
        if dep_ok:
            try:
                dump = {"ok": True, "value": retry(lambda: client.read_contract(address=addr, function_name="dump", args=[]))}
            except Exception as e:  # noqa: BLE001
                dump = {"ok": False, "error": str(e)[:1000]}
        emit({"job": jid, "case": c["id"], "event": "dump", "address": addr, "dump": dump})
        cl = log[jid].get("called", {})
        lres = (cl.get("receipt") or {}).get("leader_result") if cl else None
        res = (lres.get("status") if isinstance(lres, dict) else "raw") if lres else None
        print(f"{jid}: deploy={'ok' if dep_ok else 'FAIL'} call={res or cl.get('ok')} dump={str((dump or {}).get('value'))[:40]!r} requests_so_far={NREQ[0]}",
              flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        for f in [ex.submit(one, j) for j in jobs]:
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                print("job failed:", str(e)[:200], flush=True)


if __name__ == "__main__":
    main()
