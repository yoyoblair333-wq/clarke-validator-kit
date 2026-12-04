#!/usr/bin/env python3
"""
Live run on GenLayer studionet: deploy ERC8004Validator, file the 18 validation requests in
data/cases.json, two rule probes, then wait for FINALIZED and save every raw transaction.

    /tmp/glv/bin/python scripts/live_run.py run        deploy (once), send, settle, finalize, read
    /tmp/glv/bin/python scripts/live_run.py finalize   only poll pending transactions to FINALIZED and save them
    /tmp/glv/bin/python scripts/live_run.py retry ID   re-file one case whose transaction did not reach a verdict

Resumable and safe to re-run: every transaction hash is written to docs/live/ledger.json BEFORE
waiting for it, and a step that already has a hash is looked up by that hash, never sent again.
Key: role "erc8004-validator" in ~/.config/glkit/keys.json (GLKIT_KEYS), created under
keys.json.lock and never printed. Pacing: at most one HTTP request every 2.5 s from this process
(24 a minute), a descriptive User-Agent on every request, at most 40 transactions.
"""
import base64
import fcntl
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGER = os.path.join(ROOT, "docs", "live", "ledger.json")
RAW = os.path.join(ROOT, "data", "outputs", "genlayer")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "erc8004-validator"
RPC = "https://studio.genlayer.com/api"
UA = "erc8004-validator-kit/1.0 (+https://github.com/yoyoblair333-wq/clarke-validator-kit; studionet test run)"
MAX_TX = 40
GAP = 2.5


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def install_throttle():
    import requests
    orig = requests.sessions.Session.request
    state = {"last": 0.0, "count": 0}

    def request(self, *a, **kw):
        d = state["last"] + GAP - time.time()
        if d > 0:
            time.sleep(d)
        state["last"] = time.time()
        state["count"] += 1
        h = dict(kw.get("headers") or {})
        h["User-Agent"] = UA
        kw["headers"] = h
        kw.setdefault("timeout", 90)
        return orig(self, *a, **kw)

    requests.sessions.Session.request = request
    return state


def key():
    """Throw-away key, created on first use under the shared lock file. Never printed."""
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            keys[ROLE] = Account.create().key.hex()
            tmp = KEYS + ".erc8004v.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return keys[ROLE]


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = "429" in str(e) or "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:120], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def decode_result(b64):
    from genlayer_py.abi.calldata.decoder import decode
    if not isinstance(b64, str) or not b64:
        return {"status": "none"}
    raw = base64.b64decode(b64)
    if raw[0] == 0:
        v = decode(raw[1:])
        return {"status": "return", "value": v if isinstance(v, (str, int, type(None))) else str(v)}
    return {"status": "user_error" if raw[0] == 1 else "vm_error", "text": raw[1:].decode("utf-8", "replace")[:400]}


