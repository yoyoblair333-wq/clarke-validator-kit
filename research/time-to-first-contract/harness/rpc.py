"""Standard-library JSON-RPC reads against GenLayer Studionet (no SDK).

Polite by design: a fixed User-Agent, at most one request per call, and a back-off on
rate limiting (JSON-RPC error -32029 or HTTP 429). Used only to confirm, independently of
the tool under test, what a route's transactions did.
"""
import json
import time
import urllib.error
import urllib.request

STUDIONET = "https://studio.genlayer.com/api"
UA = "glkit-ttfc/0.1 (+research/time-to-first-contract)"
DECIDED = ("ACCEPTED", "FINALIZED")
TERMINAL = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")


class RateLimited(Exception):
    pass


def rpc(method, params, url=STUDIONET, tries=6):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for i in range(tries):
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                out = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(60 * (i + 1))
                continue
            raise
        err = out.get("error")
        if err:
            if err.get("code") == -32029:
                time.sleep(60 * (i + 1))
                continue
            raise RuntimeError(f"{method}: {err}")
        return out.get("result")
    raise RateLimited(method)


def tx_summary(h):
    t = rpc("eth_getTransactionByHash", [h]) or {}
    return {
        "hash": h,
        "status": t.get("status") or t.get("statusName"),
        "result_name": t.get("result_name"),
        "exec": t.get("txExecutionResultName"),
        "to": t.get("to_address"),
        "from": t.get("from_address"),
        "type": t.get("type"),
    }


def confirm(h, limit_s=900, every_s=25):
    """Poll one transaction until it reaches a terminal status (or the limit)."""
    t0 = time.monotonic()
    misses = 0
    while True:
        try:
            s = tx_summary(h)
        except Exception as e:  # not found, or a transient error
            s = {"hash": h, "status": None, "error": str(e)[:200]}
        if s.get("status") is None:
            misses += 1  # a printed hash that is not a transaction (e.g. a code hash) is dropped after one look (the tools print hashes only after the transaction is decided)
        if s.get("status") in TERMINAL or misses >= 1 or time.monotonic() - t0 > limit_s:
            s["confirm_wait_s"] = round(time.monotonic() - t0, 1)
            return s
        time.sleep(every_s)


def nonce(address):
    return int(rpc("eth_getTransactionCount", [address, "latest"]), 16)
