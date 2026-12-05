"""Studionet helpers for the accepted-messages study (rate-limit aware).

Studionet's public RPC allows 500 requests per hour per caller (error -32029 with
retry_after_seconds), so every raw call goes through rpc(), which counts calls, waits out
rate limits and retries transient errors. genlayer-py calls (send, deploy, appeal) are wrapped
in sdk() with the same back-off.

The throw-away signing key lives OUTSIDE the repository (GLKIT_KEYS, default
~/.config/glkit/keys.json, role "accmsg-runner"); it is created on first use and never printed.
"""
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
RUNS = os.path.join(DATA, "runs.json")
TXLOG = os.path.join(DATA, "txlog.jsonl")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
RPC = "https://studio.genlayer.com/api"
ROLE = "accmsg-runner"
UA = "glkit-research/1.0 (accepted-messages-appeals)"
CALLS = {"n": 0}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


class RpcError(RuntimeError):
    pass


def rpc(method, params, tries=8, timeout=60):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for i in range(tries):
        CALLS["n"] += 1
        try:
            req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                j = json.loads(r.read())
        except Exception as e:  # transient network errors
            last = str(e)[:160]
            time.sleep(4 + 2 * i)
            continue
        err = j.get("error")
        if err:
            if err.get("code") == -32029:
                wait = int((err.get("data") or {}).get("retry_after_seconds") or 30) + 2
                print(f"  rate limited; waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise RpcError(json.dumps(err)[:300])
        return j.get("result")
    raise RpcError(f"{method}: gave up after {tries} tries: {last}")


def sdk(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            s = str(e)
            if "Rate limit" in s or "-32029" in s or "429" in s:
                print("  sdk rate limited; waiting 60s", flush=True)
                time.sleep(60)
                continue
            if i == tries - 1:
                raise
            print("  sdk retry:", s[:160], flush=True)
            time.sleep(6)


def log_tx(kind, h, **meta):
    os.makedirs(DATA, exist_ok=True)
    with open(TXLOG, "a") as f:
        f.write(json.dumps({"t": now(), "kind": kind, "hash": h, **meta}, sort_keys=True) + "\n")


def status(h):
    return rpc("gen_getTransactionStatus", [h], tries=8, timeout=20)


def get_tx(h):
    return rpc("eth_getTransactionByHash", [h], timeout=90)


def balance_parity(addr):
    return int(rpc("eth_getBalance", [addr, "latest"]), 16) % 2


def fund(addr, wei):
    return rpc("sim_fundAccount", [addr, wei])


def load_runs():
    return json.load(open(RUNS)) if os.path.exists(RUNS) else {"network": "studionet", "chain_id": 61999}


def save_runs(runs):
    os.makedirs(DATA, exist_ok=True)
    tmp = RUNS + ".tmp"
    json.dump(runs, open(tmp, "w"), indent=1, sort_keys=True)
    os.replace(tmp, RUNS)


def client():
    """genlayer-py 0.19.2 client on studionet with the throw-away key (created if missing)."""
    from eth_account import Account
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if ROLE not in keys:
        keys[ROLE] = Account.create().key.hex()
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        tmp = KEYS + ".tmp"
        json.dump(keys, open(tmp, "w"))
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    acct = create_account(keys[ROLE])
    return acct, create_client(chain=studionet, account=acct)


def wait_for(h, statuses, timeout=1800, every=2.0, first_sleep=0.0):
    """Poll gen_getTransactionStatus; returns (status, trace) where trace lists (time, status) changes."""
    if first_sleep:
        time.sleep(first_sleep)
    t0, last, trace = time.time(), None, []
    while time.time() - t0 < timeout:
        try:
            st = status(h)
        except RpcError:
            time.sleep(every)
            continue
        if st != last:
            trace.append([now(), st])
            print(f"  {h[:12]} {st} {trace[-1][0]}", flush=True)
            last = st
        if st in statuses:
            return st, trace
        time.sleep(every)
    raise TimeoutError(f"{h} still {last}")
