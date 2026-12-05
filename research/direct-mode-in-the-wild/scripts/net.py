"""Paced, logged, read-only HTTP access to the studionet explorer and RPC.

Every request is appended to data/requests.log (UTC time, method, target, status, bytes) and
counted against a hard budget. Amendment 2: a caller may pass `tag` (an address label such as
A0123) so that third-party contract addresses stay out of the committed log. Requests are spaced at least MIN_GAP seconds apart. Only reads
are issued: GET on the explorer API and the read-only JSON-RPC methods listed in READ_METHODS.
"""
import json
import os
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOG = os.path.join(ROOT, "data", "requests.log")
EXPLORER = "https://explorer-studio.genlayer.com"
RPC = "https://studio.genlayer.com/api"
READ_METHODS = {"gen_getContractCode", "gen_getContractSchema", "gen_getContractNonce"}
BUDGET = int(os.environ.get("DMW_BUDGET", "150"))
MIN_GAP = float(os.environ.get("DMW_MIN_GAP", "20.0"))
_last = [0.0]


def used():
    if not os.path.exists(LOG):
        return 0
    return sum(1 for line in open(LOG) if line.strip())


def _log(kind, target, status, nbytes):
    with open(LOG, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{kind}\t{target}\t{status}\t{nbytes}\n")


def _pace():
    if used() >= BUDGET:
        raise SystemExit(f"request budget {BUDGET} reached")
    wait = _last[0] + MIN_GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()


def get(path):
    _pace()
    req = urllib.request.Request(EXPLORER + path, headers={"User-Agent": "dmw-research/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            body = r.read()
            _log("GET", path, r.status, len(body))
            return json.loads(body)
    except urllib.error.HTTPError as e:
        _log("GET", path, e.code, 0)
        raise


def rpc(method, params, tag=None):
    assert method in READ_METHODS, method
    _pace()
    data = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=data, headers={"Content-Type": "application/json", "User-Agent": "dmw-research/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
        _log("RPC", f"{method}:{tag or (params[0] if params else '')}", r.status, len(body))
        return json.loads(body)
