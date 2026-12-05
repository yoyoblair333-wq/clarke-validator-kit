"""C3: confirm each reachable candidate end to end on GenLayer studionet.

    work/venv/bin/python -m cdfuzz.live plan      list probes and the transaction budget (no network)
    work/venv/bin/python -m cdfuzz.live run       deploy once, then every probe not yet done (resumable)
    work/venv/bin/python -m cdfuzz.live diagnose  re-issue failed reads as raw gen_call, keep the node's error
    work/venv/bin/python -m cdfuzz.live status

Rules this file enforces (studionet is shared):
  * at most PER_MIN = 20 HTTP requests in any 60 s (prereg ceiling 25), across genlayer-py's own
    requests too, every one with this tool's User-Agent;
  * at most MAX_TX = 20 transactions in total, deploy included; each is reserved before it is sent;
    a probe that already has a hash is looked up by that hash, never sent again;
  * one throw-away key, role "cdfuzz", in ~/.config/glkit/keys.json (outside the repository),
    created and read only while holding an exclusive lock on keys.json.lock, never printed.

Calldata is sent as exact bytes: genlayer-py 0.19.2's transport is used unchanged except that its
calldata encoder is replaced, per call, by a function returning the probe's bytes. For the
genlayer-js probes those bytes are what genlayer-js 2.2.0's own encode(makeCalldataObject(...))
returns (cdfuzz/js_calldata.mjs), so the node sees exactly what that SDK would send.
"""
import fcntl
import json
import os
import random
import subprocess
import sys
import threading
import time
import types
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cdfuzz import specref  # noqa: E402

RUN = os.path.join(ROOT, "data", "live", "run.json")
CONTRACT = os.path.join(ROOT, "contracts", "calldata_echo.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "cdfuzz"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (calldata-difffuzz)"
MAX_TX = 20
PER_MIN = 20
TERMINAL = ("FINALIZED", "CANCELED", "UNDETERMINED")
LOCK = threading.Lock()
NODE_DIR = os.path.join(ROOT, "work", "node")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Bucket:
    def __init__(self, per_min):
        self.per_min, self.times, self.lock, self.count = per_min, [], threading.Lock(), 0

    def take(self):
        while True:
            with self.lock:
                t = time.time()
                self.times = [x for x in self.times if t - x < 60]
                if len(self.times) < self.per_min:
                    self.times.append(t)
                    self.count += 1
                    return
                wait = 60 - (t - self.times[0]) + 0.1
            time.sleep(wait)


BUCKET = Bucket(PER_MIN)
REQLOG = []


def _post(url, **kw):
    import requests
    BUCKET.take()
    h = dict(kw.pop("headers", None) or {})
    h["User-Agent"] = UA
    h.setdefault("Content-Type", "application/json")
    body = kw.get("json") or (json.loads(kw["data"]) if isinstance(kw.get("data"), (str, bytes)) else {})
    r = requests.post(url, headers=h, timeout=kw.pop("timeout", 60), **kw)
    REQLOG.append({"t": time.time(), "method": (body or {}).get("method"), "status": r.status_code})
    return r


def _patch_transport():
    import requests
    import genlayer_py.provider.provider as p
    if not getattr(p, "_cdf_patched", False):
        p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
        p._cdf_patched = True


def rpc(method, params, tries=6):
    for i in range(tries):
        try:
            r = _post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:400])
            return j["result"]
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep((30 if "429" in str(e) else 6) * (i + 1) + random.random() * 3)


# ------------------------------------------------------------------------------- key, never printed

def _key():
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                from eth_account import Account
                keys[ROLE] = Account.create().key.hex()
                tmp = KEYS + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[ROLE]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def client():
    _patch_transport()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(_key())
    c = create_client(chain=studionet, account=acct)
    bal = int(rpc("eth_getBalance", [acct.address, "latest"]), 16)
    if bal < 10 ** 19:
        for i in range(4):
            try:
                c.fund_account(acct.address, 10 ** 21)
                break
            except Exception:  # noqa: BLE001
                time.sleep(15 * (i + 1))
    return c, acct.address


