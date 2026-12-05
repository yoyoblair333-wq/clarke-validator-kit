"""Paced, resumable studionet access for glmultisource.

Adapted from research/decorrelated-consensus/decor/live.py and research/prediction-market-resolution/pmr/chain.py
(same kit): every HTTP request is spaced >= 2.6 s (< 25 a minute) with a custom User-Agent; the throw-away
key lives in ~/.config/glkit/keys.json (override GLKIT_KEYS) under role "glmultisource", written only under
an exclusive lock on keys.json.lock and never printed or saved in this folder. Needs genlayer-py >= 0.19.
"""
import fcntl
import json
import os
import threading
import time

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "glmultisource"
UA = "glkit-glmultisource/1.0 (research; clarke-validator-kit)"
RPC = "https://studio.genlayer.com/api"
GAP = 2.6
_LOCK = threading.Lock()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dump(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str, ensure_ascii=False)
    os.replace(tmp, path)


class Throttle:
    def __init__(self, gap):
        self.gap, self.last, self.count = gap, 0.0, 0

    def wait(self):
        with _LOCK:
            d = self.last + self.gap - time.time()
            if d > 0:
                time.sleep(d)
            self.last = time.time()
            self.count += 1


THROTTLE = Throttle(GAP)


def install_throttle():
    """Every request made through `requests` (genlayer-py uses it) is paced and carries our User-Agent."""
    import requests
    if getattr(requests.sessions.Session, "_gms_paced", False):
        return THROTTLE
    orig = requests.sessions.Session.request

    def request(self, *a, **kw):
        THROTTLE.wait()
        kw.setdefault("timeout", 90)
        h = dict(kw.get("headers") or {})
        h["User-Agent"] = UA
        kw["headers"] = h
        return orig(self, *a, **kw)

    requests.sessions.Session.request = request
    requests.sessions.Session._gms_paced = True
    return THROTTLE


def account(role=ROLE, keys_path=KEYS):
    from eth_account import Account
    os.makedirs(os.path.dirname(keys_path), exist_ok=True)
    with open(keys_path + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(keys_path)) if os.path.exists(keys_path) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            tmp = keys_path + "." + role + ".tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, keys_path)
        return Account.from_key(keys[role])


def client(role=ROLE):
    install_throttle()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = account(role)
    return create_client(chain=studionet, account=create_account(acct.key.hex())), acct


def rpc(method, params, tries=6):
    import requests
    install_throttle()
    last = None
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            j = r.json()
        except Exception as e:  # noqa: BLE001
            last = str(e)[:120]
            time.sleep(10 * (i + 1))
            continue
        if "error" in j:
            if j["error"].get("code") == -32029 or r.status_code == 429:
                last = "-32029"
                time.sleep(20 * (i + 1))
                continue
            raise RuntimeError(str(j["error"])[:300])
        return j["result"]
    raise RuntimeError(f"{method} failed after {tries} tries ({last})")


def readable(x):
    return json.loads(json.dumps(x, default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))


def decode_result(b64):
    """A GenVM result (base64: one result-code byte, then calldata) -> python value, or None."""
    import base64
    from genlayer_py.abi import calldata
    if not b64 or not isinstance(b64, str):
        return None
    try:
        raw = base64.b64decode(b64)
        return calldata.decode(raw[1:]) if raw[:1] == b"\x00" else None
    except Exception:  # noqa: BLE001
        return None


def plain(x):
    """calldata values -> JSON-able python (bytes as hex, addresses as str)."""
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    if isinstance(x, (bytes, bytearray)):
        return x.hex()
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    return str(x)


def returned_value(tx):
    """The leader's returned value of the deciding round, decoded."""
    cd = tx.get("consensus_data") or {}
    lead = cd.get("leader_receipt") or []
    lead = lead if isinstance(lead, list) else [lead]
    for l in lead:
        if isinstance(l, dict):
            v = decode_result(l.get("result"))
            if v is not None:
                return plain(v)
    return None
