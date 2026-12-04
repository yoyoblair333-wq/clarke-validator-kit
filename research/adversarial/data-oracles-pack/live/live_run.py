#!/usr/bin/env python3
"""
Studionet confirmations for the data-oracles adversarial pack.

    /tmp/glv/bin/python live/live_run.py            # genlayer-py 0.19.x; resumable

Rules (studionet is shared and congested):
  * at most PER_MIN (25) HTTP requests in any 60 s, every request with a User-Agent naming this pack;
  * at most MAX_TX (40, under the pack's 80 cap) transactions, deploys included, counted before sending;
  * every hash is written to live/run.json the moment it is known; a step with a hash is looked up by
    that hash (wait_for_transaction_receipt), never re-sent;
  * one throw-away key, role "advpack3" in ~/.config/glkit/keys.json (outside the repository),
    created under keys.json.lock and never printed.

Steps
  G  glgov: original vs patched IndexedClauses; record() euro-area HICP for 2024-06 (the ECB holds it
     only in a bulk re-issue of 2024-09-18: G1 live), the euro-area unemployment rate for 2025-10 and
     2025-11 (was G2's re-load premise visible live? it was not: see README), and October 2026 payrolls
     while preliminary (stored by the original, not by the patched contract: G4 live).
  S  glsports: original vs patched FanPool; record_result() for the 2024 Belgian GP with starts_at
     2000-01-01 (both accept it, correctly for the patched one: today is long after the real window).
  E  glevidence: original vs patched EvidenceCourt; judge() on Open-Meteo with a keep path that does
     not exist ('{}' judged vs UNAVAILABLE); patched judge() with level digits (expected revert).
  R  glrwa: patched ReserveCovenant on Tether and Hashnote (no regression on real feeds).
"""
import fcntl
import hashlib
import json
import os
import sys
import threading
import time
import types
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RUN = os.path.join(HERE, "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "advpack3"
RPC = "https://studio.genlayer.com/api"
UA = "clarke-validator-kit/data-oracles-adversarial-pack-1.0 (research)"
MAX_TX, PER_MIN = 40, 25
LFSI = "ecb:LFSI/M.I9.S.UNEHRT.TOTAL0.15_74.T"
HICP = "ecb:ICP/M.U2.N.000000.4.ANR"
PAYROLLS = "bls:CES0000000001"
F1 = "f1|2024|14|9574"
METEO = "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true"
KEEP_MISSING = json.dumps({"profile": "json", "keep": ["current_weather.no_such_field"]})
DROP = json.dumps({"profile": "json", "drop": ["generationtime_ms"]})
Q = "Does this weather report say the current temperature is above 0 degrees Celsius?"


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
                wait = 60.5 - (t - self.times[0])
            time.sleep(wait)


BUCKET = Bucket(PER_MIN)


def patch_genlayer_py():
    import requests
    import genlayer_py.provider.provider as p

    def _post(url, **kw):
        BUCKET.take()
        h = dict(kw.pop("headers", None) or {})
        h["User-Agent"] = UA
        h.setdefault("Content-Type", "application/json")
        return requests.post(url, headers=h, timeout=kw.pop("timeout", 90), **kw)
    p.requests = types.SimpleNamespace(post=_post, exceptions=requests.exceptions)


def key_for(role):
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
            if role not in keys:
                keys[role] = Account.create().key.hex()
                tmp = KEYS + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(keys, f)
                os.chmod(tmp, 0o600)
                os.replace(tmp, KEYS)
            return keys[role]
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=6):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if i == tries - 1:
                raise
            print("  retry:", msg[:120], flush=True)
            time.sleep(10 * (i + 1))


