#!/usr/bin/env python3
"""Studionet arm (resumable): controls, helper, then every complete block as written; later, the
corrected blocks. Sequential, one transaction at a time, receipts polled every 30 s.

    <venv with genlayer-py 0.19.2>/bin/python -I scripts/run_studionet.py [--set blocks|corrections]
        [--only B14,B30] [--dry-run]

Rules (PREREG.md section 6): at most 55 sent transactions in total across all sets (counted from
the logs, so a resumed run never re-sends); one fee estimate per run, reused; User-Agent set; every
address in its EIP-55 form; on -32029 (rate limited) sleep 120 s and do not use up a try; at least
20 s between transactions. Test key: role "docs-contracts-deployer" in ~/.config/glkit/keys.json
(created with flock if missing; never printed or logged).
Log: data/studionet.jsonl (or data/studionet_corrections.jsonl), one JSON object per event.
"""
import argparse
import fcntl
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

import requests
from eth_account import Account
from web3 import Web3
import genlayer_py.provider.provider as glprov
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

RPC = "https://studio.genlayer.com/api"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "docs-contracts-deployer"
UA = "glkit-docs-contracts/1.0 (GenLayer validator kit research; docs-contracts-deployed)"
BUDGET = 55
POLL_S = 30
TX_GAP_S = 20
MIN_REQ_GAP = 2.0
DEAD = "0x000000000000000000000000000000000000dEaD"
FOR_WRITE = ("B10", "B13")  # writes that emit messages: corrections use estimate_transaction_fees_for_write
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
_last, _lock, _real_post = [0.0], threading.Lock(), requests.post
REQS = {}


def _throttled_post(url, json=None, headers=None, **kw):
    with _lock:
        wait = _last[0] + MIN_REQ_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        m = (json or {}).get("method", "?") if isinstance(json, dict) else "?"
        REQS[m] = REQS.get(m, 0) + 1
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
                tmp = KEYS + ".dcd.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[ROLE]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def limited(e):
    s = str(e)
    return "-32029" in s or "Rate limit" in s or "rate limit" in s or "429" in s


def retry(fn, tries=4, wait=10):
    i = 0
    while True:
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if limited(e):
                print("  rate limited; sleeping 120 s", flush=True)
                time.sleep(120)
                continue
            i += 1
            if i >= tries:
                raise
            print("  retry:", str(e)[:160], flush=True)
            time.sleep(wait * i)


def raw(method, params):
    def go():
        r = _throttled_post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                            headers={"Content-Type": "application/json"})
        j = r.json()
        if "error" in j:
            raise RuntimeError(json.dumps(j["error"])[:400])
        return j.get("result")
    return retry(go)


def summarize(t):
    t = t or {}
    cd = t.get("consensus_data") or {}
    lr = (cd.get("leader_receipt") or [{}])
    lr = (lr[0] if isinstance(lr, list) and lr else lr) or {}
    g = lr.get("genvm_result") or {}
    return {
        "status": t.get("status_name") or t.get("status"),
        "exec": t.get("txExecutionResultName"),
        "result_name": t.get("result_name"),
        "to": t.get("to_address"),
        "num_of_rounds": t.get("num_of_rounds"),
        "leader_execution_result": lr.get("execution_result"),
        "leader_result": lr.get("result") if not isinstance(lr.get("result"), str) or len(lr.get("result")) < 400
        else lr.get("result")[:400],
        "genvm": {k: (g.get(k)[-1500:] if isinstance(g.get(k), str) else g.get(k))
                  for k in ("stderr", "stdout", "raw_error", "error_code", "error_description")},
        "votes": cd.get("votes"),
        "triggered": t.get("triggered_transactions"),
    }


