#!/usr/bin/env python3
"""
Live studionet measurements for the Optimistic Democracy replication (<= 100 transactions).

    /tmp/glv/bin/python scripts/run_live.py            # runs (or resumes) the whole plan
    /tmp/glv/bin/python scripts/run_live.py --dry-run  # prints the plan and the tx budget only

Plan (data/live/plan.json is written from this, so the analysis knows what was intended):

    E1  vote(50) x10   rotations funded 2, appeal rounds funded 2; every accepted decision is
                       appealed (up to 2 appeals) -> round sizes, rotations, appeal ladder sizes
    E2  vote(70) x10   rotations funded 2, no appeal -> majority rule vs the binomial answer
    E3  vote(0)  x2    no rotation, 1 appeal round funded; the Undetermined result gets a
                       leader appeal -> leader-appeal committee size
    E4  judge  x16     the 12 items GenLayer's jury got WRONG in research/jury-vs-single plus 4
                       contested ones it got right; rotations funded 2, 1 appeal round funded;
                       every accepted decision is appealed once -> does a fresh 7-seat appeal
                       overturn a wrong majority when the errors are shared?

Safety rails
  * Hard cap: --max-tx (default 95, never above 100) counts deploys, writes and appeals.
  * Rate: a token bucket wraps every HTTP request this process makes (genlayer-py and web3
    included): <= 25 requests per minute, small bursts allowed so an appeal fits its window.
  * User-Agent: every request carries UA (below), not the library default.
  * Resumable: data/live/runs.jsonl is append-only. Before each send an "intent" line with the
    sender nonce is written; on restart a job with an intent but no hash is NOT resent if the
    nonce moved (it is marked lost_hash instead). Jobs with a hash are only re-watched.
  * Keys: one throw-away account under role "odsec-1" in ~/.config/glkit/keys.json, read and
    written only while holding an exclusive flock on keys.json.lock. The key is never printed.
"""
import argparse
import fcntl
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LIVE = os.path.join(ROOT, "data", "live")
RUNS = os.path.join(LIVE, "runs.jsonl")
TXDIR = os.path.join(LIVE, "tx")
ITEMS = os.path.join(ROOT, "data", "items_subset.jsonl")
CONTRACT = os.path.join(ROOT, "contracts", "od_probe.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "odsec-1"
RPC = "https://studio.genlayer.com/api"
UA = "glkit-odsec-replication/1.0 (research; contact via repository issues)"
RATE_PER_MIN = 25
DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
FINAL = ("FINALIZED", "CANCELED")

# ---------------------------------------------------------------- rate limit + user agent
_BUCKET = {"tokens": 4.0, "t": time.time(), "n": 0}
_BLOCK = threading.Lock()
CAP = 5.0


def _take():
    with _BLOCK:
        while True:
            now = time.time()
            _BUCKET["tokens"] = min(CAP, _BUCKET["tokens"] + (now - _BUCKET["t"]) * RATE_PER_MIN / 60.0)
            _BUCKET["t"] = now
            if _BUCKET["tokens"] >= 1:
                _BUCKET["tokens"] -= 1
                _BUCKET["n"] += 1
                return
            time.sleep((1 - _BUCKET["tokens"]) * 60.0 / RATE_PER_MIN + 0.01)


_orig = requests.Session.request


def _limited(self, method, url, **kw):
    _take()
    h = dict(kw.pop("headers", None) or {})
    h["User-Agent"] = UA
    kw.setdefault("timeout", 60)
    return _orig(self, method, url, headers=h, **kw)


requests.Session.request = _limited


# ---------------------------------------------------------------- helpers
def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def rpc(method, params):
    r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).json()
    if "error" in r:
        raise RuntimeError(json.dumps(r["error"])[:300])
    return r["result"]


