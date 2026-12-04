#!/usr/bin/env python3
"""
Send the multilingual-consensus transactions to GenLayer studionet.

    python scripts/run.py --pilot            # deploy + 1 transaction
    python scripts/run.py --phase main       # 12 cases x 6 languages, mode native   (72)
    python scripts/run.py --phase repeat     # borderline cases x 6 languages x 2 more runs (24)
    python scripts/run.py --phase repeat2    # B2 x 6 languages x 3 more runs (18), added after B2 split in English
    python scripts/run.py --phase translate  # borderline cases x 5 non-English, mode translate (10)
    python scripts/run.py --phase followup   # clear (case, language) cells that missed the
                                             # expected answer, once more each (cap 20)

One deployment, shared by up to three throw-away sender accounts (roles "mlc-0".."mlc-2" in
GLKIT_KEYS, default ~/.config/glkit/keys.json; keys are never printed). Every sent transaction is
appended to data/runs.jsonl and the decided transaction is saved, trimmed, to data/tx/<hash>.json.
Jobs already in runs.jsonl are skipped, so the script can be stopped and restarted.

Budget (studionet is shared): every JSON-RPC request goes through one limiter (default 36 a
minute, all threads together), with a descriptive User-Agent; -32029 backs off exponentially; a
hard cap (--max-tx, default 140, deployment included) stops the run before 150 transactions.
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from mlc.receipts import slim  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUNS = os.path.join(DATA, "runs.jsonl")
DEPLOY = os.path.join(DATA, "deployment.json")
TXDIR = os.path.join(DATA, "tx")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = os.path.join(ROOT, "contracts", "mlc_judge.py")
LANGS = ("en", "es", "zh", "ar", "hi", "sw")
UA = "glkit-research/1.0 (multilingual-consensus; python-requests)"
LOCK = threading.Lock()
SENT = {"n": 0}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


# ---------------------------------------------------------------- request limiter + User-Agent
class Limiter:
    def __init__(self, per_min):
        self.per_min, self.t = per_min, deque()
        self.lock = threading.Lock()
        self.count = 0

    def wait(self):
        while True:
            with self.lock:
                n = time.time()
                while self.t and n - self.t[0] > 60:
                    self.t.popleft()
                if len(self.t) < self.per_min:
                    self.t.append(n)
                    self.count += 1
                    return
                sleep = 60 - (n - self.t[0]) + 0.05
            time.sleep(sleep)


LIMIT = Limiter(36)


def install_limiter():
    import requests
    import genlayer_py.provider.provider as prov
    real = requests.post

    def post(url, *a, **k):
        LIMIT.wait()
        h = dict(k.pop("headers", None) or {})
        h["User-Agent"] = UA
        return real(url, *a, headers=h, **k)
    prov.requests = type("R", (), {"post": staticmethod(post), "exceptions": requests.exceptions})


# ---------------------------------------------------------------- plan
def load_cases():
    return {c["id"]: c for c in (json.load(open(p, encoding="utf-8"))
                                 for p in sorted(glob.glob(os.path.join(DATA, "cases", "*.json"))))}


def plan(phase, cases, done_runs):
    jobs = []
    if phase == "main":
        for cid in sorted(cases):
            for lg in LANGS:
                jobs.append({"job": f"main|{cid}|{lg}|native|0", "case": cid, "lang": lg, "mode": "native", "rep": 0})
    elif phase == "repeat":
        for cid in sorted(c for c in cases if cases[c]["kind"] == "borderline"):
            for rep in (1, 2):
                for lg in LANGS:
                    jobs.append({"job": f"repeat|{cid}|{lg}|native|{rep}", "case": cid, "lang": lg, "mode": "native", "rep": rep})
    elif phase == "repeat2":
        # added after the first repeats: B2 split three ways in English, so 3 more runs per language
        for rep in (3, 4, 5):
            for lg in LANGS:
                jobs.append({"job": f"repeat|B2|{lg}|native|{rep}", "case": "B2", "lang": lg, "mode": "native", "rep": rep})
    elif phase == "translate":
        for cid in sorted(c for c in cases if cases[c]["kind"] == "borderline"):
            for lg in LANGS[1:]:
                jobs.append({"job": f"translate|{cid}|{lg}|translate|0", "case": cid, "lang": lg, "mode": "translate", "rep": 0})
    elif phase == "followup":
        # clear cells whose main-run final outcome missed the expected answer (or did not finalize)
        for r in done_runs:
            if not r["job"].startswith("main|") or not r.get("tx"):
                continue
            c = cases[r["case"]]
            if c["kind"] != "clear":
                continue
            p = os.path.join(TXDIR, r["tx"] + ".json")
            out = None
            if os.path.exists(p):
                t = json.load(open(p))
                from mlc.receipts import final_outcome
                out = final_outcome(t)
            if out != c["expected"]:
                jobs.append({"job": f"followup|{r['case']}|{r['lang']}|native|1", "case": r["case"],
                             "lang": r["lang"], "mode": "native", "rep": 1})
        jobs = jobs[:20]
    return jobs


# ---------------------------------------------------------------- network
def rate_limited(e):
    s = str(e)
    return "-32029" in s or "rate limit" in s.lower() or "429" in s


def retry(fn, tries=8, wait=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1 or "reverted" in str(e):
                raise
            delay = wait * (2 ** i if rate_limited(e) else 1)
            print("  retry in %ds: %s" % (delay, str(e)[:90]), flush=True)
            time.sleep(min(delay, 300))


def key_for(role):
    import fcntl
    from eth_account import Account
    with LOCK, open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)        # other kit agents share this file
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return keys[role]


def take(max_tx):
    with LOCK:
        if SENT["n"] >= max_tx:
            return False
        SENT["n"] += 1
        return True


def client(role):
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(key_for(role))
    c = create_client(chain=studionet, account=acct)
    try:
        c.fund_account(acct.address, 10 ** 20)
    except Exception as e:
        print(role, "fund:", str(e)[:80], flush=True)
    return c, acct.address


def deploy(max_tx):
    if os.path.exists(DEPLOY):
        return json.load(open(DEPLOY))["address"]
    if not take(max_tx):
        raise SystemExit("transaction cap reached before deployment")
    c, addr = client("mlc-0")
    src = open(CONTRACT).read()
    h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
    h = h if isinstance(h, str) else h.hex()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=6000, retries=100)))
    ca = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    json.dump({"address": ca, "deploy_tx": h, "sender": addr, "at": now(), "result": str(r.get("result_name")),
               "source_sha256": hashlib.sha256(src.encode()).hexdigest()}, open(DEPLOY, "w"), indent=1)
    print("deployed", ca, r.get("result_name"), flush=True)
    return ca


def lane(idx, jobs, cases, contract, max_tx):
    c, addr = client(f"mlc-{idx}")
    for job in jobs:
        if not take(max_tx):
            print(f"lane {idx}: transaction cap reached", flush=True)
            return
        text = cases[job["case"]]["texts"][job["lang"]]
        sent, t0 = now(), time.time()
        try:
            h = retry(lambda: c.write_contract(address=contract, function_name="judge",
                                               args=[text, job["lang"], job["mode"]],
                                               fees=c.estimate_transaction_fees()))
            h = h if isinstance(h, str) else h.hex()
        except Exception as e:
            log(dict(job, lane=idx, sender=addr, contract=contract, sent_at=sent, send_error=str(e)[:200]))
            continue
        rec = dict(job, lane=idx, sender=addr, contract=contract, tx=h, sent_at=sent)
        try:
            r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                                  interval=6000, retries=100)))
            rec["decided_wall_s"] = round(time.time() - t0, 1)
            rec["result_name"] = str(r.get("result_name"))
            # the decided receipt has no consensus_history; the full transaction does
            full = dict(retry(lambda: c.get_transaction(transaction_hash=h)))
            save_tx(h, full)
        except Exception as e:
            rec["wait_error"] = str(e)[:200]
        log(rec)


def save_tx(h, full):
    with open(os.path.join(TXDIR, h + ".json"), "w") as f:
        json.dump(slim(full), f, indent=1, ensure_ascii=False)


def log(rec):
    with LOCK:
        with open(RUNS, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"[{rec['lane']}] {rec['job']:<32} {rec.get('result_name') or rec.get('wait_error') or rec.get('send_error')} "
          f"{rec.get('decided_wall_s', '')}s reqs={LIMIT.count}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", help="main, repeat, translate, followup, or several joined by commas")
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--lanes", type=int, default=3)
    ap.add_argument("--max-tx", type=int, default=140)
    ap.add_argument("--rpm", type=int, default=36)
    a = ap.parse_args()
    LIMIT.per_min = a.rpm
    os.makedirs(TXDIR, exist_ok=True)
    install_limiter()
    cases = load_cases()
    runs = [json.loads(x) for x in open(RUNS)] if os.path.exists(RUNS) else []
    done = {r["job"] for r in runs if r.get("tx")}
    SENT["n"] = sum(1 for r in runs if r.get("tx")) + (1 if os.path.exists(DEPLOY) else 0)
    if a.pilot:
        jobs = [{"job": "pilot|C01|en|native|0", "case": "C01", "lang": "en", "mode": "native", "rep": 0}]
        a.lanes = 1
    else:
        jobs = [j for ph in a.phase.split(",") for j in plan(ph.strip(), cases, runs)]
    jobs = [j for j in jobs if j["job"] not in done]
    print(f"{len(jobs)} jobs over {a.lanes} lanes; {SENT['n']} transactions already sent", flush=True)
    contract = deploy(a.max_tx)
    qs = [jobs[i::a.lanes] for i in range(a.lanes)]
    ts = [threading.Thread(target=lane, args=(i, q, cases, contract, a.max_tx)) for i, q in enumerate(qs) if q]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print("finished", now(), "requests", LIMIT.count, flush=True)


if __name__ == "__main__":
    sys.exit(main())