class RawCalldata:
    """Context manager: genlayer-py's next encode() returns these bytes instead."""

    def __init__(self, raw):
        self.raw = raw

    def __enter__(self):
        import genlayer_py.contracts.actions as A
        self.A, self.orig = A, A.calldata
        A.calldata = types.SimpleNamespace(encode=lambda _obj: self.raw, decode=self.orig.decode)

    def __exit__(self, *a):
        self.A.calldata = self.orig


# ----------------------------------------------------------------------------------------- probes

def _u(i):
    out = bytearray()
    specref.enc_uleb(i, out)
    return bytes(out)


def call(method, arg_raw: bytes, trailing=b"") -> bytes:
    """{"": method, "args": [<arg_raw>]} with the argument inserted as raw bytes."""
    return (_u((2 << 3) | 6) + _u(0) + specref.encode(method) + _u(4) + b"args" + _u((1 << 3) | 5) + arg_raw
            + trailing)


def js_calldata(method, args):
    p = subprocess.run(["node", "js_calldata.mjs"], input=json.dumps({"method": method, "args": args}),
                       capture_output=True, text=True, cwd=NODE_DIR, check=True)
    return bytes.fromhex(p.stdout.strip())


def js_decode(h, timeout_ms=3000):
    p = subprocess.run(["node", "js_calldata.mjs"], input=json.dumps({"decode": h, "timeout_ms": timeout_ms}),
                       capture_output=True, text=True, cwd=NODE_DIR, timeout=120)
    return json.loads(p.stdout.strip() or "{}")


def U(s):
    return {"$u16": [ord(c) for c in s]}


def probes():
    """(key, kind, candidate, method, raw-builder, prediction). Built lazily so `plan` needs no node."""
    # total container depth counted from the root map: root map (1) + args array (2) + k nested lists
    nest = lambda total: _u((1 << 3) | 5) * (total - 3) + _u((0 << 3) | 5)  # noqa: E731
    return [
        ("R00_control_s", "read", "control", "s", lambda: call("s", specref.encode("a")), "[1, [97]]"),
        ("R00_control_m", "read", "control", "m", lambda: call("m", specref.encode({"a": 1, "b": 2})), "a then b"),
        ("R01_js_lone_surrogate", "read", "D1", "s", lambda: js_calldata("s", [U("\ud800")]),
         "accepted; contract sees U+FFFD (65533), not the surrogate the caller passed"),
        ("R02_js_surrogate_keys_unsorted", "read", "D2", "m",
         lambda: js_calldata("m", [{"$map": [[U("\ud800"), 1], [U(""), 2]]}]), "rejected: keys out of order"),
        ("R03_js_surrogate_keys_duplicate", "read", "D2", "m",
         lambda: js_calldata("m", [{"$map": [[U("\ud800"), 1], [U("\udc00"), 2]]}]), "rejected: duplicate key"),
        ("R04_overlong_header", "read", "D3", "s", lambda: call("s", b"\x8c\x00a"), "rejected (genlayer-js/py accept)"),
        ("R05_dup_key", "read", "D3", "m",
         lambda: call("m", _u((2 << 3) | 6) + b"\x01a\x00\x01a\x10"), "rejected (genlayer-js accepts)"),
        ("R06_unsorted_key", "read", "D3", "m",
         lambda: call("m", _u((2 << 3) | 6) + b"\x01b\x00\x01a\x00"), "rejected (genlayer-js accepts)"),
        ("R07_bad_utf8", "read", "D3", "s", lambda: call("s", b"\x0c\xff"), "rejected (genlayer-js accepts as U+FFFD)"),
        ("R08_trailing", "read", "D3", "s", lambda: call("s", specref.encode("a"), b"\x00"), "rejected by all"),
        ("R09_depth_128", "read", "D4", "depth", lambda: call("depth", nest(128)), "total depth 128: py std and rs rc7 accept"),
        ("R11_depth_1100", "read", "D4", "depth", lambda: call("depth", nest(1100)), "total depth 1100: py std RecursionError"),
        ("R12_memoryview_result", "read", "D5", "mv", lambda: call("mv", specref.encode(b"\x01\x02")),
         "result has 01 02 spliced in raw, no bytes header"),
        ("W01_js_lone_surrogate_put", "write", "D1", "put", lambda: js_calldata("put", [U("a\ud800")]),
         "finalized; last() == '97,65533'"),
        ("W02_overlong_put", "write", "D3", "put", lambda: call("put", b"\x8c\x00a"), "execution error"),
        ("W03_js_duplicate_key_put", "write", "D2", "put",
         lambda: js_calldata("put", [{"$map": [[U("\ud800"), 1], [U("\udc00"), 2]]}]), "execution error"),
    ]