def retry(fn, tries=6, wait=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            s = str(e)
            if i == tries - 1 or "reverted" in s or "CanNotAppeal" in s:
                raise
            d = wait * (2 ** i if ("-32029" in s or "429" in s or "rate" in s.lower()) else 1)
            print("  retry in %ds: %s" % (d, s[:100]), flush=True)
            time.sleep(min(d, 240))


def key_for(role):
    """Read (or create) the throw-away key for `role` under an exclusive lock. Never printed."""
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role not in keys:
                keys[role] = Account.create().key.hex()
                tmp = KEYS + ".tmp-odsec"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[role]
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def load_runs():
    out = []
    if os.path.exists(RUNS):
        for line in open(RUNS):
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def log(rec):
    os.makedirs(LIVE, exist_ok=True)
    rec = dict(rec, logged_at=now())
    with open(RUNS, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print("  log", {k: (v[:14] if isinstance(v, str) and v.startswith("0x") else v)
                    for k, v in rec.items() if k in ("job", "event", "tx", "status", "note")}, flush=True)


# ---------------------------------------------------------------- the plan
def build_plan():
    items = [json.loads(x) for x in open(ITEMS)]
    plan = [{"job": "deploy", "kind": "deploy"}]
    for i in range(10):
        plan.append({"job": f"E1|vote50|{i}", "kind": "vote", "args": [50], "rotations": 2,
                     "appeal_rounds": 2, "appeals": 2})
    for i in range(10):
        plan.append({"job": f"E2|vote70|{i}", "kind": "vote", "args": [70], "rotations": 2,
                     "appeal_rounds": 0, "appeals": 0})
    for i in range(2):
        plan.append({"job": f"E3|vote0|{i}", "kind": "vote", "args": [0], "rotations": 0,
                     "appeal_rounds": 1, "appeals": 1, "appeal_undetermined": True})
    for it in items:
        plan.append({"job": f"E4|judge|{it['id']}", "kind": "judge", "item": it["id"],
                     "args": [it["question"], it["text"]], "rotations": 2, "appeal_rounds": 1, "appeals": 1})
    return plan


def worst_case_tx(plan):
    return sum(1 + p.get("appeals", 0) for p in plan)


# ---------------------------------------------------------------- runner
class Runner:
    def __init__(self, max_tx):
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        self.max_tx = max_tx
        self.acct = create_account(key_for(ROLE))
        self.addr = self.acct.address
        self.c = create_client(chain=studionet, account=self.acct)
        self.runs = load_runs()
        self.sent = sum(1 for r in self.runs if r.get("event") in ("sent", "appeal_sent", "lost_hash"))
        if not any(r.get("event") == "funded" for r in self.runs):
            retry(lambda: self.c.fund_account(self.addr, 10 ** 21))
            log({"job": "fund", "event": "funded", "sender": self.addr})

    def nonce(self):
        return int(rpc("eth_getTransactionCount", [self.addr, "latest"]), 16)

    def budget_ok(self):
        return self.sent < self.max_tx

    def fees(self, rotations, appeal_rounds):
        return self.c.estimate_transaction_fees({
            "leaderTimeunitsAllocation": 100, "validatorTimeunitsAllocation": 200,
            "rotations": [rotations] * (appeal_rounds + 1), "appealRounds": appeal_rounds})

    def status(self, h):
        return rpc("gen_getTransactionStatus", [h])

    def lifecycle(self, h):
        return self.c.get_transaction_lifecycle(h)

    def wait(self, h, want, every=3.0, timeout=3600):
        t0, last = time.time(), None
        while time.time() - t0 < timeout:
            try:
                st = self.status(h)
            except Exception as e:
                print("  status err", str(e)[:80], flush=True)
                time.sleep(every)
                continue
            if st != last:
                print(f"  {h[:12]} {st} {now()}", flush=True)
                last = st
            if st in want:
                return st
            time.sleep(every)
        raise TimeoutError(f"{h} still {last}")

    def hash_of(self, job):
        for r in self.runs:
            if r.get("job") == job and r.get("event") == "sent":
                return r["tx"]
        return None

    def guarded_send(self, job, fn):
        """Intent line (with nonce) -> send -> hash line. Returns the hash or None."""
        prior = [r for r in self.runs if r.get("job") == job]
        if any(r.get("event") == "sent" for r in prior):
            return self.hash_of(job)
        if any(r.get("event") == "lost_hash" for r in prior):
            return None
        intents = [r for r in prior if r.get("event") == "intent"]
        if intents and self.nonce() > intents[-1]["nonce"]:
            rec = {"job": job, "event": "lost_hash", "note": "nonce moved after intent; not resent"}
            log(rec)
            self.runs.append(rec)
            self.sent += 1
            return None
        if not self.budget_ok():
            raise SystemExit(f"tx cap {self.max_tx} reached")
        rec = {"job": job, "event": "intent", "nonce": self.nonce(), "at": now()}
        log(rec)
        self.runs.append(rec)
        h = fn()
        h = h if isinstance(h, str) else h.hex()
        rec = {"job": job, "event": "sent", "tx": h, "at": now()}
        log(rec)
        self.runs.append(rec)
        self.sent += 1
        return h

    def contract(self):
        for r in self.runs:
            if r.get("event") == "deployed":
                return r["address"]
        src = open(CONTRACT).read()
        h = self.guarded_send("deploy", lambda: retry(lambda: self.c.deploy_contract(
            code=src, args=[], fees=self.fees(0, 0))))
        self.wait(h, DECIDED + FINAL)
        tx = retry(lambda: rpc("eth_getTransactionByHash", [h]))
        addr = (tx.get("data") or {}).get("contract_address") or tx.get("to_address")
        import hashlib
        rec = {"job": "deploy", "event": "deployed", "address": addr, "tx": h,
               "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        log(rec)
        self.runs.append(rec)
        return addr

    def appeal(self, job, h, n, undetermined=False):
        """Appeal the active decision. Quote first (short), else lifecycle decision id and an
        over-payment (Studio refunds the surplus, see research/gas-simulator-scenarios)."""
        aj = f"{job}|appeal{n}"
        t0 = time.time()
        did, value, src = None, None, None
        try:
            q = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "gen_estimateLatestAppealCharge",
                                         "params": [{"txId": h}]}, timeout=6).json().get("result")
            if isinstance(q, dict):
                did, value, src = int(q["decisionId"]), int(q["bond"]) + int(q["funding"]), "quote"
        except Exception:
            pass
        if did is None:
            try:
                lc = self.lifecycle(h)
                did = int(lc["decision_id"]) if lc.get("decision_id") is not None else n
            except Exception:
                did = n
            value, src = 30000, "fixed over-payment (quote unavailable)"
        rec = {"job": aj, "event": "appeal_intent", "decision_id": did, "value": value, "value_source": src,
               "undetermined": undetermined, "at": now()}
        log(rec)
        self.runs.append(rec)
        try:
            self.c.appeal_transaction(transaction_id=h, value=value, expected_decision_id=did)
            rec = {"job": aj, "event": "appeal_sent", "tx": h, "decision_id": did,
                   "secs_after_seen": round(time.time() - t0, 1), "at": now()}
            self.sent += 1
        except Exception as e:
            rec = {"job": aj, "event": "appeal_failed", "tx": h, "error": str(e)[:300], "at": now()}
            # a send that raised may still have reached the chain; count it against the cap
            self.sent += 1
        log(rec)
        self.runs.append(rec)
        return rec["event"] == "appeal_sent", did

    def watch(self, p, h):
        """Wait for the decision, appeal as planned, then wait for FINALIZED."""
        appeals_left = p.get("appeals", 0)
        done_appeals = sum(1 for r in self.runs if r.get("job", "").startswith(p["job"] + "|appeal")
                           and r.get("event") in ("appeal_sent", "appeal_failed"))
        appeals_left -= done_appeals
        st = self.wait(h, DECIDED + FINAL, every=2.5)
        last_did = None
        while st not in FINAL and appeals_left > 0 and self.budget_ok():
            ok_status = st == "ACCEPTED" or (p.get("appeal_undetermined") and st == "UNDETERMINED")
            if not ok_status:
                break
            ok, did = self.appeal(p["job"], h, done_appeals + 1, undetermined=(st == "UNDETERMINED"))
            done_appeals += 1
            appeals_left -= 1
            if not ok or appeals_left <= 0:
                break
            # wait for the appeal to resolve: the decision id moves on (successful appeal and a
            # new accepted decision) or the transaction finalizes (failed appeal, window ran out)
            t0 = time.time()
            nxt = None
            while time.time() - t0 < 1800:
                time.sleep(4)
                try:
                    lc = self.lifecycle(h)
                except Exception:
                    continue
                name = lc.get("stored_status_name")
                if name == "Finalized":
                    nxt = "FINALIZED"
                    break
                if lc.get("decision_active") and lc.get("decision_id") is not None and int(lc["decision_id"]) != did:
                    nxt = self.status(h)
                    break
            if nxt is None or nxt in FINAL:
                break
            st = nxt
            last_did = did
        self.wait(h, FINAL, every=6, timeout=5400)
        self.save_tx(p["job"], h)

    def save_tx(self, job, h):
        os.makedirs(TXDIR, exist_ok=True)
        path = os.path.join(TXDIR, h + ".json")
        if os.path.exists(path):
            return
        sys.path.insert(0, ROOT)
        from odsec.receipts import slim
        tx = retry(lambda: rpc("eth_getTransactionByHash", [h]))
        with open(path, "w") as f:
            json.dump(slim(tx), f, indent=1)
        rec = {"job": job, "event": "finalized_saved", "tx": h, "status": tx.get("status")}
        log(rec)
        self.runs.append(rec)

    def run(self, plan):
        addr = self.contract()
        for p in plan:
            if p["kind"] == "deploy":
                continue
            if any(r.get("job") == p["job"] and r.get("event") == "finalized_saved" for r in self.runs):
                continue
            if not self.budget_ok() and not self.hash_of(p["job"]):
                print("tx cap reached; stopping", flush=True)
                break
            print(f"== {p['job']}  (sent so far {self.sent}, requests {_BUCKET['n']})", flush=True)
            fn = "vote" if p["kind"] == "vote" else "judge"
            h = self.guarded_send(p["job"], lambda: retry(lambda: self.c.write_contract(
                address=addr, function_name=fn, args=p["args"],
                fees=self.fees(p["rotations"], p["appeal_rounds"]))))
            if not h:
                continue
            try:
                self.watch(p, h)
            except Exception as e:
                rec = {"job": p["job"], "event": "watch_error", "tx": h, "error": str(e)[:300]}
                log(rec)
                self.runs.append(rec)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-tx", type=int, default=95)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.max_tx = min(a.max_tx, 100)
    plan = build_plan()
    os.makedirs(LIVE, exist_ok=True)
    with open(os.path.join(LIVE, "plan.json"), "w") as f:
        json.dump([{k: v for k, v in p.items() if k != "args" or p["kind"] != "judge"} for p in plan], f, indent=1)
    print(f"{len(plan)} jobs, worst-case transactions {worst_case_tx(plan)}, cap {a.max_tx}", flush=True)
    if a.dry_run:
        return
    Runner(a.max_tx).run(plan)
    print("finished", now(), "requests", _BUCKET["n"], flush=True)


if __name__ == "__main__":
    sys.exit(main())