def wait_tx(h, limit=1500):
    t0 = time.time()
    while True:
        time.sleep(POLL_S)
        t = raw("eth_getTransactionByHash", [h])
        s = summarize(t)
        if s["status"] in DONE or time.time() - t0 > limit:
            s["waited_s"] = round(time.time() - t0)
            return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="blocks")
    ap.add_argument("--only")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    C = common.load_cases()
    logs = {s: os.path.join(common.ROOT, "data", f) for s, f in
            (("blocks", "studionet.jsonl"), ("rerun", "studionet_rerun.jsonl"),
             ("corrections", "studionet_corrections.jsonl"), ("probes", "studionet_probes.jsonl"))}
    out = logs[a.set]
    events = []
    for f in logs.values():
        if os.path.exists(f):
            events += [json.loads(x) for x in open(f)]
    sent = sum(1 for e in events if e["event"] == "sent")
    mine = [json.loads(x) for x in open(out)] if os.path.exists(out) else []
    done = {}
    for e in mine:
        done.setdefault((e["job"], e["step"]), {})[e["event"]] = e
    print(f"sent so far (all sets): {sent} / {BUDGET}", flush=True)

    jobs = []  # (job, kind, code, ctor, steps, case)
    if a.set == "blocks":
        b14 = next(c for c in C["cases"] if c["id"] == "B14")
        jobs.append(("NC1", open(os.path.join(common.ROOT, "controls/NC1_known_good_storage.py")).read(),
                     ["Hello, World!"], b14["steps"], b14))
        jobs.append(("NC2", open(os.path.join(common.ROOT, "controls/NC2_planted_syntax_error.py")).read(),
                     ["Hello, World!"], [], b14))
        jobs.append(("HELPER", open(os.path.join(common.ROOT, "helpers/counter_token.py")).read(), [], [], None))
        for c in C["cases"]:
            if c["kind"] == "complete":
                jobs.append((c["id"], common.block_text(c["id"]), c["ctor"], c["steps"], c))
    elif a.set == "rerun":  # amendment 2: B12/B13 again, with the fixed helper; pre-registered protocol
        jobs.append(("HELPER2", open(os.path.join(common.ROOT, "helpers/counter_token_v2.py")).read(), [], [], None))
        for bid in ("B12", "B13"):
            c = next(x for x in C["cases"] if x["id"] == bid)
            jobs.append((bid + "r", common.block_text(bid), c["ctor"], c["steps"], c))
    elif a.set == "corrections":
        for bid in (a.only or "").split(","):
            if not bid:
                continue
            c = next(x for x in C["cases"] if x["id"] == bid)
            src = os.path.join(common.ROOT, "corrections", bid + ".py")
            code = open(src).read() if os.path.exists(src) else common.block_text(bid)
            jobs.append((bid + "c", code, c["ctor"], c["steps"], c))
    elif a.set == "probes":  # amendment 2: post-hoc linter probes (fragment B20 under W2, as linted)
        c = next(x for x in C["cases"] if x["id"] == "B20")
        jobs.append(("P_B20w2", common.wrap(common.block_text("B20"), C["w2_prefix"]), [], c["steps"], c))
    if a.only and a.set in ("blocks", "rerun", "probes"):
        keep = set(a.only.split(","))
        jobs = [j for j in jobs if j[0] in keep]
    if a.dry_run:
        for j in jobs:
            print(j[0], len(j[3]), "steps")
        return

    acct = create_account(sender_key())
    client = create_client(chain=studionet, account=acct)
    me = Web3.to_checksum_address(acct.address)
    try:
        client.fund_account(acct.address, 10 ** 21)
    except Exception as e:  # noqa: BLE001
        print("fund:", str(e)[:100], flush=True)
    fees = retry(lambda: client.estimate_transaction_fees())  # one estimate per run, reused
    addrs = {e["job"]: e["contract"] for e in events if e["event"] == "deployed" and e.get("contract")}
    last_tx = [0.0]

    def emit(rec):
        rec["at"] = now()
        rec["reqs"] = dict(REQS)
        with open(out, "a") as f:
            f.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
        done.setdefault((rec["job"], rec["step"]), {})[rec["event"]] = rec

    def sub(x):
        if x == "$SENDER":
            return me
        if x == "$DEAD":
            return DEAD
        if x == "$HELPER":
            return addrs["HELPER2" if a.set in ("rerun", "corrections") else "HELPER"]
        if isinstance(x, dict) and "$bytes_of" in x:
            return common.block_text(x["$bytes_of"]).encode("utf-8")
        if isinstance(x, list):
            return [sub(y) for y in x]
        return x

    def send(job, step, fn):
        nonlocal sent
        st = done.get((job, step), {})
        if "sent" not in st and "send_error" not in st:
            if sent >= BUDGET:
                print("BUDGET REACHED; not sending", job, step, flush=True)
                return None
            gap = last_tx[0] + TX_GAP_S - time.time()
            if gap > 0:
                time.sleep(gap)
            try:
                h = retry(fn, tries=2)
            except Exception as e:  # noqa: BLE001
                emit({"job": job, "step": step, "event": "send_error", "error": str(e)[:600]})
                return done[(job, step)]["send_error"]
            last_tx[0] = time.time()
            h = h if isinstance(h, str) else "0x" + bytes(h).hex()
            sent += 1
            emit({"job": job, "step": step, "event": "sent", "tx": h})
        st = done[(job, step)]
        if "send_error" in st:
            return st["send_error"]
        if "receipt" not in st:
            r = wait_tx(st["sent"]["tx"])
            emit({"job": job, "step": step, "event": "receipt", "tx": st["sent"]["tx"], **r})
            print(f"{job} {step} {st['sent']['tx']} {r['status']} {r['exec']}", flush=True)
        return done[(job, step)]["receipt"]

    for job, code, ctor, steps, case in jobs:
        d = send(job, "deploy", lambda code=code, ctor=ctor: client.deploy_contract(code=code, args=sub(ctor), fees=fees))
        if d is None:
            break
        if (job, "deploy") in done and "deployed" not in done[(job, "deploy")] and d.get("to"):
            addr = Web3.to_checksum_address(d["to"])
            emit({"job": job, "step": "deploy", "event": "deployed", "contract": addr})
            addrs[job] = addr
        if not common.tx_ok(d):
            print(job, "deploy not ok; steps skipped", flush=True)
            if job == "HELPER2":
                print("helper failed; stopping before its dependents", flush=True)
                return
            continue
        addr = addrs[job]
        failed = False
        for i, s in enumerate(steps):
            key = f"s{i}"
            if s["op"] == "write":
                if failed:
                    if "skipped" not in done.get((job, key), {}):
                        emit({"job": job, "step": key, "event": "skipped", "why": "earlier step failed"})
                    continue
                wf = fees
                if a.set == "corrections" and job[:-1] in FOR_WRITE:  # amendment 2: per-write estimate
                    wf = retry(lambda s=s, addr=addr: client.estimate_transaction_fees_for_write(
                        address=addr, function_name=s["method"], args=sub(s["args"])))
                    emit({"job": job, "step": key, "event": "fee_estimate_for_write",
                          "message_allocations": len(wf.get("messageAllocations") or wf.get("message_allocations") or []),
                          "totalMessageFees": str((wf.get("distribution") or {}).get("totalMessageFees"))})
                r = send(job, key, lambda s=s, addr=addr, wf=wf: client.write_contract(
                    address=addr, function_name=s["method"], args=sub(s["args"]), fees=wf))
                if r is None:
                    return
                ok = common.tx_ok(r)
                if ok == ("error" in s["expect"]):
                    failed = True
            else:
                if "read" in done.get((job, key), {}):
                    continue
                try:
                    v = retry(lambda s=s, addr=addr: client.read_contract(address=addr, function_name=s["method"],
                                                                          args=sub(s["args"])), tries=2)
                    rec = {"ok": True, "value": common.norm(v)}
                except Exception as e:  # noqa: BLE001
                    rec = {"ok": False, "error": str(e)[:600]}
                rec["pass"] = common.judge(s["expect"], rec, me)
                emit({"job": job, "step": key, "event": "read", "method": s["method"], "sender": me, **rec})
                print(job, key, s["method"], rec.get("value", rec.get("error"))if len(str(rec)) < 300 else "...",
                      rec["pass"], flush=True)
        hjob = "HELPER2" if a.set in ("rerun", "corrections") else "HELPER"
        hrec = [e for e in events + mine if e.get("job") == hjob and e.get("event") == "receipt"] + \
            [v.get("receipt") for (jj, st), v in done.items() if jj == hjob and st == "deploy" and v.get("receipt")]
        helper_ok = any(common.tx_ok(r) for r in hrec if r)
        if case and case.get("after_helper") and not helper_ok:
            print(job, "helper deploy failed; after_helper read not attempted", flush=True)
        if case and case.get("after_helper") and helper_ok and "read" not in done.get((job, "after_helper"), {}) and not failed:
            ah = case["after_helper"]
            rec = None
            for k in range(8):
                time.sleep(60)
                try:
                    v = retry(lambda: client.read_contract(address=sub("$HELPER"), function_name=ah["method"], args=[]))
                    rec = {"ok": True, "value": common.norm(v)}
                except Exception as e:  # noqa: BLE001
                    rec = {"ok": False, "error": str(e)[:600]}
                rec["pass"] = common.judge(ah["expect"], rec, me)
                if rec["pass"]:
                    break
            rec["polls"] = k + 1
            emit({"job": job, "step": "after_helper", "event": "read", "method": ah["method"], "sender": me, **rec})
            print(job, "after_helper", rec, flush=True)
    print("requests by method:", REQS, flush=True)
    print(f"sent (all sets): {sent} / {BUDGET}", flush=True)


if __name__ == "__main__":
    main()
