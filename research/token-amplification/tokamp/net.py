"""Network etiquette shared by every studionet request this study makes.

One throttle spaces every HTTP request at least 2.6 s apart (< 25 a minute) and sets a custom
User-Agent; the same pattern as ../receipts-atlas/atlas/live.py. The throw-away key lives in
~/.config/glkit/keys.json under role "tokamp", is written only under an exclusive lock on
keys.json.lock, and is never printed.
"""
import json
import os
import time

RPC = "https://studio.genlayer.com/api"
UA = "glkit-token-amplification/1.0 (research; clarke-validator-kit)"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "tokamp"
GAP_S = 2.6


class Throttle:
    def __init__(self, gap):
        self.gap, self.last, self.count = gap, 0.0, 0

    def wait(self):
        d = self.last + self.gap - time.time()
        if d > 0:
            time.sleep(d)
        self.last = time.time()
        self.count += 1


_T = None


def install_throttle(gap=GAP_S):
    """Patch requests so every call (ours and the SDK's) is throttled and carries our User-Agent."""
    global _T
    if _T is not None:
        return _T
    import requests
    _T = Throttle(gap)
    orig = requests.sessions.Session.request

    def request(self, *a, **kw):
        _T.wait()
        kw.setdefault("timeout", 120)
        h = dict(kw.get("headers") or {})
        h["User-Agent"] = UA
        kw["headers"] = h
        return orig(self, *a, **kw)

    requests.sessions.Session.request = request
    return _T


def rpc(method, params, tries=8):
    import requests
    install_throttle()
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:
            if i == tries - 1:
                raise
            slow = "32029" in str(e) or "429" in str(e)
            time.sleep((30 if slow else 5) + 3 * i)


def account(role=ROLE, keys_path=KEYS):
    """Throw-away key for `role`, created on first use under an exclusive lock (other kit tools share the file)."""
    import fcntl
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
