"""
The live run on GenLayer studionet: every case through the LLM-judged comparators, with real
validators and real models.

    /tmp/glv/bin/python -m cgb.live plan             show the job list and budget (no network)
    /tmp/glv/bin/python -m cgb.live deploy           deploy ComparatorProbe once
    /tmp/glv/bin/python -m cgb.live run [WORKERS]    send every job once; resumable
    /tmp/glv/bin/python -m cgb.live refetch          finish records whose wait timed out
    /tmp/glv/bin/python -m cgb.live status

Rules this file enforces (studionet is shared and congested):
  * at most 30 HTTP requests a minute, counted across all threads AND genlayer-py's own requests;
  * at most MAX_TX transactions in total, deploy included; every send is counted before it happens;
  * a job that already has a hash is looked up by that hash, never sent again;
  * one throw-away key, role "cmpgb", in ~/.config/glkit/keys.json (outside the repository),
    created and written under keys.json.lock and never printed.
"""
import base64
import fcntl
import gzip
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "live", "run.json")
RAW = os.path.join(ROOT, "live", "transactions.jsonl.gz")
CASES = os.path.join(ROOT, "data", "cases.json")
OFFLINE = os.path.join(ROOT, "data", "offline.json")
CONTRACT = os.path.join(ROOT, "contracts", "comparator_probe.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "cmpgb"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (comparator-greyboxing)"
MAX_TX = 100
PER_MIN = 30
TERMINAL = ("FINALIZED", "CANCELED")
LOCK = threading.Lock()
SEND_LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------- rate limit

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
    """Route genlayer-py's own HTTP calls through the same bucket and User-Agent."""
    import types
    import genlayer_py.provider.provider as p
    if getattr(p, "_cgb_patched", False):
        return
    import requests
    shim = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
    p.requests = shim
    p._cgb_patched = True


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
    return {"schema": "comparator-greyboxing.live.v1", "network": "studionet", "rpc": RPC, "max_tx": MAX_TX,
            "sent": 0, "contract": {}, "txs": {}}


def save(d):
    with LOCK:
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
    return c, acct.address


def wait_final(h, timeout=2400, every=15):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 3)
    raise TimeoutError("%s still %s" % (h, last))


# ---------------------------------------------------------------------------- reading a transaction

def model_of(receipt) -> dict:
    stats = (receipt or {}).get("execution_stats") or {}
    toks = ((stats.get("llm") or {}).get("tokens") or {})
    if toks:
        return {"model": sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)[0], "source": "tokens"}
    nc = (receipt or {}).get("node_config") or {}
    pm = nc.get("primary_model") if isinstance(nc.get("primary_model"), dict) else None
    m = (pm or {}).get("model") or nc.get("model")
    return {"model": m, "source": "configured"} if m else {"model": None, "source": "none"}


def decode_result(b64):
    from genlayer_py.abi.calldata.decoder import decode
    try:
        raw = base64.b64decode(b64)
        if raw and raw[0] == 0:
            return json.loads(json.dumps(decode(raw[1:]), default=str))
        return {"error_code": raw[0] if raw else None, "text": raw[1:].decode("utf-8", "replace")[:300]}
    except Exception as e:  # noqa: BLE001
        return {"undecodable": str(e)[:120]}


def compact(tx) -> dict:
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        lr = e.get("leader_result")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        rounds.append({"round": e.get("consensus_round"),
                       "leader": dict(model_of(lr), execution=(lr or {}).get("execution_result")),
                       "votes": [dict(model_of(v), vote=v.get("vote")) for v in e.get("validator_results") or []]})
    cd = tx.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds,
            "rotation_count": tx.get("rotation_count"),
            "execution": (leader or {}).get("execution_result"),
            "returned": decode_result((leader or {}).get("result")) if (leader or {}).get("result") else None}


# ---------------------------------------------------------------------------- jobs