def load():
    if os.path.exists(RUN):
        return json.load(open(RUN, encoding="utf-8"))
    return {"schema": "calldata-difffuzz.live.v1", "network": "studionet", "rpc": RPC, "max_tx": MAX_TX,
            "per_min": PER_MIN, "ua": UA, "sent": 0, "contract": {}, "probes": {}}


def save(d):
    with LOCK:
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        tmp = RUN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)


def reserve(d):
    if d["sent"] >= MAX_TX:
        return False
    d["sent"] += 1
    save(d)
    return True


def wait_final(h, timeout=1500, every=15):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 3)
    raise TimeoutError("%s still %s" % (h, last))


def trim_tx(tx):
    keep = ("hash", "status", "result_name", "result", "from_address", "to_address", "created_at", "data",
            "consensus_data", "leader_only", "type", "execution_result", "tx_execution_result_name")
    out = {k: tx.get(k) for k in keep if k in tx}
    cd = (tx.get("consensus_data") or {})
    lr = (cd.get("leader_receipt") or [None])
    lr = lr[0] if isinstance(lr, list) and lr else lr
    if isinstance(lr, dict):
        out["leader_receipt"] = {k: lr.get(k) for k in ("execution_result", "result", "genvm_result", "error",
                                                          "calldata", "vote") if k in lr}
        for k in ("result", "genvm_result"):
            if isinstance(out["leader_receipt"].get(k), str) and len(out["leader_receipt"][k]) > 4000:
                out["leader_receipt"][k] = out["leader_receipt"][k][:4000] + "...(trimmed)"
    out.pop("consensus_data", None)
    return out


def deploy(d, c):
    if d["contract"].get("address"):
        return
    if not d["contract"].get("tx"):
        if not reserve(d):
            raise SystemExit("budget spent")
        h = c.deploy_contract(code=open(CONTRACT, encoding="utf-8").read(), args=[],
                              fees=c.estimate_transaction_fees())
        d["contract"]["tx"] = h if isinstance(h, str) else h.hex()
        d["contract"]["sent_at"] = now()
        save(d)
    tx = wait_final(d["contract"]["tx"])
    data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
    d["contract"].update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                          "status": tx.get("status"), "result_name": tx.get("result_name"), "at": now()})
    save(d)
    print("deployed", tx.get("status"), tx.get("result_name"))


def run(d):
    c, _ = client()
    deploy(d, c)
    addr = d["contract"]["address"]
    for key, kind, cand, method, build, pred in probes():
        rec = d["probes"].get(key) or {}
        if rec.get("done"):
            continue
        raw = build()
        rec.update({"kind": kind, "candidate": cand, "method": method, "calldata_hex": raw.hex(), "prediction": pred})
        if kind == "read":
            try:
                with RawCalldata(raw):
                    res = c.read_contract(address=addr, function_name=method, raw_return=True)
                rec.update(ok=True, result_hex=res[2:] if res.startswith("0x") else res)
                rec["genlayer_js_decodes_result_as"] = js_decode(rec["result_hex"], 3000)
                try:
                    from genlayer_py.abi import calldata as cdpy
                    v = cdpy.decode(bytes.fromhex(rec["result_hex"]))
                    rec["genlayer_py_decodes_result_as"] = repr(v)[:300]
                except Exception as e:  # noqa: BLE001
                    rec["genlayer_py_decodes_result_as"] = "ERROR %s: %s" % (type(e).__name__, str(e)[:150])
            except Exception as e:  # noqa: BLE001
                rec.update(ok=False, error="%s: %s" % (type(e).__name__, str(e)[:600]))
            rec["at"] = now()
            rec["done"] = True
        else:
            if not rec.get("tx"):
                if not reserve(d):
                    print("budget spent")
                    return
                with RawCalldata(raw):
                    h = c.write_contract(address=addr, function_name=method, args=[],
                                         fees=c.estimate_transaction_fees())
                rec["tx"] = h if isinstance(h, str) else h.hex()
                rec["sent_at"] = now()
                d["probes"][key] = rec
                save(d)
            tx = wait_final(rec["tx"])
            rec["receipt"] = trim_tx(tx)
            rec["status"] = tx.get("status")
            rec["result_name"] = tx.get("result_name")
            if key == "W01_js_lone_surrogate_put":
                rec["last_after"] = c.read_contract(address=addr, function_name="last")
            rec["genlayer_js_decodes_calldata_as"] = js_decode(raw.hex(), 3000)
            rec["at"] = now()
            rec["done"] = True
        d["probes"][key] = rec
        save(d)
        print("%-34s %s" % (key, (rec.get("result_hex") or rec.get("status") or rec.get("error", ""))[:90]), flush=True)
    d["requests"] = {"total": BUCKET.count, "max_in_60s": _max_window(), "non_200": sum(1 for r in REQLOG if r["status"] != 200)}
    save(d)


