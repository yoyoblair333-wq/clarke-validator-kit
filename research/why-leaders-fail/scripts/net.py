"""Paced, budgeted, logged reads from GenLayer Studionet (standard library only).

Every request is appended to data/requests.jsonl (method or path, HTTP status, rate-limit headers, time).
The read budget for the whole study is enforced here (READ_BUDGET), counting both JSON-RPC reads and
the Studio explorer's GET routes, even though the explorer routes are not metered by Studio's RPC limiter.
Back-off: HTTP 429/502/503/504 and JSON-RPC -32029 sleep for Retry-After (or an increasing default).
"""
import json
import os
import time
import urllib.error
import urllib.request

RPC = "https://studio.genlayer.com/api"
EXPLORER = "https://studio.genlayer.com/api/explorer"
UA = "why-leaders-fail/1 (research read-only client)"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(HERE, "data", "requests.jsonl")
READ_BUDGET = 1000
MIN_GAP_S = float(os.environ.get("WLF_MIN_GAP_S", "5"))
_last = [0.0]
RL_HEADERS = ("x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset", "retry-after",
              "x-ratelimit-bucket", "x-ratelimit-tier", "server", "x-studio-version", "x-version")


class BudgetExceeded(RuntimeError):
    pass


def reads_used():
    if not os.path.exists(LOG):
        return 0
    with open(LOG) as f:
        return sum(1 for line in f if line.strip() and json.loads(line).get("kind") == "read")


def _log(entry):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def _pace():
    gap = time.time() - _last[0]
    if gap < MIN_GAP_S:
        time.sleep(MIN_GAP_S - gap)
    _last[0] = time.time()


def _request(url, body, label, kind, tries=8, timeout=60):
    if kind == "read" and reads_used() >= READ_BUDGET:
        raise BudgetExceeded(f"read budget {READ_BUDGET} reached")
    for attempt in range(tries):
        _pace()
        headers = {"User-Agent": UA, "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers)
        t0 = time.time()
        status, hdrs, doc, err = None, {}, None, None
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status = r.status
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                doc = json.load(r)
        except urllib.error.HTTPError as e:
            status = e.code
            hdrs = {k.lower(): v for k, v in (e.headers or {}).items()}
            err = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            err = type(e).__name__ + ": " + str(e)[:120]
        rpc_err = doc.get("error") if isinstance(doc, dict) and body is not None else None
        _log({"kind": kind, "label": label, "status": status, "err": err,
              "rpc_error_code": (rpc_err or {}).get("code") if isinstance(rpc_err, dict) else None,
              "ms": int((time.time() - t0) * 1000), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "headers": {k: hdrs[k] for k in RL_HEADERS if k in hdrs}})
        throttled = status in (429, 502, 503, 504) or (isinstance(rpc_err, dict) and rpc_err.get("code") == -32029)
        if throttled or err and status is None:
            ra = hdrs.get("retry-after")
            wait = float(ra) if ra and ra.replace(".", "", 1).isdigit() else 20 * (attempt + 1)
            time.sleep(min(wait, 900))
            continue
        if err:
            raise RuntimeError(f"{label}: {err}")
        return doc, hdrs
    raise RuntimeError(f"{label}: no answer after {tries} tries")


def rpc(method, params, kind="read"):
    doc, hdrs = _request(RPC, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, method, kind)
    if "error" in doc and doc["error"]:
        raise RuntimeError(f"{method}: {json.dumps(doc['error'])[:300]}")
    return doc.get("result"), hdrs


def explorer(path, label=None):
    doc, hdrs = _request(EXPLORER + path, None, label or path.split("?")[0], "read")
    return doc, hdrs
