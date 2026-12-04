"""Shared helpers: studionet RPC, throw-away keys, estimate capture and transaction recording.

Signing keys live OUTSIDE the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json), one
role per transaction type ("feeacc_<type>"), created on first use and never printed.
"""
import json
import os
import time
from datetime import datetime, timezone

import requests
from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
CONTRACT = os.path.join(ROOT, "contracts", "fee_matrix.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
RPC = "https://studio.genlayer.com/api"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=6):
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=120)
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:400])
            return j["result"]
        except Exception as e:
            if i == tries - 1:
                raise
            print("  rpc retry:", str(e)[:160], flush=True)
            time.sleep(5)


def retry(fn, tries=5, wait=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:160], flush=True)
            time.sleep(wait)


def _load_keys():
    return json.load(open(KEYS)) if os.path.exists(KEYS) else {}


def client(role):
    keys = _load_keys()
    if role not in keys:
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        keys = _load_keys()
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        json.dump(keys, open(tmp, "w"))
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    acct = create_account(keys[role])
    c = create_client(chain=studionet, account=acct)
    bal = int(rpc("eth_getBalance", [acct.address, "latest"]), 16)
    if bal < 10 ** 19:
        retry(lambda: c.fund_account(acct.address, 10 ** 21))
    return c, acct


def jsonable(x):
    if isinstance(x, dict):
        return {k: jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, bytes):
        return "0x" + x.hex()
    if isinstance(x, int) and not isinstance(x, bool) and abs(x) > 2 ** 53:
        return str(x)
    return x


def fees_from_estimate(est):
    out = {"distribution": est["distribution"], "feeValue": est["feeValue"]}
    if est.get("messageAllocations") is not None:
        out["messageAllocations"] = est["messageAllocations"]
    return out


def static_estimates(c):
    """The estimates a developer gets without simulating the call."""
    cfg = rpc("sim_getFeeConfig", [])
    sdk_default = c.estimate_transaction_fees()  # what `genlayer estimate-fees` prints with no target
    sdk_r0 = c.estimate_transaction_fees({"rotations": [0], "appealRounds": 0})
    return {
        "studio_default": {"feeValue": int(cfg["defaultFees"]["feeValue"]), "distribution": cfg["defaultFees"]["distribution"]},
        "sdk_default": {"feeValue": sdk_default["feeValue"], "distribution": jsonable(sdk_default["distribution"])},
        "sdk_rotations0": {"feeValue": sdk_r0["feeValue"], "distribution": jsonable(sdk_r0["distribution"])},
        "policy": cfg["policy"],
    }


def wait(h, statuses=("FINALIZED",), timeout=3600, every=6):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        st = (tx or {}).get("status")
        if st != last:
            print(f"  {h[:12]} {st}", flush=True)
            last = st
        if st in statuses:
            return tx
        if st in ("CANCELED",):
            return tx
        time.sleep(every)
    raise TimeoutError(f"{h} still {last}")


def save_raw(name, obj):
    os.makedirs(RAW, exist_ok=True)
    json.dump(obj, open(os.path.join(RAW, name + ".json"), "w"), indent=1)


def append_run(rec):
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "runs.jsonl"), "a") as f:
        f.write(json.dumps(jsonable(rec)) + "\n")
