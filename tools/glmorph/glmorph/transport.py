"""Studionet / GenLayer Studio transport for the runner, with the kit's etiquette built in:
a shared request bucket (at most PER_MIN HTTP requests in any 60 s, genlayer-py's own calls
included), a User-Agent on every request, throw-away keys created under keys.json.lock and never
printed, and no blind re-send (a failed send raises; the caller decides)."""
import fcntl
import json
import os
import random
import threading
import time

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit/glmorph-1.0 (metamorphic testing; research)"
PER_MIN = 25


class Bucket:
    def __init__(self, per_min):
        self.per_min, self.times, self.lock = per_min, [], threading.Lock()

    def take(self):
        while True:
            with self.lock:
                t = time.time()
                self.times = [x for x in self.times if t - x < 60]
                if len(self.times) < self.per_min:
                    self.times.append(t)
                    return
                wait = 60.5 - (t - self.times[0])
            time.sleep(wait)


BUCKET = Bucket(PER_MIN)


def _post(url, **kw):
    import requests
    BUCKET.take()
    h = dict(kw.pop("headers", None) or {})
    h["User-Agent"] = UA
    h.setdefault("Content-Type", "application/json")
    return requests.post(url, headers=h, timeout=kw.pop("timeout", 90), **kw)


def patch_genlayer_py():
    import types
    import requests
    import genlayer_py.provider.provider as p
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)


def key_for(role):
    """Throw-away key for a role; created and written under keys.json.lock; never printed."""
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role not in keys:
                keys[role] = Account.create().key.hex()
                tmp = KEYS + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[role]
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if i == tries - 1 or "revert" in msg.lower():
                raise
            limited = "32029" in msg or "429" in msg or "rate" in msg.lower()
            print("  retry%s: %s" % (" (rate limited)" if limited else "", msg[:120]), flush=True)
            time.sleep((30 if limited else 8) * (i + 1) + random.random() * 3)


class Studionet:
    """Transport over genlayer-py (studionet by default; pass endpoint for a local Studio). Sending is never retried blindly: a failed send raises, and the
    caller records nothing, so the job is still unsent (no hash) and the budget counted it."""
    def __init__(self, role, endpoint=RPC):
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        patch_genlayer_py()
        acct = create_account(key_for(role))
        self.c = create_client(chain=studionet, endpoint=endpoint, account=acct)
        try:
            self.c.fund_account(acct.address, 10 ** 20)
        except Exception as e:  # noqa: BLE001
            print("fund:", str(e)[:80], flush=True)

    def deploy(self, code, args):
        fees = retry(lambda: self.c.estimate_transaction_fees())
        h = self.c.deploy_contract(code=code, args=args, fees=fees)
        return h if isinstance(h, str) else h.hex()

    def call(self, address, method, args):
        fees = retry(lambda: self.c.estimate_transaction_fees())
        h = self.c.write_contract(address=address, function_name=method, args=args, fees=fees)
        return h if isinstance(h, str) else h.hex()

    def get(self, h):
        try:
            return dict(retry(lambda: self.c.get_transaction(transaction_hash=h), tries=4))
        except Exception as e:  # noqa: BLE001
            print("get", h[:12], str(e)[:80], flush=True)
            return None


