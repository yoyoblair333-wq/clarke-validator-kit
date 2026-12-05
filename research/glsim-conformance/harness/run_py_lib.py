"""Shared helpers for run_py.py and run_x.py: key loading, JSON conversion, the labelled runner."""
import enum
import json
import os
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "glsim-conformance"
UNKNOWN_HASH = "0x" + "ab" * 32
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT", "FAILED")


def load_key():
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if ROLE not in keys:
        keys[ROLE] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(keys, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[ROLE]


def jsonable(x):
    if isinstance(x, (bytes, bytearray)):
        return "0x" + bytes(x).hex()
    if isinstance(x, enum.Enum):
        return x.name
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (str, int, float, bool)) or x is None:
        return x
    if hasattr(x, "as_hex"):
        return x.as_hex
    if hasattr(x, "__dict__"):
        return {"_type": type(x).__name__, **jsonable(vars(x))}
    return {"_type": type(x).__name__, "repr": repr(x)[:300]}


class Runner:
    def __init__(self, a):
        self.a = a
        self.out = {"arm": a.arm, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sdk": {}, "notes": {}}
        self.poll = 30 if a.arm == "S" else 1

    def save(self):
        with open(self.a.out, "w") as f:
            json.dump(self.out, f, indent=1, sort_keys=True)
            f.write("\n")

    def label(self, lab):
        req = urllib.request.Request(self.a.proxy + "/_label", data=json.dumps({"label": lab}).encode(), method="POST")
        urllib.request.urlopen(req).read()

    def raw(self, lab, body):
        """Send body (dict/list -> JSON, str -> as is) under label; return parsed response or None."""
        self.label(lab)
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        req = urllib.request.Request(self.a.proxy + "/", data=data, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                txt = r.read()
        except urllib.error.HTTPError as e:
            txt = e.read()
        try:
            return json.loads(txt)
        except Exception:
            return None

    def rpc(self, lab, method, params, rid=1):
        return self.raw(lab, {"jsonrpc": "2.0", "id": rid, "method": method, "params": params})

    def sdk(self, lab, fn):
        """Run one SDK call under label; record outcome; return value or None."""
        self.label(lab)
        t0 = time.time()
        try:
            v = fn()
            rec = {"outcome": "ok", "value": jsonable(v)}
        except Exception as e:  # recorded, compared across arms
            v = None
            rec = {"outcome": "throw", "exc": type(e).__name__, "message": str(e)[:600]}
        rec["s"] = round(time.time() - t0, 2)
        self.out["sdk"][lab] = rec
        self.save()
        print(f"  {lab}: {rec['outcome']} {rec.get('exc', '')} {str(rec.get('value', rec.get('message')))[:140]}", flush=True)
        return v

    def wait(self, lab, h):
        """Poll eth_getTransactionByHash every self.poll s until a decided status; returns last tx."""
        t0 = time.time()
        while True:
            r = self.rpc(lab, "eth_getTransactionByHash", [h])
            t = (r or {}).get("result") or {}
            st = t.get("status") if isinstance(t, dict) else None
            if st in DONE or time.time() - t0 > 1200:
                self.out["notes"][lab] = {"status": st, "waited_s": round(time.time() - t0)}
                return t
            time.sleep(self.poll)


