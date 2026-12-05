"""The live run on GenLayer studionet.

    /tmp/gpy/bin/python -m nf.live plan        job list and budget (no network)
    /tmp/gpy/bin/python -m nf.live deploy      deploy NoiseFloor v1 once (pre-check)
    /tmp/gpy/bin/python -m nf.live deploy2     deploy NoiseFloor v2 once (main run; see data/deviations.json)
    /tmp/gpy/bin/python -m nf.live precheck    the 3 cache pre-check transactions (sequential)
    /tmp/gpy/bin/python -m nf.live run [W]     every main job not yet sent; resumable
    /tmp/gpy/bin/python -m nf.live status

Rules this file enforces (studionet is shared):
  * at most PER_MIN HTTP requests a minute, counted across threads AND genlayer-py's own requests,
    every one with this study's User-Agent;
  * at most MAX_TX transactions in total, deploy included; every send is counted before it happens;
  * a job that already has a hash is looked up by that hash, never sent again;
  * the run refuses to start unless data/prereg.json exists and its hash checks out;
  * one throw-away key, role "noisefloor", in ~/.config/glkit/keys.json (outside the repository),
    created and written only while holding an exclusive lock on keys.json.lock, never printed.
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

from nf import prompts as PR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "data", "live", "run.json")
RAW = os.path.join(ROOT, "data", "live", "transactions.jsonl.gz")
PREREG = os.path.join(ROOT, "data", "prereg.json")
CONTRACT_V1 = os.path.join(ROOT, "contracts", "noise_floor_v1.py")   # pre-check only
CONTRACT = os.path.join(ROOT, "contracts", "noise_floor.py")         # v2: main run
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "noisefloor"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit-research/1.0 (consensus-noise-floor)"
MAX_TX = 80
PER_MIN = 25
REPEATS = 12
SEED = 20261204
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
    if getattr(p, "_nf_patched", False):
        return
    import requests
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)
    p._nf_patched = True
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
    return {"schema": "consensus-noise-floor.live.v1", "network": "studionet", "rpc": RPC, "max_tx": MAX_TX,
            "sent": 0, "contract": {}, "precheck": {}, "salt_main": None, "txs": {}}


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
    """The claims must be fixed before the first transaction: verify the stored commitment."""
    if not os.path.exists(PREREG):
        raise SystemExit("data/prereg.json missing: run `python -m nf.prereg` before any live step")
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
                tmp = KEYS + ".nf.tmp"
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


def compact(tx) -> dict:
    rounds = []
    for e in (tx.get("consensus_history") or {}).get("consensus_results") or []:
        rounds.append({"round": e.get("consensus_round"),
                       "votes": [v.get("vote") for v in e.get("validator_results") or []]})
    return {"status": tx.get("status"), "result_name": tx.get("result_name"), "rounds": rounds,
            "rotation_count": tx.get("rotation_count")}


# ---------------------------------------------------------------------------- jobs

def nonce_for(key: str) -> str:
    return "nf-" + hashlib.sha256(("nf/nonce/" + key).encode()).hexdigest()[:12]


PRECHECK = [{"key": "pre|L1|unsalted|0", "pid": "L1", "salted": False},
            {"key": "pre|L1|unsalted|1", "pid": "L1", "salted": False},
            {"key": "pre|L1|salted|0", "pid": "L1", "salted": True}]


def plan():
    """Main jobs: REPEATS per prompt; L1 gets REPEATS-2 because the two unsalted pre-check
    transactions count as L1 repeats when no cache is found (pre-registered). Shuffled, fixed seed."""
    jobs = []
    for pid in sorted(PR.load()):
        n = REPEATS - (2 if pid == "L1" else 0)
        for i in range(n):
            jobs.append({"key": "main|%s|%02d" % (pid, i), "pid": pid})
    random.Random(SEED).shuffle(jobs)
    return jobs


def deploy(d, slot="contract", path=CONTRACT_V1):
    check_prereg(d)
    d.setdefault(slot, {})
    if d[slot].get("address"):
        print("already deployed")
        return
    c, _ = client()
    if d[slot].get("tx"):
        tx = wait_final(d[slot]["tx"])
    else:
        if not reserve(d):
            print("budget spent")
            return
        with SEND_LOCK:
            h = c.deploy_contract(code=open(path, encoding="utf-8").read(), args=[],
                                  fees=c.estimate_transaction_fees())
        d[slot]["tx"] = h if isinstance(h, str) else h.hex()
        d[slot]["source_sha256"] = hashlib.sha256(open(path, "rb").read()).hexdigest()
        save(d)
        tx = wait_final(d[slot]["tx"])
    append_raw(tx)
    data = tx.get("data") if isinstance(tx.get("data"), dict) else {}
    d[slot].update({"address": data.get("contract_address") or tx.get("recipient") or tx.get("to_address"),
                          "result_name": tx.get("result_name"), "status": tx.get("status"), "at": now()})
    save(d)
    print("deployed", d[slot]["address"], tx.get("result_name"))


def send_one(d, c, job, nonce, bucket_key, address):
    rec = dict(d[bucket_key].get(job["key"]) or {}, pid=job["pid"], nonce=nonce, contract=address)
    try:
        if not rec.get("tx"):
            if not reserve(d):
                print("budget spent")
                return
            rec["sent_at"] = now()
            with SEND_LOCK:
                h = c.write_contract(address=address, function_name="ask",
                                     args=[job["pid"], nonce], fees=c.estimate_transaction_fees())
            rec["tx"] = h if isinstance(h, str) else h.hex()
            with LOCK:
                d[bucket_key][job["key"]] = dict(rec)
            save(d)
        tx = wait_final(rec["tx"])
        append_raw(tx)
        rec.update(compact(tx))
        rec.pop("error", None)
        rec["final_at"] = now()
    except Exception as e:  # noqa: BLE001
        rec["error"] = str(e)[:300]
    with LOCK:
        d[bucket_key][job["key"]] = rec
    save(d)
    votes = [v for r in rec.get("rounds") or [] for v in r["votes"]]
    print("%-20s %-20s rounds=%d agree=%d disagree=%d %s" % (
        job["key"], rec.get("result_name"), len(rec.get("rounds") or []), votes.count("agree"),
        votes.count("disagree"), rec.get("error", "")[:80]), flush=True)


def precheck(d):
    check_prereg(d)
    c, _ = client()
    for job in PRECHECK:                       # sequential: the second unsalted copy follows the first
        if (d["precheck"].get(job["key"]) or {}).get("rounds"):
            continue
        send_one(d, c, job, nonce_for(job["key"]) if job["salted"] else "", "precheck", d["contract"]["address"])


def run(d, workers=3):
    check_prereg(d)
    if not (d.get("contract_v2") or {}).get("address"):
        raise SystemExit("deploy the v2 contract first (python -m nf.live deploy2)")
    if d.get("salt_main") is None:
        raise SystemExit("set salt_main (true/false) in run.json from the pre-check decision first "
                         "(python -m nf.precheck)")
    todo = [j for j in plan() if not (d["txs"].get(j["key"]) or {}).get("rounds")]
    print("%d jobs to do, %d sent so far, budget %d, salted=%s" % (len(todo), d["sent"], MAX_TX, d["salt_main"]),
          flush=True)
    c, _ = client()

    def work(job):
        send_one(d, c, job, nonce_for(job["key"]) if d["salt_main"] else "", "txs", d["contract_v2"]["address"])

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))


def status(d):
    done = sum(1 for r in d["txs"].values() if r.get("rounds"))
    print("contract: %s, sent: %d of %d, main jobs planned: %d, finalised: %d, errors: %d, requests: %d" % (
        bool(d["contract"].get("address")), d["sent"], MAX_TX, len(plan()), done,
        sum(1 for r in d["txs"].values() if r.get("error")), BUCKET.count))


def main(argv):
    d = load()
    cmd = argv[0] if argv else "status"
    if cmd == "plan":
        p = plan()
        print(len(p), "main jobs +", len(PRECHECK), "pre-check + 1 deploy =", len(p) + len(PRECHECK) + 1,
              "transactions (cap %d)" % MAX_TX)
    elif cmd == "deploy":
        deploy(d)
    elif cmd == "deploy2":
        deploy(d, "contract_v2", CONTRACT)
    elif cmd == "precheck":
        precheck(d)
    elif cmd == "run":
        run(d, int(argv[1]) if len(argv) > 1 else 3)
    else:
        status(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
