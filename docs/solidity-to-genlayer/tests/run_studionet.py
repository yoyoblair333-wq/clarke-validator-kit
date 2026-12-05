#!/usr/bin/env python3
"""Studionet half of the suite: deploy the guide's contracts and run the steps in PLAN.

    python tests/run_studionet.py            # with genlayer-py 0.19.2
    python tests/run_studionet.py --dry-run  # print the plan and the transaction count
    python tests/run_studionet.py --reread-errors  # repeat failed reads to record the full RPC error

Accounts come from ~/.config/glkit/keys.json, roles "s2g-runner" (sends almost everything)
and "s2g-outsider" (the one call that must be refused). A role that is missing is created
under an exclusive lock on keys.json.lock. Key material is never printed or logged.

Logs (append-only, so an interrupted run resumes without re-sending anything):
  data/studionet.jsonl   one record per step result (reads, receipts, schemas)
  data/receipts/<step>.json   the full receipt of every transaction
  data/requests.log      one line per JSON-RPC request: time, method, HTTP status, seconds
A transaction whose hash is in the log is never sent again; it is only polled.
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
import genlayer_py.provider.provider as glprov
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet
from genlayer_py.types import CalldataAddress

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
UA = "glkit-s2g/1.0 (GenLayer validator kit docs; solidity-to-genlayer)"
MIN_GAP = 1.2  # seconds between requests: the anonymous studionet quota (500/hour) is shared
LICENSE_URL = "https://raw.githubusercontent.com/genlayerlabs/genvm/387e1a66e920cb2dfadcdce40ab2d28da02efd1e/LICENSE"
U256_MAX = 2 ** 256 - 1
MAX_RETRIES = 2  # amendment A3: at most 2 extra transactions, so at most 27 in all
FRESH = "0x" + "5a" * 20  # an address no test ever writes

_last, _lock, _real_post = [0.0], threading.Lock(), requests.post
NREQ = [0]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _logged_post(url, json=None, headers=None, **kw):
    with _lock:
        wait = _last[0] + MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        NREQ[0] += 1
    h = dict(headers or {})
    h["User-Agent"] = UA
    kw.pop("timeout", None)
    t0 = time.time()
    status = "exc"
    try:
        r = _real_post(url, json=json, headers=h, timeout=180, **kw)
        status = str(r.status_code)
        return r
    finally:
        method = (json or {}).get("method") if isinstance(json, dict) else "batch"
        with open(os.path.join(DATA, "requests.log"), "a") as f:
            f.write(f"{now()} {method} {status} {time.time() - t0:.2f}\n")


glprov.requests.post = _logged_post

# genlayer-py keeps only the code and message of a JSON-RPC error; keep the whole error object
# (its "data" carries GenVM's reason) so a failed read records why it failed (amendment A2).
_LAST_ERR = threading.local()
_orig_raise = glprov.GenLayerProvider._raise_on_error


def _keep_error(self, resp, ctx):
    if resp.get("error"):
        _LAST_ERR.value = resp["error"]
    return _orig_raise(self, resp, ctx)


glprov.GenLayerProvider._raise_on_error = _keep_error


def role_key(role):
    with open(KEYS + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role not in keys:
                keys[role] = Account.create().key.hex()
                tmp = KEYS + ".s2g.tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[role]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def code_of(name):
    return open(os.path.join(ROOT, "contracts", name)).read()


# Each step: (id, kind, target, method_or_contract, args, options). Kinds:
#   deploy  target=name for later steps, method=contract file, args=constructor args
#   write   a transaction; options: value, account ("outsider"), wait ("decided" | "finalized")
#   read    gen_call; never a transaction
#   schema  the contract's public schema (gen_getContractSchema)
#   poll    re-read until options["until"] matches, at most options["tries"] times
# Arguments: "$addr:NAME" is a deployed contract (as an Address), "$me" the runner account as a
# hex string, "$me_addr" the same as an Address, "$fresh" an Address nothing ever wrote,
# "$code:FILE" the bytes of a contract file.
PLAN = [
    # P01, P02, P07, P08
    ("sb.deploy", "deploy", "SB", "storage_basics.py", [], {}),
    ("sb.get_count", "read", "SB", "get_count", [], {}),
    ("sb.count_field", "read", "SB", "count", [], {}),
    ("sb.missing_key", "read", "SB", "balance_of_unchecked", [FRESH], {}),
    ("sb.missing_key_get", "read", "SB", "balance_of", [FRESH], {}),
    # amendment A5: the two reads above passed the address as a str; repeat them with an Address
    ("sb.missing_key.addr", "read", "SB", "balance_of_unchecked", ["$fresh"], {}),
    ("sb.missing_key_get.addr", "read", "SB", "balance_of", ["$fresh"], {}),
    ("sb.tuple", "read", "SB", "summary_tuple", [], {}),
    ("sb.set_undeclared", "write", "SB", "set_undeclared", [7], {}),
    ("sb.max_fee_after", "read", "SB", "max_fee", [], {}),
    # P09, P11, P13, P17, P18, P19, P20
    ("d.deploy", "deploy", "D", "dispatch.py", [30], {}),
    ("d.schema", "schema", "D", None, [], {}),
    ("d.set_fee_broken", "read", "D", "set_fee_broken", [55], {}),
    ("d.set_fee_read", "read", "D", "set_fee", [55], {}),
    ("d.init_again", "read", "D", "__init__", [99], {}),
    ("d.whoami", "read", "D", "whoami", [], {}),
    ("d.is_owner", "read", "D", "is_owner", [], {}),
    ("d.is_owner_by_string", "read", "D", "is_owner_by_string", ["$me"], {}),
    ("d.touch1", "read", "D", "touch_in_view", [], {}),
    ("d.touches", "read", "D", "get_touches", [], {}),
    ("d.touch2", "read", "D", "touch_in_view", [], {}),
    ("d.fee_for", "read", "D", "_fee_for", [10000], {}),
    ("d.quote", "read", "D", "quote", [10000], {}),
    ("d.deposit", "write", "D", "deposit", [], {"value": 1000}),
    ("d.balance_after_deposit", "read", "D", "contract_balance", [], {}),
    ("d.register_with_value", "write", "D", "register", [], {"value": 1}),
    ("d.withdraw", "write", "D", "withdraw", [400], {"wait": "finalized"}),
    ("d.seen_after_send", "read", "D", "get_balance_seen_after_send", [], {}),
    ("d.balance_after_finalized", "poll", "D", "contract_balance", [], {"until": 600, "tries": 8}),
    ("d.deposit_left", "read", "D", "deposit_of", ["$me"], {}),
    ("d.deposit_left.addr", "read", "D", "deposit_of", ["$me_addr"], {}),
    # P20 again, amendment A4: pay an account out through an EVM interface (an external message)
    ("w.deploy", "deploy", "W", "vault.py", [], {}),
    ("w.deposit", "write", "W", "deposit", [], {"value": 1000}),
    ("w.withdraw", "write", "W", "withdraw", [400], {"wait": "finalized"}),
    ("w.seen_after_send", "read", "W", "get_balance_seen_after_send", [], {}),
    ("w.balance_after_finalized", "poll", "W", "contract_balance", [], {"until": 600, "tries": 8}),
    ("w.deposit_left", "read", "W", "deposit_of", ["$me_addr"], {}),
    # P14, P15, P16
    ("e.deploy", "deploy", "E", "errors.py", [], {}),
    ("e.withdraw", "write", "E", "withdraw", [1000], {}),
    ("e.withdraw_assert", "write", "E", "withdraw_with_assert", [1000], {}),
    ("e.state0", "read", "E", "state", [], {}),
    ("e.revert", "write", "E", "write_then_revert", [], {}),
    ("e.state1", "read", "E", "state", [], {}),
    ("e.catch", "write", "E", "write_then_catch", [], {}),
    ("e.state2", "read", "E", "state", [], {}),
    # P21, P22, P23
    ("n.deploy", "deploy", "N", "numbers.py", [], {}),
    ("n.add_in_memory", "read", "N", "add_in_memory", [U256_MAX, 1], {}),
    ("n.echo_u8_300", "read", "N", "echo_u8", [300], {}),
    ("n.echo_u8_minus5", "read", "N", "echo_u8", [-5], {}),
    ("n.div_floor", "read", "N", "div_floor", [-7, 2], {}),
    ("n.div_like_solidity", "read", "N", "div_like_solidity", [-7, 2], {}),
    ("n.mod_floor", "read", "N", "mod_floor", [-7, 2], {}),
    ("n.div_true", "read", "N", "div_true", [7, 2], {}),
    ("n.hashes", "read", "N", "hashes", [""], {}),
    # P10, P24, P25
    ("v.deploy", "deploy", "V", "env.py", [], {}),
    ("v.send", "write", "V", "send", ["$fresh", 5], {}),
    ("v.sends", "read", "V", "get_sends", [], {}),
    ("v.event_fields", "read", "V", "event_fields", ["$addr:SB", "$addr:D"], {}),
    ("v.stamp", "write", "V", "stamp", [], {}),
    ("v.stamps", "read", "V", "stamps", [], {}),
    ("v.message_fields", "read", "V", "message_fields", [], {}),
    ("v.roll1", "read", "V", "roll", [], {}),
    ("v.roll2", "read", "V", "roll", [], {}),
    ("v.roll_seeded_a", "read", "V", "roll_seeded", ["a"], {}),
    ("v.roll_seeded_b", "read", "V", "roll_seeded", ["b"], {}),
    # P12, P26, P27
    ("ce.deploy", "deploy", "CE", "callee.py", [], {}),
    ("cr.deploy", "deploy", "CR", "caller.py", ["$addr:CE"], {}),
    ("cr.callee_hits0", "read", "CR", "callee_hits", [], {}),
    ("cr.callee_sees", "read", "CR", "callee_sees", [], {}),
    ("ce.direct_view", "read", "CE", "who_called_view", [], {}),
    ("cr.poke_ok", "write", "CR", "poke", [False], {"wait": "finalized"}),
    ("cr.log1", "read", "CR", "get_log", [], {}),
    ("ce.hits_after_ok", "poll", "CE", "get_hits", [], {"until": 1, "tries": 8}),
    ("ce.last_caller", "read", "CE", "last_caller", [], {}),
    ("cr.callee_hits1", "read", "CR", "callee_hits", [], {}),
    ("cr.poke_fail", "write", "CR", "poke", [True], {"wait": "finalized", "requires_ok": "cr.poke_ok"}),
    ("cr.log2", "read", "CR", "get_log", [], {}),
    ("ce.hits_after_fail", "poll", "CE", "get_hits", [], {"until": 101, "tries": 4}),
    # P28
    ("u.deploy", "deploy", "U", "upgradable_v1.py", ["hello"], {}),
    ("u.version0", "read", "U", "version", [], {}),
    ("u.upgrade", "write", "U", "upgrade", ["$code:upgradable_v2.py"], {}),
    ("u.version1", "read", "U", "version", [], {}),
    ("u.note1", "read", "U", "get_note", [], {}),
    ("u.edits1", "read", "U", "get_edits", [], {}),
    ("u.outsider_upgrade", "write", "U", "upgrade", ["$code:upgradable_v1.py"], {"account": "outsider"}),
    ("u.version2", "read", "U", "version", [], {}),
    # P29, P30
    ("o.deploy", "deploy", "O", "oracle.py", [LICENSE_URL], {}),
    ("o.refresh", "write", "O", "refresh", [], {}),
    ("o.ask", "write", "O", "ask", [], {}),
    ("o.state", "read", "O", "get_state", [], {}),
]
TX_KINDS = ("deploy", "write")


def summarize(r):
    r = dict(r)
    cd = r.get("consensus_data") or {}
    lr = (cd.get("leader_receipt") or [{}])[0] or {}
    g = lr.get("genvm_result") or {}
    return {
        "status": "CANCELED" if (r.get("lifecycle") or {}).get("state") == "canceled" else r.get("status"),
        "lifecycle": r.get("lifecycle"),
        "status_name": r.get("status_name"),
        "consensus_error": cd.get("error"),
        "result_name": r.get("result_name"),
        "tx_execution_result": r.get("txExecutionResultName"),
        "leader_result": lr.get("result"),
        "leader_execution_result": lr.get("execution_result"),
        "stderr_tail": (g.get("stderr") or "")[-1500:],
        "votes": cd.get("votes"),
        "contract_address": (r.get("data") or {}).get("contract_address") if isinstance(r.get("data"), dict) else None,
        "to_address": r.get("to_address") or r.get("recipient"),
        "value": r.get("value"),
    }


def _default(o):
    if isinstance(o, (bytes, bytearray)):
        return o.hex()
    if isinstance(o, CalldataAddress):
        return {"$address": o.as_hex}
    return str(o)


def _strip(o):
    """Drop node_config (validator model and provider settings): no check uses it."""
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k != "node_config"}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o


def jsonable(x):
    return _strip(json.loads(json.dumps(x, default=_default)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--reread-errors", action="store_true", help="repeat failed reads, keeping the RPC error object")
    a = ap.parse_args()
    ntx = sum(1 for s in PLAN if s[1] in TX_KINDS)
    print(f"{len(PLAN)} steps, {ntx} transactions", flush=True)
    if a.dry_run:
        for s in PLAN:
            print(" ", s[0], s[1], s[2], s[3], s[5] or "")
        return
    os.makedirs(os.path.join(DATA, "receipts"), exist_ok=True)
    out = os.path.join(DATA, "studionet.jsonl")
    log = {}
    if os.path.exists(out):
        for line in open(out):
            e = json.loads(line)
            log.setdefault(e["step"], {})[e["event"]] = e

    def emit(rec):
        rec["at"] = now()
        with open(out, "a") as f:
            f.write(json.dumps(jsonable(rec), sort_keys=True) + "\n")
        log.setdefault(rec["step"], {})[rec["event"]] = rec

    me = create_account(role_key("s2g-runner"))
    outsider = create_account(role_key("s2g-outsider"))
    client = create_client(chain=studionet, account=me)
    if "setup" not in log:
        for acct in (me, outsider):
            try:
                client.fund_account(acct.address, 10 ** 21)
            except Exception as e:  # noqa: BLE001
                print("fund:", str(e)[:120], flush=True)
        emit({"step": "setup", "event": "setup", "runner": me.address, "outsider": outsider.address})
    fees = client.estimate_transaction_fees()
    addrs = {}
    for st in log.values():
        if "deployed" in st:
            addrs[st["deployed"]["name"]] = st["deployed"]["address"]

    def resolve(v):
        if isinstance(v, str) and v.startswith("$addr:"):
            return CalldataAddress(addrs[v[6:]])  # an Address argument, not a hex string
        if v == "$me":
            return me.address  # deliberately a str (pattern 11 compares it with an Address)
        if v == "$me_addr":
            return CalldataAddress(me.address)
        if v == "$fresh":
            return CalldataAddress(FRESH)
        if isinstance(v, str) and v.startswith("$code:"):
            return code_of(v[6:]).encode("utf-8")
        return v

    def wait(h, until):
        for attempt in range(3):
            try:
                r = dict(client.wait_for_transaction_receipt(
                    transaction_hash=h, wait_until="decided", interval=15000, retries=40))
                if until == "finalized" and (r.get("lifecycle") or {}).get("state") != "canceled":
                    r = dict(client.wait_for_transaction_receipt(
                        transaction_hash=h, wait_until="finalized", interval=15000, retries=40))
                return r
            except Exception as e:  # noqa: BLE001
                if "-32029" in str(e) or "Rate limit" in str(e):
                    print("  rate limited; sleeping 120 s", flush=True)
                    time.sleep(120)
                    continue
                print("  wait retry:", str(e)[:160], flush=True)
                time.sleep(10)
        raise RuntimeError("receipt not available for " + h)

    def read(target, method, args, account=None):
        _LAST_ERR.value = None
        try:
            v = client.read_contract(address=addrs[target], function_name=method,
                                     args=[resolve(x) for x in args], account=account)
            return {"ok": True, "type": type(v).__name__, "value": v}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)[:3000], "rpc_error": getattr(_LAST_ERR, "value", None)}

    if a.reread_errors:
        # Amendment A2: repeat each failed read once, keeping the full JSON-RPC error object.
        for sid, kind, target, method, args, opt in PLAN:
            st = log.get(sid, {})
            if kind == "read" and st.get("done", {}).get("ok") is False and "reread" not in st:
                res = read(target, method, args)
                emit({"step": sid, "event": "reread", "kind": kind, "method": method, **res})
                print(f"{sid} reread: {str(res)[:300]}", flush=True)
        print(f"finished; requests this run: {NREQ[0]}", flush=True)
        return

    plan = []
    for step in PLAN:
        plan.append(step)
        if step[1] in TX_KINDS:
            # Amendment A3: a transaction the network cancels (status CANCELED) is sent once more
            # under "<id>.retry"; the retry runs only if the first attempt was canceled.
            plan.append((step[0] + ".retry",) + step[1:5] + (dict(step[5], retry_of=step[0]),))
    for sid, kind, target, method, args, opt in plan:
        st = log.get(sid, {})
        if opt.get("retry_of"):
            first = log.get(opt["retry_of"], {}).get("done", {})
            if str((first.get("receipt") or {}).get("status")).upper() != "CANCELED":
                continue
            used = sum(1 for k in log if k.endswith(".retry") and "sent" in log[k])
            if "sent" not in st and used >= MAX_RETRIES:
                print(f"{sid}: retry budget used up", flush=True)
                continue
        if opt.get("requires_ok") and "sent" not in st:
            # Amendment A6: skip a message transaction when the previous one was canceled twice.
            dep = [log.get(k, {}).get("done", {}) for k in (opt["requires_ok"], opt["requires_ok"] + ".retry")]
            if not any(r.get("receipt") and ((r["receipt"].get("lifecycle") or {}).get("state") != "canceled") for r in dep):
                if "done" not in st:
                    emit({"step": sid, "event": "done", "kind": kind, "skipped": "amendment A6: " +
                          opt["requires_ok"] + " and its retry were canceled"})
                print(f"{sid}: skipped (A6)", flush=True)
                continue
        if kind in TX_KINDS:
            if "done" in st:
                continue
            acct = outsider if opt.get("account") == "outsider" else me
            if "sent" not in st:
                try:
                    if kind == "deploy":
                        h = client.deploy_contract(code=code_of(method), args=[resolve(x) for x in args],
                                                   account=acct, fees=fees)
                    else:
                        h = client.write_contract(address=addrs[target], function_name=method,
                                                  args=[resolve(x) for x in args], value=opt.get("value", 0),
                                                  account=acct, fees=fees)
                except Exception as e:  # noqa: BLE001
                    emit({"step": sid, "event": "done", "kind": kind, "submit_error": str(e)[:3000]})
                    print(f"{sid}: submit error {str(e)[:160]}", flush=True)
                    continue
                h = h if isinstance(h, str) else h.hex()
                emit({"step": sid, "event": "sent", "kind": kind, "tx": h, "sender": acct.address,
                      "method": method, "value": opt.get("value", 0)})
                st = log[sid]
            h = st["sent"]["tx"]
            r = wait(h, opt.get("wait", "decided"))
            with open(os.path.join(DATA, "receipts", sid + ".json"), "w") as f:
                json.dump(jsonable(r), f, indent=1, sort_keys=True)
            s = summarize(r)
            triggered = None
            if opt.get("wait") == "finalized":
                try:
                    triggered = client.get_triggered_transaction_ids(transaction_hash=h)
                except Exception as e:  # noqa: BLE001
                    triggered = "error: " + str(e)[:300]
            rec = {"step": sid, "event": "done", "kind": kind, "tx": h, "receipt": s, "triggered": triggered}
            if kind == "deploy":
                addr = s.get("contract_address") or s.get("to_address")
                rec.update(name=target, address=addr)
                emit(dict(rec, event="deployed"))
                addrs[target] = addr
            emit(rec)
            print(f"{sid}: {s.get('leader_execution_result')} {str(s.get('leader_result'))[:100]} reqs={NREQ[0]}", flush=True)
        elif kind == "read":
            if "done" in st:
                continue
            res = read(target, method, args)
            emit({"step": sid, "event": "done", "kind": kind, "method": method, "args": [resolve(x) for x in args]
                  if not any(isinstance(x, str) and x.startswith("$code:") for x in args) else "<code>", **res})
            print(f"{sid}: {str(res)[:140]} reqs={NREQ[0]}", flush=True)
        elif kind == "schema":
            if "done" in st:
                continue
            try:
                sch = client.get_contract_schema(address=addrs[target])
                res = {"ok": True, "value": sch}
            except Exception as e:  # noqa: BLE001
                res = {"ok": False, "error": str(e)[:2000]}
            emit({"step": sid, "event": "done", "kind": kind, **res})
            print(f"{sid}: {str(res)[:140]}", flush=True)
        elif kind == "poll":
            if "done" in st:
                continue
            seen = []
            for i in range(opt["tries"]):
                res = read(target, method, args)
                seen.append({"at": now(), **res})
                if res.get("ok") and res.get("value") == opt["until"]:
                    break
                time.sleep(20)
            emit({"step": sid, "event": "done", "kind": kind, "method": method, "until": opt["until"],
                  "reads": seen, **seen[-1]})
            print(f"{sid}: {[x.get('value', x.get('error', '')[:40]) for x in seen]}", flush=True)
    print(f"finished; requests this run: {NREQ[0]}", flush=True)


if __name__ == "__main__":
    main()
