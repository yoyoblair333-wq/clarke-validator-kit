"""Live studionet run (resumable).

    /tmp/glv/bin/python -m srs.live deploy    deploy contracts/self_report.py
    /tmp/glv/bin/python -m srs.live answer    one answer() transaction per item (3 workers)
    python3 -m srs.analyze                    seat table + score text (data/score_input.txt)
    /tmp/glv/bin/python -m srs.live score     score() twice on the SHA-256-pinned score text (second = repeat)
    python3 -m srs.live status

Etiquette: at most 24 HTTP requests in any 60 s window across threads, custom User-Agent, hard cap of 62
transactions, a job that already has a hash is never re-sent. The throw-away key lives in ~/.config/glkit/keys.json
under role "selfreport", written only under an exclusive lock on keys.json.lock, never printed or saved here.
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

from . import DATA, ROOT, prereg

LIVE = os.path.join(DATA, "live")
RUN = os.path.join(LIVE, "run.json")
RAW = os.path.join(LIVE, "transactions.jsonl.gz")
CONTRACT = os.path.join(ROOT, "contracts", "self_report.py")
SCORE_TEXT = os.path.join(DATA, "score_input.txt")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "selfreport"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (self-report-signals)"
MAX_TX = 62
PER_MIN = 24
TERMINAL = ("FINALIZED", "CANCELED")
LOCK = threading.Lock()
SEND_LOCK = threading.Lock()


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
    if getattr(p, "_srs_patched", False):
        return
    import requests
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
    p._srs_patched = True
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
            limited = "429" in str(e) or "rate" in str(e).lower()
            time.sleep((30 if limited else 6) * (i + 1) + random.random() * 3)


def load():
    if os.path.exists(RUN):
        return json.load(open(RUN))
    return {"schema": "self-report-signals.live.v1", "network": "studionet", "chain_id": 61999, "rpc": RPC,
            "max_tx": MAX_TX, "sent": 0, "contract": {}, "answers": {}, "scores": {}}


def save(d):
    with LOCK:
        os.makedirs(LIVE, exist_ok=True)
        tmp = RUN + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)


def append_raw(tx):
    with LOCK:
        with gzip.open(RAW, "at") as f:
            f.write(json.dumps(tx, sort_keys=True, default=str) + "\n")


def reserve(d):
    with LOCK:
        if d["sent"] >= MAX_TX:
            return False
        d["sent"] += 1
    save(d)
    return True


def check_prereg(d):
    h = prereg.check()
    if not d.get("prereg_sha256"):
        d["prereg_sha256"], d["prereg_checked_at"] = h, now()
        save(d)
    elif d["prereg_sha256"] != h:
        raise SystemExit("prereg.json changed after the run started")


def _key():
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if ROLE not in keys:
                from eth_account import Account
                keys[ROLE] = Account.create().key.hex()
                tmp = KEYS + ".srs.tmp"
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


def wait_final(h, timeout=3600, every=15):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 3)
    raise TimeoutError("%s still %s" % (h, last))


def compact(tx):
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        rounds.append({"round": e.get("consensus_round"),
                       "votes": [v.get("vote") for v in e.get("validator_results") or []]})
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds,
            "rotation_count": tx.get("rotation_count")}


def _hex(h):
    h = h if isinstance(h, str) else h.hex()
    return h if h.startswith("0x") else "0x" + h


def deploy(d):
    check_prereg(d)
    if d["contract"].get("address"):
        print("already deployed", d["contract"]["address"])
        return
    c, sender = client()
    d["sender"] = sender
    if not d["contract"].get("tx"):
        if not reserve(d):
            raise SystemExit("budget spent")
        src = open(CONTRACT).read()
        with SEND_LOCK:
            h = c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees())
        d["contract"].update({"tx": _hex(h), "sent_at": now(),
                              "source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        save(d)
    tx = wait_final(d["contract"]["tx"])
    append_raw(tx)
    data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
    d["contract"].update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                          "result_name": tx.get("result_name"), "status": tx.get("status"), "at": now()})
    save(d)
    print("deployed", d["contract"]["address"], tx.get("result_name"))


def send_answer(d, c, item):
    key = item["id"]
    rec = dict(d["answers"].get(key) or {}, item=key, role=item["role"])
    try:
        if not rec.get("tx"):
            if not reserve(d):
                print("budget spent")
                return
            rec["sent_at"] = now()
            with SEND_LOCK:
                h = c.write_contract(address=d["contract"]["address"], function_name="answer",
                                     args=[key, item["question"], item["text"]], fees=c.estimate_transaction_fees())
            rec["tx"] = _hex(h)
            with LOCK:
                d["answers"][key] = dict(rec)
            save(d)
        tx = wait_final(rec["tx"])
        append_raw(tx)
        rec.update(compact(tx))
        rec.pop("error", None)
        rec["final_at"] = now()
    except Exception as e:  # noqa: BLE001
        rec["error"] = str(e)[:300]
    with LOCK:
        d["answers"][key] = rec
    save(d)
    votes = [v for r in rec.get("rounds") or [] for v in r["votes"]]
    print("%-18s %s %-16s rounds=%d agree=%d disagree=%d %s" % (
        key, item["role"], rec.get("result_name"), len(rec.get("rounds") or []), votes.count("agree"),
        votes.count("disagree"), rec.get("error", "")[:80]), flush=True)


def answer(d, workers=3):
    check_prereg(d)
    from . import data as D
    items = D.load()["items"]
    todo = [it for it in items if not (d["answers"].get(it["id"]) or {}).get("rounds")]
    print("%d to do, %d sent, cap %d" % (len(todo), d["sent"], MAX_TX), flush=True)
    c, _ = client()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(lambda it: send_answer(d, c, it), todo))


def score(d):
    check_prereg(d)
    text = open(SCORE_TEXT, encoding="utf-8").read()
    h = hashlib.sha256(text.encode()).hexdigest()
    c, _ = client()
    for name in ("seats_v1", "seats_v1_repeat"):
        rec = dict(d["scores"].get(name) or {})
        if rec.get("final_at"):
            continue
        if not rec.get("tx"):
            if not reserve(d):
                raise SystemExit("budget spent")
            with SEND_LOCK:
                hh = c.write_contract(address=d["contract"]["address"], function_name="score",
                                      args=["seats_v1", text, h], fees=c.estimate_transaction_fees())
            rec.update({"tx": _hex(hh), "sent_at": now(), "text_sha256": h})
            d["scores"][name] = dict(rec)
            save(d)
        tx = wait_final(rec["tx"])
        append_raw(tx)
        rec.update(compact(tx))
        rec["final_at"] = now()
        d["scores"][name] = rec
        save(d)
        print(name, rec.get("result_name"))


def status(d):
    done = sum(1 for r in d["answers"].values() if r.get("rounds"))
    print(json.dumps({"sent": d["sent"], "answers_done": done, "contract": d["contract"].get("address"),
                      "scores": {k: v.get("result_name") for k, v in d["scores"].items()},
                      "results": sorted({str(r.get("result_name")) for r in d["answers"].values()}),
                      "errors": [k for k, r in d["answers"].items() if r.get("error")]}, indent=1))


def main(argv):
    d = load()
    {"deploy": deploy, "answer": answer, "score": score, "status": status}[argv[0]](d)


if __name__ == "__main__":
    main(sys.argv[1:])