class Live:
    def __init__(self):
        self.req = install_throttle()
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        acct = create_account(key())
        self.c = create_client(chain=studionet, account=acct)
        self.addr = acct.address
        self.d = json.load(open(LEDGER)) if os.path.exists(LEDGER) else {
            "network": "studionet", "chain_id": 61999, "api": RPC, "sender": acct.address, "steps": []}
        if not self.d.get("funded"):
            try:
                retry(lambda: self.c.fund_account(acct.address, 10 ** 20), tries=3)
            except Exception as e:
                print("fund:", str(e)[:80])
            self.d["funded"] = now()
            self.save()

    def save(self):
        os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
        self.d["requests_last_session"] = self.req["count"]
        tmp = LEDGER + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.d, f, indent=1)
        os.replace(tmp, LEDGER)

    def step(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def sent(self):
        return sum(1 for s in self.d["steps"] if s.get("tx"))

    def send(self, name, method, args, extra=None):
        s = self.step(name)
        if s and s.get("tx"):
            return s
        if self.sent() >= MAX_TX:
            raise SystemExit("transaction cap %d reached" % MAX_TX)
        s = {"name": name, "method": method, "planned_at": now()}
        s.update(extra or {})
        try:
            if method == "deploy":
                h = retry(lambda: self.c.deploy_contract(code=args[0], args=args[1:], fees=self.c.estimate_transaction_fees()), tries=4)
            else:
                h = retry(lambda: self.c.write_contract(address=self.d["contract"], function_name=method, args=args,
                                                        fees=self.c.estimate_transaction_fees()), tries=4)
        except Exception as e:
            s.update({"tx": None, "send_error": str(e)[:400], "sent_at": now()})
            self.d["steps"].append(s)
            self.save()
            print(name, "NOT SENT", str(e)[:160], flush=True)
            return s
        h = h if isinstance(h, str) else h.hex()
        s.update({"tx": h if h.startswith("0x") else "0x" + h, "sent_at": now()})
        self.d["steps"].append(s)
        self.save()
        print(name, "sent", s["tx"][:12], flush=True)
        return s

    def settle(self, s):
        if s.get("decided") or not s.get("tx"):
            return s
        r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=s["tx"], wait_until="decided", interval=8000, retries=300)))
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        s["result"] = str(r.get("result_name") or r.get("result"))
        if isinstance(leader, dict):
            s["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            s["decoded"] = decode_result(res if isinstance(res, str) else (res or {}).get("raw"))
        votes = cd.get("votes")
        if isinstance(votes, dict):
            s["votes"] = sorted(str(v) for v in votes.values())
        if s["method"] == "deploy":
            s["contract_address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        s["decided"] = now()
        self.save()
        print(s["name"], s["result"], s.get("execution"), s.get("votes"), flush=True)
        return s

    def raw(self, h):
        import requests
        r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash", "params": [h]},
                          headers={"Content-Type": "application/json"})
        return r.json()["result"]

    def finalize(self, s, limit=3600):
        if not s.get("tx") or s.get("final_file"):
            return s
        t0 = time.time()
        while time.time() - t0 < limit:
            rec = retry(lambda: self.raw(s["tx"]))
            st = str(rec.get("status"))
            if st in ("FINALIZED", "CANCELED", "UNDETERMINED") and st != "ACCEPTED":
                os.makedirs(RAW, exist_ok=True)
                f = os.path.join(RAW, "%s.%s.json" % (s["name"], s["tx"]))
                with open(f, "w") as fh:
                    json.dump(rec, fh, indent=1, sort_keys=True, default=str)
                s.update({"final_status": st, "final_result": rec.get("result_name"),
                          "final_file": os.path.relpath(f, ROOT), "finalized_seen": now()})
                self.save()
                print(s["name"], "->", st, rec.get("result_name"), flush=True)
                return s
            time.sleep(20)
        print(s["name"], "still not final", flush=True)
        return s

    def read(self, method, args):
        return retry(lambda: self.c.read_contract(address=self.d["contract"], function_name=method, args=args))


def cases():
    return json.load(open(os.path.join(ROOT, "data", "cases.json")))["cases"]


def req_text(c):
    return open(os.path.join(ROOT, c["request_file"]), "rb").read().decode("utf-8")


def deploy(live):
    if live.d.get("contract"):
        return
    src = open(os.path.join(ROOT, "contracts", "erc8004_validator.py")).read()
    s = live.send("deploy", "deploy", [src, "studionet"], {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    live.settle(s)
    live.d["contract"] = s["contract_address"]
    live.save()


def run(live):
    if "hand_key_sha256" not in live.d:          # the hand labels are frozen before the first transaction
        live.d["hand_key_sha256"] = hashlib.sha256(open(os.path.join(ROOT, "data", "cases.json"), "rb").read()).hexdigest()
        live.d["hand_key_frozen_at"] = now()
        live.save()
    deploy(live)
    pend = []
    for c in cases():
        pend.append(live.send("case_" + c["id"], "validate", [req_text(c), c["request_hash"]],
                              {"case": c["id"], "request_hash": c["request_hash"]}))
    for s in pend:
        live.settle(s)
    cs = {c["id"]: c for c in cases()}
    probes = [
        live.send("probe_hash_mismatch", "validate", [req_text(cs["S1"]), cs["S2"]["request_hash"]],
                  {"expect": "request_hash is not keccak256 of the request bytes"}),
        live.send("probe_rejudge", "validate", [req_text(cs["S1"]), cs["S1"]["request_hash"]],
                  {"expect": "already validated"}),
    ]
    for s in probes:
        live.settle(s)
    finalize_all(live)
    reads(live)


def finalize_all(live):
    for s in live.d["steps"]:
        live.finalize(s)


def reads(live):
    out = {"contract": live.d["contract"], "read_at": now(), "info": live.read("info", []),
           "rubrics": live.read("rubrics", []), "responses": {}, "evidence": {}}
    for c in cases():
        try:
            out["responses"][c["request_hash"]] = live.read("get_response", [c["request_hash"]])
            out["evidence"][c["request_hash"]] = live.read("get_evidence", [c["request_hash"]])
        except Exception as e:
            out["responses"][c["request_hash"]] = {"error": str(e)[:200]}
    os.makedirs(RAW, exist_ok=True)
    with open(os.path.join(RAW, "reads.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
    print("reads saved", flush=True)


def retry_case(live, cid):
    c = next(x for x in cases() if x["id"] == cid)
    n = 2
    while live.step("case_%s_try%d" % (cid, n)):
        n += 1
    s = live.send("case_%s_try%d" % (cid, n), "validate", [req_text(c), c["request_hash"]],
                  {"case": cid, "request_hash": c["request_hash"], "retry_of": "case_" + cid})
    live.settle(s)
    live.finalize(s)
    reads(live)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    live = Live()
    if cmd == "run":
        run(live)
    elif cmd == "finalize":
        finalize_all(live)
        reads(live)
    elif cmd == "retry":
        retry_case(live, sys.argv[2])
    else:
        raise SystemExit(__doc__)
    print("transactions sent:", live.sent(), "HTTP requests this session:", live.req["count"])
