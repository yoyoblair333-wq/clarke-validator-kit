"""The live run on GenLayer studionet.

    /tmp/glv/bin/python -m sfx.live plan              job list and budget (no network)
    /tmp/glv/bin/python -m sfx.live deploy            deploy SchemaProbe and ControlProbe once
    /tmp/glv/bin/python -m sfx.live control           the 6 deterministic control transactions
    /tmp/glv/bin/python -m sfx.live run [WORKERS]     send every probe job once; resumable
    /tmp/glv/bin/python -m sfx.live status

Rules this file enforces (studionet is shared):
  * nothing is sent unless data/prereg.json exists and the SHA-256 of every file it pins still matches;
  * at most PER_MIN HTTP requests a minute, counted across all threads AND genlayer-py's own calls,
    each with a custom User-Agent;
  * at most MAX_TX transactions in total, deploys included; every send is counted BEFORE it happens;
  * a job that already has a hash is looked up by that hash, never sent again;
  * one throw-away key, role "schemafix", in ~/.config/glkit/keys.json (outside the repository),
    created and written only under an exclusive lock on keys.json.lock, and never printed.
"""
import fcntl
import gzip
import hashlib
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import items as I

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, "data", "live")
RUN = os.path.join(LIVE, "run.json")
RAW = os.path.join(LIVE, "transactions.jsonl.gz")
PREREG = os.path.join(ROOT, "data", "prereg.json")
CONTRACTS = {"probe": os.path.join(ROOT, "contracts", "schema_probe.py"),
             "control": os.path.join(ROOT, "contracts", "control_probe.py")}
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "schemafix"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit/schemafix-1.0 (schema repair benchmark)"
MAX_TX = 90
PER_MIN = 25
TERMINAL = ("FINALIZED", "CANCELED")
LOCK = threading.Lock()
SEND_LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Bucket:
    """At most PER_MIN requests in any 60-second window, across threads."""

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
                wait = 60 - (t - self.times[0]) + 0.1
            time.sleep(wait)


BUCKET = Bucket(PER_MIN)


def _post(url, **kw):
    import requests
    BUCKET.take()
    h = dict(kw.pop("headers", None) or {})
    h["User-Agent"] = UA
    h.setdefault("Content-Type", "application/json")
    return requests.post(url, headers=h, timeout=kw.pop("timeout", 60), **kw)


def _patch_genlayer_py():
    import types
    import genlayer_py.provider.provider as p
    if getattr(p, "_sfx_patched", False):
        return
    import requests
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
    p._sfx_patched = True


def rpc(method, params, tries=8):
    for i in range(tries):
        try:
            r = _post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if r.status_code == 429:
                raise RuntimeError("HTTP 429")
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            limited = "32029" in str(e) or "429" in str(e) or "rate" in str(e).lower()
            time.sleep((30 if limited else 6) * (i + 1) + random.random() * 3)


# ---------------------------------------------------------------------------- guard rails

def prereg_ok() -> bool:
    if not os.path.exists(PREREG):
        print("REFUSING: data/prereg.json does not exist (run python -m sfx.prereg first)")
        return False
    pinned = json.load(open(PREREG))["pinned_sha256"]
    bad = [p for p, h in pinned.items()
           if hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() != h]
    if bad:
        print("REFUSING: files changed since pre-registration:", bad)
        return False
    return True


def load():
    if os.path.exists(RUN):
        return json.load(open(RUN, encoding="utf-8"))
    return {"schema": "schemafix.live.v1", "network": "studionet", "rpc": RPC, "max_tx": MAX_TX, "sent": 0,
            "contracts": {}, "control": {}, "txs": {}}


def save(d):
    with LOCK:
        tmp = RUN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)


def append_raw(tag, tx):
    with LOCK:
        with gzip.open(RAW, "at", encoding="utf-8") as f:
            f.write(json.dumps({"job": tag, "tx": tx}, sort_keys=True, default=str) + "\n")


def reserve(d) -> bool:
    with LOCK:
        if d["sent"] >= MAX_TX:
            return False
        d["sent"] += 1
    save(d)
    return True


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
    _patch_genlayer_py()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(_key())
    c = create_client(chain=studionet, account=acct)
    bal = int(rpc("eth_getBalance", [acct.address, "latest"]), 16)
    if bal < 10 ** 19:
        for i in range(5):
            try:
                c.fund_account(acct.address, 10 ** 21)
                break
            except Exception:  # noqa: BLE001
                time.sleep(15 * (i + 1))
    return c


def wait_final(h, timeout=2400, every=20):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 4)
    raise TimeoutError("%s still %s" % (h, last))