def diagnose(d):
    """gen_call errors reach genlayer-py only as "execution failed". Re-issue each failed read once as a
    raw JSON-RPC gen_call (same bytes) and keep the node's own error receipt: result + stderr tail."""
    from genlayer_py.contracts.actions import serialize
    import base64
    c, sender = client()
    addr = d["contract"]["address"]
    for key, rec in sorted(d["probes"].items()):
        if rec.get("kind") != "read" or rec.get("ok") or rec.get("node_error"):
            continue
        raw = bytes.fromhex(rec["calldata_hex"])
        params = [{"type": "read", "to": addr, "from": sender, "data": serialize([raw, b"\x00"]),
                   "transaction_hash_variant": "latest-nonfinal"}]
        j = _post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "gen_call", "params": params}).json()
        rc = (((j.get("error") or {}).get("data") or {}).get("receipt") or {})
        g = rc.get("genvm_result") or {}
        res = rc.get("result")
        rec["node_error"] = {
            "message": (j.get("error") or {}).get("message"), "execution_result": rc.get("execution_result"),
            "result_b64": res, "result_text": base64.b64decode(res).decode("utf-8", "replace") if res else None,
            "stderr_tail": (g.get("stderr") or "")[-700:], "error_description": g.get("error_description"),
            "error_code": g.get("error_code"), "raw_error": str(g.get("raw_error"))[:300] if g.get("raw_error") else None}
        save(d)
        print("%-34s %s | %s" % (key, rec["node_error"]["result_text"], rec["node_error"]["stderr_tail"][-160:].replace("\n", " ")))
    d["requests_diagnose"] = {"total": BUCKET.count, "max_in_60s": _max_window(),
                              "non_200": sum(1 for r in REQLOG if r["status"] != 200)}
    save(d)


def _max_window():
    ts = sorted(r["t"] for r in REQLOG)
    best = j = 0
    for i, t in enumerate(ts):
        while ts[j] < t - 60:
            j += 1
        best = max(best, i - j + 1)
    return best


def main(argv):
    d = load()
    cmd = argv[0] if argv else "status"
    if cmd == "plan":
        ps = probes()
        print("%d probes: %d reads (gen_call), %d writes; + 1 deploy = %d transactions (cap %d)" % (
            len(ps), sum(p[1] == "read" for p in ps), sum(p[1] == "write" for p in ps),
            1 + sum(p[1] == "write" for p in ps), MAX_TX))
        for p in ps:
            print("  %-34s %-5s %-7s %s" % (p[0], p[1], p[2], p[5]))
    elif cmd == "run":
        run(d)
    elif cmd == "diagnose":
        diagnose(d)
    else:
        print("sent %d of %d; probes done %d; contract %s" % (d["sent"], MAX_TX,
              sum(1 for r in d["probes"].values() if r.get("done")), bool(d["contract"].get("address"))))


if __name__ == "__main__":
    main(sys.argv[1:])
