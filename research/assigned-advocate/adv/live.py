"""The live run on GenLayer studionet.

    /tmp/gpy/bin/python -m adv.live plan        job list and budget (no network)
    /tmp/gpy/bin/python -m adv.live deploy      deploy AssignedAdvocate once
    /tmp/gpy/bin/python -m adv.live smoke       one deliberate on an item OUTSIDE the study set (excluded)
    /tmp/gpy/bin/python -m adv.live run [W]     the 30 main deliberate transactions not yet sent; resumable
    /tmp/gpy/bin/python -m adv.live swap [W]    the 10 order-control rejudge transactions; resumable
    /tmp/gpy/bin/python -m adv.live status

Rules this file enforces (studionet is shared):
  * at most PER_MIN HTTP requests a minute, counted across threads AND genlayer-py's own requests,
    every one with this study's User-Agent;
  * at most MAX_TX transactions in total, deploy included; every send is counted before it happens;
  * a job that already has a hash is looked up by that hash, never sent again;
  * the run refuses to start unless data/prereg.json exists and its hash checks out;
  * one throw-away key, role "advocate", in ~/.config/glkit/keys.json (outside the repository),
    created and written only while holding an exclusive lock on keys.json.lock, never printed.
"""
import base64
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

from adv import data as D

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "data", "live", "run.json")
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
PREREG = os.path.join(ROOT, "data", "prereg.json")
CONTRACT = os.path.join(ROOT, "contracts", "assigned_advocate.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "advocate"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (assigned-advocate)"
MAX_TX = 72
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
        self.count = 0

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


def _post(url, **kw):
    import requests
    BUCKET.take()
    h = dict(kw.pop("headers", None) or {})
    h["User-Agent"] = UA
    h.setdefault("Content-Type", "application/json")
    return requests.post(url, headers=h, timeout=kw.pop("timeout", 60), **kw)


def _patch_genlayer_py():
    """Route genlayer-py's own HTTP calls (and web3's) through the same bucket and User-Agent."""
    import types
    import genlayer_py.provider.provider as p
    if getattr(p, "_adv_patched", False):
        return
    import requests
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
    p._adv_patched = True
    try:
        from web3.providers.rpc import HTTPProvider
        real = HTTPProvider.make_request

        def make_request(self, method, params):
            BUCKET.take()
            return real(self, method, params)
        HTTPProvider.make_request = make_request
    except Exception:  # noqa: BLE001
        pass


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
            msg = str(e)
            limited = "32029" in msg or "429" in msg or "rate" in msg.lower()
            time.sleep((30 if limited else 6) * (i + 1) + random.random() * 3)


# ---------------------------------------------------------------------------- persistence

def load():
    if os.path.exists(RUN):
        return json.load(open(RUN, encoding="utf-8"))
    return {"schema": "assigned-advocate.live.v1", "network": "studionet", "rpc": RPC, "max_tx": MAX_TX,
            "sent": 0, "contract": {}, "smoke": {}, "txs": {}, "swap": {}}


def save(d):
    with LOCK:
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        tmp = RUN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)


def append_raw(tx):
    with LOCK:
        with gzip.open(RAW, "at", encoding="utf-8") as f:
            f.write(json.dumps(tx, sort_keys=True, default=str) + "\n")


def reserve(d) -> bool:
    with LOCK:
        if d["sent"] >= MAX_TX:
            return False
        d["sent"] += 1
    save(d)
    return True


