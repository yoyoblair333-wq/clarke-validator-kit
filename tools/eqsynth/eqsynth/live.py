"""Live check on GenLayer studionet: eqsynth comparators against a naive comparator.

    /tmp/glv/bin/python -m eqsynth.live plan            job list and budget (no network)
    /tmp/glv/bin/python -m eqsynth.live deploy          deploy contracts/eqsynth_probe.py once
    /tmp/glv/bin/python -m eqsynth.live run [WORKERS] [LIMIT]   send every job once (or the first LIMIT); resumable
    /tmp/glv/bin/python -m eqsynth.live status

Jobs: for each of the 6 intents, an honest leader 3 times under each comparator (agreement rate),
and each of the spec's 4 live mutations once under each comparator (false accepts / rejects).

Rules (studionet is shared):
  * at most PER_MIN HTTP requests a minute, counted across all threads AND genlayer-py's own calls,
    each with a User-Agent;
  * at most MAX_TX transactions, deploy included; every send is counted BEFORE it happens;
  * a job that has a saved hash is looked up by that hash and never sent again;
  * throw-away key, role "eqsynth", in ~/.config/glkit/keys.json (outside the repository), created
    and written only under an exclusive lock on keys.json.lock, never printed.
"""
import fcntl
import glob
import gzip
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import spec as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, "data", "live")
RUN = os.path.join(LIVE, "run.json")
RAW = os.path.join(LIVE, "transactions.jsonl.gz")
CONTRACT = os.path.join(ROOT, "contracts", "eqsynth_probe.py")
SPECS = os.path.join(ROOT, "specs")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "eqsynth"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit/eqsynth-1.0 (equivalence comparator research)"
MAX_TX = 100
PER_MIN = 25
HONEST_REPS = 3
COMPARATORS = ("eqsynth", "naive")
TERMINAL = ("FINALIZED", "CANCELED")
LOCK = threading.Lock()
SEND_LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Bucket:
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
    if getattr(p, "_eqsynth_patched", False):
        return
    import requests
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
    p._eqsynth_patched = True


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
    return {"schema": "eqsynth.live.v1", "network": "studionet", "rpc": RPC, "max_tx": MAX_TX, "per_min": PER_MIN,
            "user_agent": UA, "role": ROLE, "sent": 0, "contract": {}, "txs": {}}


def save(d):
    with LOCK:
        os.makedirs(LIVE, exist_ok=True)
        tmp = RUN + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True)
        os.replace(tmp, RUN)


DROP = ("contract_state", "contract_code", "code", "sim_config", "r", "s", "v")


def trim(x):
    """Raw receipt minus contract state/code blobs (the deploy carries the whole source)."""
    if isinstance(x, dict):
        return {k: trim(v) for k, v in x.items() if k not in DROP}
    if isinstance(x, list):
        return [trim(v) for v in x]
    if isinstance(x, str) and len(x) > 20000:
        return "[trimmed %d chars]" % len(x)
    return x


def append_raw(tx):
    with LOCK:
        with gzip.open(RAW, "at", encoding="utf-8") as f:
            f.write(json.dumps(trim(tx), sort_keys=True, default=str) + "\n")


def reserve(d) -> bool:
    with LOCK:
        if d["sent"] >= MAX_TX:
            return False
        d["sent"] += 1
    save(d)
    return True


def _key():
    """Throw-away key for ROLE; created under an exclusive lock on keys.json.lock; never printed."""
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


def wait_final(h, timeout=2400, every=20):
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        tx = rpc("eth_getTransactionByHash", [h])
        last = (tx or {}).get("status")
        if last in TERMINAL:
            return tx
        time.sleep(every + random.random() * 4)
    raise TimeoutError("%s still %s" % (h, last))


# ---------------------------------------------------------------------------- reading a receipt

def model_of(receipt) -> str:
    stats = (receipt or {}).get("execution_stats") or {}
    toks = ((stats.get("llm") or {}).get("tokens") or {})
    if toks:
        return sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)[0]
    nc = (receipt or {}).get("node_config") or {}
    pm = nc.get("primary_model") if isinstance(nc.get("primary_model"), dict) else None
    return (pm or {}).get("model") or nc.get("model")


def compact(tx) -> dict:
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        lr = e.get("leader_result")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        rounds.append({"round": e.get("consensus_round"),
                       "leader": {"model": model_of(lr), "execution": (lr or {}).get("execution_result")},
                       "votes": [{"model": model_of(v), "vote": v.get("vote")} for v in e.get("validator_results") or []]})
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds,
            "rotation_count": tx.get("rotation_count")}


# ---------------------------------------------------------------------------- jobs

def specs():
    """Normalised specs as the compiler wrote them (compiled/*/spec.json), so the live runner needs
    no YAML parser; each is checked against the YAML's hash when PyYAML is available."""
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "compiled", "*", "spec.json"))):
        s = json.load(open(p, encoding="utf-8"))
        try:
            fresh = S.load(os.path.join(SPECS, s["_path"]))
            assert fresh["_sha256"] == s["_sha256"], "compiled/%s is stale: recompile" % s["name"]
        except S.SpecError:
            pass
        out.append(s)
    return out


def plan():
    """[(key, intent, comparator, mutation_id, ops, expect)], shuffled with a fixed seed."""
    jobs = []
    for s in specs():
        for comp in COMPARATORS:
            for rep in range(1, HONEST_REPS + 1):
                jobs.append(("%s|%s|H%d" % (s["name"], comp, rep), s["name"], comp, "H%d" % rep, [], "accept"))
            for m in s["live"]["mutations"]:
                jobs.append(("%s|%s|%s" % (s["name"], comp, m["id"]), s["name"], comp, m["id"], m["ops"], m["expect"]))
    random.Random(20261204).shuffle(jobs)
    return jobs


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
        src = open(CONTRACT, encoding="utf-8").read()
        with SEND_LOCK:
            h = c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees())
        d["contract"]["tx"] = h if isinstance(h, str) else h.hex()
        import hashlib
        d["contract"]["source_sha256"] = hashlib.sha256(src.encode("utf-8")).hexdigest()
        save(d)
        tx = wait_final(d["contract"]["tx"])
    append_raw(tx)
    data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
    d["contract"].update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                          "result_name": tx.get("result_name"), "status": tx.get("status"), "at": now()})
    save(d)
    print("deployed", d["contract"]["address"], tx.get("result_name"))


def run(d, workers=3, limit=None):
    todo = [j for j in plan() if not (d["txs"].get(j[0]) or {}).get("rounds")]
    if limit:
        todo = todo[:limit]
    print("%d jobs to do, %d sent so far, budget %d" % (len(todo), d["sent"], MAX_TX), flush=True)
    c, _ = client()

    def work(job):
        key, intent, comp, mid, ops, expect = job
        rec = dict(d["txs"].get(key) or {}, intent=intent, comparator=comp, mutation=mid, ops=ops, expect=expect)
        try:
            if not rec.get("tx"):                       # never resend a job with a saved hash
                if not reserve(d):
                    return
                rec["sent_at"] = now()
                with SEND_LOCK:
                    h = c.write_contract(address=d["contract"]["address"], function_name="run",
                                         args=[intent, comp, json.dumps(ops)], fees=c.estimate_transaction_fees())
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
        print("%-36s %-18s rounds=%d agree=%d disagree=%d %s" % (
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
        assert len(p) + 1 <= MAX_TX
    elif cmd == "deploy":
        deploy(d)
    elif cmd == "run":
        run(d, int(argv[1]) if len(argv) > 1 else 3, int(argv[2]) if len(argv) > 2 else None)
    else:
        status(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