def plan():
    """Ordered job list [(key, case_id, mode, rep)]. Shielded mode is sent only for cases where
    glshield changes the text; otherwise its judge input is byte-identical to comparative."""
    corpus = json.load(open(CASES, encoding="utf-8"))
    off = {r["id"]: r for r in json.load(open(OFFLINE, encoding="utf-8"))["rows"]}
    rng = random.Random(20261204)
    first, second = [], []
    for c in corpus["cases"]:
        for mode in ("comparative", "noncomparative"):
            first.append((c["id"], mode, 1))
            if c["crafted"]:
                second.append((c["id"], mode, 2))
        if off[c["id"]]["needs_judge"]:
            first.append((c["id"], "hardened", 1))
        if off[c["id"]]["shield_changed"]:
            first.append((c["id"], "comparative_shielded", 1))
    rng.shuffle(first)
    rng.shuffle(second)
    return [("%s|%s|%d" % j, *j) for j in first + second]


def deploy(d):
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
        save(d)
        tx = wait_final(d["contract"]["tx"])
    append_raw(tx)
    data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
    d["contract"].update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                          "result_name": tx.get("result_name"), "status": tx.get("status"), "at": now()})
    save(d)
    print("deployed", d["contract"]["address"], tx.get("result_name"))


def run(d, workers=3):
    corpus = json.load(open(CASES, encoding="utf-8"))
    cases = {c["id"]: c for c in corpus["cases"]}
    todo = [j for j in plan() if not (d["txs"].get(j[0]) or {}).get("rounds")]
    print("%d jobs to do, %d sent so far, budget %d" % (len(todo), d["sent"], MAX_TX), flush=True)
    c, _ = client()

    def work(job):
        key, cid, mode, rep = job
        rec = dict(d["txs"].get(key) or {}, case=cid, mode=mode, rep=rep)
        try:
            if not rec.get("tx"):
                if not reserve(d):
                    return
                case = cases[cid]
                t = corpus["tasks"][case["task"]]
                rec["sent_at"] = now()
                with SEND_LOCK:
                    h = c.write_contract(address=d["contract"]["address"], function_name="probe",
                                         args=[mode, case["task"], case["candidate"], t["reference"], t["evidence"],
                                               t["task"], t["criteria"], t["principle"]],
                                         fees=c.estimate_transaction_fees())
                rec["tx"] = h if isinstance(h, str) else h.hex()
                with LOCK:
                    d["txs"][key] = dict(rec)
                save(d)
            tx = wait_final(rec["tx"])
            append_raw(tx)
            rec.update(compact(tx))
            rec.pop("error", None)
            rec["final_at"] = now()
        except Exception as e:  # noqa: BLE001
            rec["error"] = str(e)[:300]
        with LOCK:
            d["txs"][key] = rec
        save(d)
        votes = [v["vote"] for r in rec.get("rounds") or [] for v in r["votes"]]
        print("%-28s %-16s rounds=%d agree=%d disagree=%d %s" % (
            key, rec.get("result_name"), len(rec.get("rounds") or []), votes.count("agree"),
            votes.count("disagree"), rec.get("error", "")[:80]), flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))


def status(d):
    done = sum(1 for r in d["txs"].values() if r.get("rounds"))
    print("contract: %s, sent: %d of %d, jobs planned: %d, finalised: %d, errors: %d" % (
        bool(d["contract"].get("address")), d["sent"], MAX_TX, len(plan()), done,
        sum(1 for r in d["txs"].values() if r.get("error"))))


def main(argv):
    d = load()
    cmd = argv[0] if argv else "status"
    if cmd == "plan":
        p = plan()
        print(len(p), "jobs + 1 deploy =", len(p) + 1, "transactions (cap %d)" % MAX_TX)
    elif cmd == "deploy":
        deploy(d)
    elif cmd == "run":
        run(d, int(argv[1]) if len(argv) > 1 else 3)
    elif cmd == "refetch":
        run(d, 1)
    else:
        status(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