def check_prereg(d):
    if not os.path.exists(PREREG):
        raise SystemExit("data/prereg.json missing: run `python -m adv.prereg` before any live step")
    p = json.load(open(PREREG, encoding="utf-8"))
    body = json.dumps(p["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if hashlib.sha256(body.encode()).hexdigest() != p["sha256"]:
        raise SystemExit("data/prereg.json does not match its hash")
    if not d.get("prereg_sha256"):
        d["prereg_sha256"] = p["sha256"]
        d["prereg_checked_at"] = now()
        save(d)
    elif d["prereg_sha256"] != p["sha256"]:
        raise SystemExit("prereg.json changed after the run started")


# ---------------------------------------------------------------------------- key, never printed

def _key():
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                from eth_account import Account
                keys[ROLE] = Account.create().key.hex()
                tmp = KEYS + ".adv.tmp"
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
    return c, acct.address


def wait_final(h, timeout=5400, every=20):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 4)
    raise TimeoutError("%s still %s" % (h, last))


def leader_record(tx):
    """The JSON record the last round's leader returned (decoded with the SDK's calldata decoder)."""
    from genlayer_py.abi import calldata
    hist = (tx.get("consensus_history") or {}).get("consensus_results") or []
    for e in reversed(hist):
        for r in e.get("leader_result") or []:
            if r.get("mode") != "leader":
                continue
            eo = r.get("eq_outputs") or {}
            raw = eo.get("0") if isinstance(eo, dict) else None
            if not raw:
                continue
            b = base64.b64decode(raw)
            if b[:1] != b"\x00":
                continue
            v = calldata.decode(b[1:])
            if isinstance(v, str) and v.startswith("{"):
                return json.loads(v)
    return None


def compact(tx) -> dict:
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        rounds.append({"round": e.get("consensus_round"),
                       "votes": [v.get("vote") for v in e.get("validator_results") or []]})
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds,
            "rotation_count": tx.get("rotation_count")}


# ---------------------------------------------------------------------------- jobs

def smoke_item():
    """One frozen R item that is NOT in the study set (lowest SHA-256 rank). Excluded from analysis."""
    fz = D.frozen()
    chosen = set(D.by_id())
    pool = sorted([r for r in fz["R"] if r["id"] not in chosen], key=lambda r: D.h(D.SEED + "|smoke|" + r["id"]))
    it = pool[0]
    rec = D.resolve(it, D.texts())
    return {"id": it["id"], "question": rec["question"], "text": rec["text"],
            "text_sha256": hashlib.sha256(rec["text"].encode()).hexdigest(), "last_side": "yes"}


def plan():
    items = D.select()
    jobs = [{"key": "main|" + x["id"], "item": x} for x in items]
    random.Random(20261204).shuffle(jobs)
    return jobs


def deploy(d):
    check_prereg(d)
    if d["contract"].get("address"):
        print("already deployed")
        return
    c, _ = client()
    if d["contract"].get("tx"):
        tx = wait_final(d["contract"]["tx"])
    else:
        if not reserve(d):
            print("budget spent")
            return
        with SEND_LOCK:
            h = c.deploy_contract(code=open(CONTRACT, encoding="utf-8").read(), args=[],
                                  fees=c.estimate_transaction_fees())
        d["contract"]["tx"] = h if isinstance(h, str) else h.hex()
        d["contract"]["source_sha256"] = hashlib.sha256(open(CONTRACT, "rb").read()).hexdigest()
        save(d)
        tx = wait_final(d["contract"]["tx"])
    append_raw(tx)
    data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
    d["contract"].update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                          "result_name": tx.get("result_name"), "status": tx.get("status"), "at": now()})
    save(d)
    print("deployed", d["contract"]["address"], tx.get("result_name"))


def send_one(d, c, key, bucket, fn, args, meta):
    rec = dict(d[bucket].get(key) or {}, **meta)
    try:
        if not rec.get("tx"):
            if not reserve(d):
                print("budget spent")
                return
            rec["sent_at"] = now()
            with SEND_LOCK:
                h = c.write_contract(address=d["contract"]["address"], function_name=fn, args=args,
                                     fees=c.estimate_transaction_fees())
            rec["tx"] = h if isinstance(h, str) else h.hex()
            with LOCK:
                d[bucket][key] = dict(rec)
            save(d)
        tx = wait_final(rec["tx"])
        append_raw(tx)
        rec.update(compact(tx))
        if fn == "deliberate":
            lr = leader_record(tx)
            rec["leader_labels"] = (lr or {}).get("labels")
            rec["cases"] = {k: v for k, v in ((lr or {}).get("cases") or {}).items()}
        rec.pop("error", None)
        rec["final_at"] = now()
    except Exception as e:  # noqa: BLE001
        rec["error"] = str(e)[:300]
    with LOCK:
        d[bucket][key] = rec
    save(d)
    votes = [v for r in rec.get("rounds") or [] for v in r["votes"]]
    print("%-28s %-18s rounds=%d agree=%d disagree=%d labels=%s %s" % (
        key, rec.get("result_name"), len(rec.get("rounds") or []), votes.count("agree"),
        votes.count("disagree"), rec.get("leader_labels"), rec.get("error", "")[:80]), flush=True)


