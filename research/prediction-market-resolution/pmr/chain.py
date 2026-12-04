"""Thin, paced access to GenLayer studionet: JSON-RPC with -32029 backoff, throw-away keys, sim calls.

Keys live outside the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json) and are never printed.
"""
import json
import os
import threading
import time

import requests

RPC = "https://studio.genlayer.com/api"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
_LOCK = threading.Lock()
_LAST = [0.0]
MIN_GAP = 0.35            # seconds between our requests: at most ~170/min, well under the shared 300/min


class RpcError(RuntimeError):
    pass


def _pace():
    with _LOCK:
        wait = _LAST[0] + MIN_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _LAST[0] = time.time()


def rpc(method, params, tries=8, timeout=120):
    last = None
    for i in range(tries):
        _pace()
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
            j = r.json()
        except (requests.RequestException, ValueError) as e:
            last = str(e)[:120]
            time.sleep(5 * (i + 1))
            continue
        if "error" in j:
            if j["error"].get("code") == -32029 or r.status_code == 429:
                last = "-32029"
                time.sleep(15 * (i + 1))
                continue
            raise RpcError(str(j["error"])[:400])
        return j["result"]
    raise RpcError(f"{method} failed after {tries} tries ({last})")


def account(role):
    """A throw-away key for `role`, created on first use. Returns an eth_account LocalAccount.
    Other tools share the key file, so the read-modify-write happens under a file lock."""
    import fcntl
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with _LOCK, open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".pmr.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return Account.from_key(keys[role])


def client(role):
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(account(role).key.hex())
    c = create_client(chain=studionet, account=acct)
    return c, acct