def round_digest(tx) -> dict:
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        lr = e.get("leader_result")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        rounds.append({"round": e.get("consensus_round"), "leader_exec": (lr or {}).get("execution_result"),
                       "votes": [v.get("vote") for v in e.get("validator_results") or []]})
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds}


# ---------------------------------------------------------------------------- steps

def deploy(d, c):
    for name in ("probe", "control"):
        rec = d["contracts"].setdefault(name, {})
        if rec.get("address"):
            continue
        if not rec.get("tx"):
            if not reserve(d):
                print("budget spent")
                return
            with SEND_LOCK:
                h = c.deploy_contract(code=open(CONTRACTS[name], encoding="utf-8").read(), args=[],
                                      fees=c.estimate_transaction_fees())
            rec["tx"] = h if isinstance(h, str) else h.hex()
            rec["sent_at"] = now()
            save(d)
        tx = wait_final(rec["tx"])
        append_raw("deploy:" + name, tx)
        data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
        rec.update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                    "result_name": tx.get("result_name"), "status": tx.get("status"), "final_at": now(),
                    "source_sha256": hashlib.sha256(open(CONTRACTS[name], "rb").read()).hexdigest()})
        save(d)
        print("deployed", name, rec["address"], rec["result_name"], flush=True)


def one(d, c, store, key, address, fn, args):
    rec = dict(store.get(key) or {})
    try:
        if not rec.get("tx"):
            if not reserve(d):
                return
            rec["sent_at"] = now()
            with SEND_LOCK:
                h = c.write_contract(address=address, function_name=fn, args=args, fees=c.estimate_transaction_fees())
            rec["tx"] = h if isinstance(h, str) else h.hex()
            with LOCK:
                store[key] = dict(rec)
            save(d)
        tx = wait_final(rec["tx"])
        append_raw(key, tx)
        rec.update(round_digest(tx))
        rec.pop("error", None)
        rec["final_at"] = now()
    except Exception as e:  # noqa: BLE001
        rec["error"] = str(e)[:300]
    with LOCK:
        store[key] = rec
    save(d)
    print("%-36s %-12s %-22s rounds=%d %s" % (key, rec.get("status"), rec.get("result_name"),
                                             len(rec.get("rounds") or []), rec.get("error", "")[:80]), flush=True)


def control(d, c):
    addr = d["contracts"]["control"]["address"]
    for i, raw in enumerate(I.CONTROL_INPUTS):
        key = "control|%d" % i
        if (d["control"].get(key) or {}).get("rounds"):
            continue
        one(d, c, d["control"], key, addr, "run", [raw])


def run(d, c, workers=3):
    addr = d["contracts"]["probe"]["address"]
    todo = [j for j in I.plan() if not (d["txs"].get(j[0]) or {}).get("rounds")]
    print("%d jobs to do, %d sent so far, budget %d" % (len(todo), d["sent"], MAX_TX), flush=True)

    def work(job):
        key, tier, arm, iid, rep = job
        d["txs"].setdefault(key, {}).update({"tier": tier, "arm": arm, "item": iid, "rep": rep})
        one(d, c, d["txs"], key, addr, "judge",
            [tier, arm, json.dumps(I.item_payload(iid), sort_keys=True, ensure_ascii=False)])

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))


def status(d):
    done = sum(1 for r in d["txs"].values() if r.get("rounds"))
    print("contracts: %s; sent %d of %d; probe jobs %d planned, %d final, %d errors; control %d final" % (
        {k: bool(v.get("address")) for k, v in d["contracts"].items()}, d["sent"], MAX_TX, len(I.plan()), done,
        sum(1 for r in d["txs"].values() if r.get("error")), sum(1 for r in d["control"].values() if r.get("rounds"))))


def main(argv):
    os.makedirs(LIVE, exist_ok=True)
    d = load()
    cmd = argv[0] if argv else "status"
    if cmd == "plan":
        print(len(I.plan()), "probe jobs + 2 deploys +", len(I.CONTROL_INPUTS), "control =",
              len(I.plan()) + 2 + len(I.CONTROL_INPUTS), "transactions (cap %d)" % MAX_TX)
        return 0
    if cmd == "status":
        status(d)
        return 0
    if not prereg_ok():
        return 2
    c = client()
    if cmd in ("deploy", "control", "run", "all"):
        deploy(d, c)
    if cmd in ("control", "all"):
        control(d, c)
    if cmd in ("run", "all"):
        run(d, c, int(argv[1]) if len(argv) > 1 else 3)
    status(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