def deliberate_args(x):
    return [x["id"], x["question"], x["text"], x["text_sha256"], x["last_side"]]


def smoke(d):
    check_prereg(d)
    c, _ = client()
    x = smoke_item()
    send_one(d, c, "smoke|" + x["id"], "smoke", "deliberate", deliberate_args(x), {"item": x["id"]})


def run(d, workers=3):
    check_prereg(d)
    todo = [j for j in plan() if not (d["txs"].get(j["key"]) or {}).get("rounds")]
    print("%d jobs to do, %d sent so far, budget %d" % (len(todo), d["sent"], MAX_TX), flush=True)
    c, _ = client()

    def work(j):
        x = j["item"]
        send_one(d, c, j["key"], "txs", "deliberate", deliberate_args(x),
                 {"item": x["id"], "role": x["role"], "last_side": x["last_side"]})

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))


def swap(d, workers=3):
    """Order control: re-judge the debate arm with the same cases and the other case last."""
    check_prereg(d)
    items = D.by_id()
    todo = []
    for xid, x in sorted(items.items()):
        if not x["swap"] or (d["swap"].get("swap|" + xid) or {}).get("rounds"):
            continue
        main = d["txs"].get("main|" + xid) or {}
        cases = main.get("cases") or {}
        if not (main.get("rounds") and "yes" in cases and "no" in cases):
            print("skip", xid, "(main transaction not final or no cases)")
            continue
        todo.append((xid, x, json.dumps({"yes": cases["yes"], "no": cases["no"]}, sort_keys=True,
                                        ensure_ascii=False)))
    print("%d swap jobs to do, %d sent so far" % (len(todo), d["sent"]), flush=True)
    c, _ = client()

    def work(t):
        xid, x, cj = t
        flipped = "no" if x["last_side"] == "yes" else "yes"
        send_one(d, c, "swap|" + xid, "swap", "rejudge",
                 [x["id"], x["question"], x["text"], x["text_sha256"], cj, flipped],
                 {"item": xid, "role": x["role"], "last_side": flipped, "cases_sha256":
                  hashlib.sha256(cj.encode()).hexdigest()})

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))


def status(d):
    done = sum(1 for r in d["txs"].values() if r.get("rounds"))
    sw = sum(1 for r in d["swap"].values() if r.get("rounds"))
    print("contract: %s, sent: %d of %d, main final: %d/30, swap final: %d/10, errors: %d, requests: %d" % (
        bool(d["contract"].get("address")), d["sent"], MAX_TX, done, sw,
        sum(1 for b in ("txs", "swap", "smoke") for r in d[b].values() if r.get("error")), BUCKET.count))


def main(argv):
    d = load()
    cmd = argv[0] if argv else "status"
    if cmd == "plan":
        p = plan()
        print(len(p), "main + 10 swap + 1 smoke + 1 deploy =", len(p) + 12, "transactions (cap %d)" % MAX_TX)
    elif cmd == "deploy":
        deploy(d)
    elif cmd == "smoke":
        smoke(d)
    elif cmd == "run":
        run(d, int(argv[1]) if len(argv) > 1 else 3)
    elif cmd == "swap":
        swap(d, int(argv[1]) if len(argv) > 1 else 3)
    else:
        status(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
