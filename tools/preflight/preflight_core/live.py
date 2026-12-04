"""Studionet client for live runs: paced, retrying, resumable.

Studionet is shared and rate-limited (about 300 requests a minute across every user of the
endpoint). Every request preflight makes goes through one `Pacer`, which spaces them out
(default 60 a minute) and backs off when the endpoint answers -32029 / HTTP 429. Polling uses
`gen_getTransactionByHash` through the same pacer; the SDK's own wait loop is not used because
it is not paced.

Keys are throw-away studionet accounts kept OUTSIDE the repository in GLKIT_KEYS (default
~/.config/glkit/keys.json), under role names `preflight-<n>`. They are never printed, logged or
written anywhere else.
"""
import json
import os
import threading
import time
from datetime import datetime, timezone

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
EXPLORER = "https://explorer-studio.genlayer.com"
RATE_LIMIT_MARKERS = ("-32029", "32029", "429", "rate limit", "too many requests")
TRANSIENT_MARKERS = ("timeout", "timed out", "connection", "temporarily", "502", "503", "504",
                     "remote end closed")
_KEY_LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Pacer:
    """Spaces requests so that at most `rpm` go out per minute, across all threads, and retries
    rate-limit and transient errors with exponential back-off."""

    def __init__(self, rpm=60, sleep=time.sleep, clock=time.monotonic, max_tries=8, log=None):
        self.interval = 60.0 / max(1, rpm)
        self.sleep, self.clock = sleep, clock
        self.max_tries = max_tries
        self.lock = threading.Lock()
        self.next_at = 0.0
        self.requests = 0
        self.backoffs = 0
        self.log = log or (lambda msg: None)

    def _wait_turn(self, weight):
        with self.lock:
            t = self.clock()
            start = max(t, self.next_at)
            self.next_at = start + self.interval * weight
            self.requests += weight
        if start > t:
            self.sleep(start - t)

    def call(self, fn, *args, weight=1, **kwargs):
        delay, attempt = 5.0, 0
        while True:
            self._wait_turn(weight)
            try:
                return fn(*args, **kwargs)
            except Exception as e:                  # noqa: BLE001 - classified below
                attempt += 1
                msg = str(e).lower()
                limited = any(m in msg for m in RATE_LIMIT_MARKERS)
                transient = any(m in msg for m in TRANSIENT_MARKERS)
                if attempt >= self.max_tries or not (limited or transient):
                    raise
                self.backoffs += 1
                self.log("  %s, waiting %.0f s" % ("rate limited" if limited else "RPC hiccup",
                                                   delay))
                self.sleep(delay)
                delay = min(delay * 2, 60.0)


def key_for(role, path=KEYS):
    """The private key for `role`, created on first use. Never printed."""
    from eth_account import Account
    with _KEY_LOCK:
        keys = json.load(open(path)) if os.path.exists(path) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            keys[role] = Account.create().key.hex()
            tmp = path + ".tmp"
            with open(tmp, "w") as fh:
                json.dump(keys, fh)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        return keys[role]


def tx_hash(h):
    return h if isinstance(h, str) else h.hex()


def decided(d):
    life = d.get("lifecycle") or {}
    return bool(life.get("outcome")) or life.get("state") == "finalized"


def finalized(d):
    return (d.get("lifecycle") or {}).get("state") == "finalized"


class Lane:
    """One throw-away account sending transactions one at a time (no nonce races)."""

    def __init__(self, idx, pacer, log=print):
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        self.idx, self.pacer, self.log = idx, pacer, log
        self.role = "preflight-%d" % idx
        acct = create_account(key_for(self.role))
        self.address = acct.address
        self.client = create_client(chain=studionet, account=acct)

    def fund(self):
        try:
            self.pacer.call(self.client.fund_account, self.address, 10 ** 20)
        except Exception as e:                      # noqa: BLE001 - funding is best effort
            self.log("lane %d: funding skipped (%s)" % (self.idx, str(e)[:60]))

    def deploy(self, src, args):
        fees = self.pacer.call(self.client.estimate_transaction_fees)
        h = tx_hash(self.pacer.call(self.client.deploy_contract, code=src, args=args, fees=fees,
                                    weight=3))
        d = self.wait(h, decided)
        addr = (d.get("data") or {}).get("contract_address") or d.get("recipient") \
            or d.get("to_address")
        return h, addr, d

    def send(self, address, method, args):
        fees = self.pacer.call(self.client.estimate_transaction_fees)
        return tx_hash(self.pacer.call(self.client.write_contract, address=address,
                                       function_name=method, args=args, fees=fees, weight=3))

    def get(self, h):
        return dict(self.pacer.call(self.client.get_transaction, transaction_hash=h))

    def wait(self, h, until, poll=5.0, timeout=900.0):
        t0 = time.monotonic()
        while True:
            d = self.get(h)
            if until(d):
                return d
            if time.monotonic() - t0 > timeout:
                raise TimeoutError("transaction %s not %s after %.0f s"
                                   % (h[:12], until.__name__, timeout))
            time.sleep(poll)


class Reader:
    """Read-only client for collecting finished transactions (no key)."""

    def __init__(self, pacer):
        from genlayer_py import create_client
        from genlayer_py.chains import studionet
        self.pacer = pacer
        self.client = create_client(chain=studionet)

    def get(self, h):
        return dict(self.pacer.call(self.client.get_transaction, transaction_hash=h))