class Run:
    def __init__(self):
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        patch_genlayer_py()
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "network": "studionet", "genlayer_py": "0.19.x", "user_agent": UA, "steps": [], "reads": []}
        acct = create_account(key_for(ROLE))
        self.c = create_client(chain=studionet, endpoint=RPC, account=acct)
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:  # noqa: BLE001
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        tmp = RUN + ".tmp"
        json.dump(self.d, open(tmp, "w"), indent=1)
        os.replace(tmp, RUN)

    def step(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, send, extra):
        s = self.step(name)
        if s and s.get("result"):
            return s
        if not s:
            if len(self.d["steps"]) >= MAX_TX:
                raise SystemExit("transaction budget reached")
            h = send()
            h = h if isinstance(h, str) else h.hex()
            s = {"name": name, "tx": h, "sent_at": now()}
            s.update(extra)
            self.d["steps"].append(s)
            self.save()                                   # the hash is on disk before we wait
        r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=s["tx"], wait_until="decided", interval=6000, retries=150)))
        s["result"] = str(r.get("result_name") or r.get("result") or r.get("status_name"))
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            s["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if s["execution"] != "SUCCESS" and res is not None:
                s["error"] = json.dumps(res, default=str)[:600]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                s["returned"] = str(res["payload"].get("readable"))[:1500]
        votes = cd.get("votes")
        if isinstance(votes, dict):
            s["votes"] = sorted(str(v) for v in votes.values())
        s["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        self.save()
        print(name, s["result"], s.get("execution"), s.get("votes"), s.get("error", "")[:160], flush=True)
        time.sleep(2)
        return s

    def deploy(self, name, path):
        src = open(os.path.join(ROOT, path)).read()
        return self._send(name, lambda: self.c.deploy_contract(code=src, args=[], fees=self.c.estimate_transaction_fees()),
                          {"source": path, "source_sha256": hashlib.sha256(src.encode()).hexdigest()})["address"]

    def write(self, name, address, fn, args):
        return self._send(name, lambda: self.c.write_contract(address=address, function_name=fn, args=args,
                                                             fees=self.c.estimate_transaction_fees()),
                          {"contract": address, "method": fn, "args": args})

    def read(self, name, address, fn, args):
        try:
            v = retry(lambda: self.c.read_contract(address=address, function_name=fn, args=args), tries=3)
            v = json.loads(json.dumps(v, default=str))
        except Exception as e:  # noqa: BLE001
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "contract": address, "method": fn, "args": args, "value": v}]
        self.save()
        print("read", name, json.dumps(v)[:300], flush=True)
        return v


def phase_g(run):
    for t, path in (("original", "targets/glgov_indexed_clauses.py"), ("patched", "patched/glgov_indexed_clauses.py")):
        a = run.deploy(f"G_{t}_deploy", path)
        for ref, period in ((LFSI, "2025-10"), (LFSI, "2025-11"), (HICP, "2024-06")):
            run.write(f"G_{t}_record_{ref.split('/')[0]}_{period}", a, "record", [ref, period, "2026-12-01"])
        run.write(f"G_{t}_record_payrolls_2026-10", a, "record", [PAYROLLS, "2026-10", "2026-12-01"])
        run.read(f"G_{t}_reading_payrolls_2026-10", a, "reading", [PAYROLLS, "2026-10", "2026-12-01"])


def phase_s(run):
    for t, path in (("original", "targets/glsports_fan_pool.py"), ("patched", "patched/glsports_fan_pool.py")):
        a = run.deploy(f"S_{t}_deploy", path)
        run.write(f"S_{t}_record_result_bogus_start", a, "record_result", [F1, "2000-01-01T00:00:00Z"])
        run.read(f"S_{t}_result", a, "result", [F1])


def phase_e(run):
    for t, path in (("original", "targets/glevidence_evidence_court.py"),
                    ("patched", "patched/glevidence_evidence_court.py")):
        a = run.deploy(f"E_{t}_deploy", path)
        run.write(f"E_{t}_judge_keep_missing", a, "judge", [Q, METEO, "GET", KEEP_MISSING, "exact"])
        run.read(f"E_{t}_entry_1", a, "get", [1])
        if t == "patched":
            run.write("E_patched_judge_digits", a, "judge", [Q, METEO, "GET", DROP, "digits"])


def phase_r(run):
    a = run.deploy("R_patched_deploy", "patched/glrwa_reserve_covenant.py")
    run.write("R_patched_watch_tether", a, "watch", ["tether-usdt", 10000, 120])
    run.write("R_patched_refresh_tether", a, "refresh", [0])
    run.write("R_patched_watch_hashnote", a, "watch", ["hashnote-usyc", 9990, 30])
    run.write("R_patched_refresh_hashnote", a, "refresh", [1])
    run.read("R_patched_covenant_0", a, "covenant", [0])
    run.read("R_patched_covenant_1", a, "covenant", [1])


if __name__ == "__main__":
    run = Run()
    phases = {"G": phase_g, "S": phase_s, "E": phase_e, "R": phase_r}
    for p in (sys.argv[1:] or list(phases)):
        phases[p](run)
    print("transactions:", len(run.d["steps"]))
