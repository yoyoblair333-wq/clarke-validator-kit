#!/usr/bin/env python3
"""
Live VerdictBond demo on GenLayer studionet: 12 real verdicts, a bond on each, an appeal of each,
and deterministic settlement after the window.

    /tmp/glv/bin/python scripts/live_run.py open     deploy; open 12 cases (validators decide each)
    /tmp/glv/bin/python scripts/live_run.py bonds    read each verdict's receipt -> signals -> quote ->
                                                     issue; underwrite 10 of 12; 3 rule probes
    /tmp/glv/bin/python scripts/live_run.py appeal   one appeal per case (a fresh decision of the same question)
    /tmp/glv/bin/python scripts/live_run.py settle   after every window has closed: settle all 12; 3 probes
    /tmp/glv/bin/python scripts/live_run.py fetch    full transactions by hash -> data/tx/
    /tmp/glv/bin/python scripts/live_run.py all      the five phases in order

Resumable and safe to re-run: every transaction hash is written to data/live_run.json BEFORE
waiting for it, and a step that already has a hash is looked up by that hash, never sent again.
Keys: ~/.config/glkit/keys.json (GLKIT_KEYS), roles "verdictbond-*", created under keys.json.lock
and never printed. Pacing: at most one HTTP request every 2.5 s from this process (24 a minute), a
User-Agent on every request, and at most 100 transactions.
"""
import argparse
import base64
import fcntl
import json
import os
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(os.path.dirname(ROOT), "glshield")]
import verdictbond as vb  # noqa: E402
from vbtools import cases as CS  # noqa: E402
from vbtools.receipts import signals as receipt_signals  # noqa: E402

DATA = os.path.join(ROOT, "data")
RUN = os.path.join(DATA, "live_run.json")
TXDIR = os.path.join(DATA, "tx")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLES = {"operator": "verdictbond-operator", "buyer": "verdictbond-buyer",
         "underwriter": "verdictbond-underwriter", "appellant": "verdictbond-appellant"}
MAX_TX = 100
GAP = 2.5
UA = "verdictbond-kit/1.0 (+https://github.com/yoyoblair333-wq/clarke-validator-kit)"
WINDOW = 4800                      # appeal window, seconds: long enough for 12 opens, bonds and appeals in sequence
PAYOUT = 10_000
MARGIN = 30


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def jsonable(v):
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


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


def keys_for(roles):
    """Throw-away keys, created on first use under the shared lock file. Never printed."""
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        changed = False
        for r in roles:
            if r not in keys:
                keys[r] = Account.create().key.hex()
                changed = True
        if changed:
            tmp = KEYS + ".verdictbond.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return {r: keys[r] for r in roles}


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = "429" in str(e) or "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:100], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def decode_result(b64):
    """Receipt result: first byte 0 = return (calldata follows), 1 = user error, 2 = VM error."""
    from genlayer_py.abi.calldata.decoder import decode
    if not isinstance(b64, str) or not b64:
        return {"status": "none"}
    raw = base64.b64decode(b64)
    if raw[:1] not in (b"\x00", b"\x01", b"\x02"):
        return {"status": "other", "text": raw[:200].decode("utf-8", "replace")}
    if raw[0] == 0:
        return {"status": "return", "value": jsonable(decode(raw[1:]))}
    return {"status": "user_error" if raw[0] == 1 else "vm_error", "text": raw[1:].decode("utf-8", "replace")[:400]}


class Live:
    def __init__(self):
        self.req = install_throttle()
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {
            "network": "studionet", "chain_id": 61999, "api": "https://studio.genlayer.com/api",
            "window": WINDOW, "payout": PAYOUT, "steps": [], "reads": [], "accounts": {}, "signals": {}}
        ks = keys_for(list(ROLES.values()))
        self.c, self.addr = {}, {}
        for short, role in ROLES.items():
            acct = create_account(ks[role])
            self.c[short] = create_client(chain=studionet, account=acct)
            self.addr[short] = acct.address
            if self.d["accounts"].get(short) != acct.address:
                try:
                    retry(lambda: self.c[short].fund_account(acct.address, 10 ** 20), tries=3)
                except Exception as e:
                    print("fund:", str(e)[:80])
                self.d["accounts"][short] = acct.address
                self.save()
        self.reader = self.c["operator"]

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        self.d["requests_last_session"] = self.req["count"]
        tmp = RUN + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.d, f, indent=1)
        os.replace(tmp, RUN)

    def step(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def sent(self):
        return sum(1 for s in self.d["steps"] if s.get("tx"))

    def send(self, name, role, method, args, expect=None, wait=True):
        s = self.step(name)
        if s and s.get("tx"):
            return self.await_(s) if wait else s
        if s and s.get("send_error"):
            return s
        if self.sent() >= MAX_TX:
            raise SystemExit("transaction cap %d reached" % MAX_TX)
        c = self.c[role]
        s = {"name": name, "role": role, "method": method, "args": args, "planned_at": now()}
        if expect:
            s["expect"] = expect
        try:
            if method == "deploy":
                code = open(os.path.join(ROOT, "contracts", "verdict_bond.py")).read()
                h = retry(lambda: c.deploy_contract(code=code, args=args, fees=c.estimate_transaction_fees()), tries=4)
            else:
                h = retry(lambda: c.write_contract(address=self.d["contract"], function_name=method, args=args,
                                                   fees=c.estimate_transaction_fees()), tries=4)
        except Exception as e:                       # refused before it became a transaction
            s.update({"tx": None, "send_error": str(e)[:400], "sent_at": now()})
            self.d["steps"].append(s)
            self.save()
            print(name, "NOT SENT", str(e)[:160], flush=True)
            return s
        h = h if isinstance(h, str) else h.hex()
        s.update({"tx": h if h.startswith("0x") else "0x" + h, "sent_at": now()})
        self.d["steps"].append(s)
        self.save()                                  # the hash is on disk before we wait
        print(name, "sent", s["tx"][:12], "(%d tx)" % self.sent(), flush=True)
        return self.await_(s) if wait else s

    def await_(self, s):
        if not s.get("tx") or (s.get("decided") and (s.get("decoded") or s["method"] == "deploy")):
            return s
        r = dict(retry(lambda: self.reader.wait_for_transaction_receipt(
            transaction_hash=s["tx"], wait_until="decided", interval=8000, retries=400)))
        if s["method"] != "deploy":                   # the receipt's result may come without "raw"; re-read the tx
            r = dict(r, **{k: v for k, v in self.get_tx(s["tx"]).items() if k in ("consensus_data", "result_name")})
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        s["result"] = str(r.get("result_name") or r.get("result"))
        s["rotations"] = r.get("rotation_count")
        if isinstance(leader, dict):
            s["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if isinstance(res, dict):
                raw = res.get("raw")
                if isinstance(raw, str):
                    s["decoded"] = decode_result(raw)
            elif isinstance(res, str):
                s["decoded"] = decode_result(res)
        votes = cd.get("votes")
        if isinstance(votes, dict):
            s["votes"] = sorted(str(v) for v in votes.values())
        if s["method"] == "deploy":
            s["contract_address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        s["decided"] = now()
        self.save()
        d = s.get("decoded") or {}
        print(s["name"], s["result"], s.get("execution"), s.get("votes"),
              json.dumps(d.get("value", d.get("text", "")))[:180], flush=True)
        return s

    def value(self, s):
        d = (s or {}).get("decoded") or {}
        return d.get("value") if d.get("status") == "return" else None

    def read(self, name, method, args):
        v = jsonable(retry(lambda: self.reader.read_contract(address=self.d["contract"], function_name=method, args=args)))
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": method, "args": args, "value": v}]
        self.save()
        return v

    def get_tx(self, h):
        t = jsonable(dict(retry(lambda: self.reader.get_transaction(transaction_hash=h))))
        for k in ("r", "s", "v"):
            t.pop(k, None)
        return t

    def save_tx(self, h, t, deploy=False):
        os.makedirs(TXDIR, exist_ok=True)
        if deploy:
            t.pop("data", None)
            t.pop("tx_data", None)
        with open(os.path.join(TXDIR, h + ".json"), "w") as f:
            json.dump(t, f, indent=1)


# ------------------------------------------------------------------ phases

def p_open(live):
    s = live.send("deploy", "operator", "deploy", [WINDOW])
    if not live.d.get("contract"):
        live.d["contract"] = s.get("contract_address")
        live.save()
    print("contract", live.d["contract"], flush=True)
    for c in CS.load():
        live.send("open:" + c["id"], "operator", "open_case", [c["id"], c["question"], CS.LABELS], wait=False)
    for c in CS.load():
        live.await_(live.step("open:" + c["id"]))


def p_bonds(live):
    for c in CS.load():
        st = live.step("open:" + c["id"])
        if not st or not st.get("tx"):
            continue
        sig = live.d["signals"].get(c["id"])
        if sig is None:                              # the buyer reads the verdict's own receipt
            t = live.get_tx(st["tx"])
            live.save_tx(st["tx"], t)
            full = receipt_signals(t)
            sig = {k: full[k] for k in vb.VB_SIGNALS}
            sig["rounds"] = max(1, sig["rounds"])
            live.d["signals"][c["id"]] = sig
            live.d.setdefault("signals_read_at", {})[c["id"]] = now()
            live.save()
        case = None
        if not live.step("issue:" + c["id"]):
            try:
                case = live.read("case:" + c["id"], "get_case", [c["id"]])
            except Exception as e:                   # open_case did not leave a case (no majority)
                print(c["id"], "no case stored:", str(e)[:100], flush=True)
                continue
        if case is not None and (not isinstance(case, dict) or case.get("verdict") == vb.VB_NO_VERDICT):
            print(c["id"], "no verdict stands; no bond", flush=True)
            continue
        q = live.read("quote:" + c["id"], "quote", [PAYOUT, json.dumps(sig, sort_keys=True)])
        live.send("issue:" + c["id"], "buyer", "issue_bond",
                  [c["id"], PAYOUT, json.dumps(sig, sort_keys=True), st["tx"], int(q["premium"])], wait=False)
    for c in CS.load():
        s = live.step("issue:" + c["id"])
        if s:
            live.await_(s)
    bond_of = {c["id"]: (live.value(live.step("issue:" + c["id"])) or {}).get("bond") for c in CS.load()}
    live.d["bond_of"] = bond_of
    live.save()
    for c in CS.load():
        if c["underwrite"] and bond_of.get(c["id"]):
            live.send("uw:" + c["id"], "underwriter", "underwrite", [bond_of[c["id"]]], wait=False)
    first = next(b for b in bond_of.values() if b)
    live.send("probe:buyer-underwrites-own", "buyer", "underwrite", [bond_of["merger-2df4e4d8"] or first],
              expect="cannot underwrite its own", wait=False)
    live.send("probe:settle-before-window", "buyer", "settle", [first], expect="window still open", wait=False)
    cid0 = CS.load()[0]["id"]
    live.send("probe:premium-over-max", "buyer", "issue_bond",
              [cid0, PAYOUT, json.dumps(live.d["signals"][cid0], sort_keys=True), live.step("open:" + cid0)["tx"], 1],
              expect="exceeds max_premium", wait=False)
    for s in live.d["steps"]:
        if s["name"].startswith(("uw:", "probe:")) and not s.get("decided"):
            live.await_(s)


def p_appeal(live):
    for c in CS.load():
        if live.step("open:" + c["id"]):
            live.send("appeal:" + c["id"], "appellant", "appeal", [c["id"]], wait=False)
    for c in CS.load():
        s = live.step("appeal:" + c["id"])
        if s:
            live.await_(s)


def p_settle(live):
    deadlines = []
    for c in CS.load():
        r = next((x for x in live.d["reads"] if x["name"] == "case:" + c["id"]), None)
        if r and isinstance(r["value"], dict):
            deadlines.append(int(r["value"]["deadline"]))
    last = max(deadlines)
    live.d["last_deadline"] = last
    live.save()
    wait = last + MARGIN - time.time()
    if wait > 0:
        print("waiting %d s for the last appeal window to close" % wait, flush=True)
        time.sleep(wait)
    bond_of = live.d["bond_of"]
    for c in CS.load():
        if bond_of.get(c["id"]):
            live.send("settle:" + c["id"], "underwriter", "settle", [bond_of[c["id"]]], wait=False)
    first_c = next(c["id"] for c in CS.load() if bond_of.get(c["id"]))
    live.send("probe:settle-twice", "underwriter", "settle", [bond_of[first_c]], expect="already settled", wait=False)
    live.send("probe:issue-after-window", "buyer", "issue_bond",
              [first_c, PAYOUT, json.dumps(live.d["signals"][first_c], sort_keys=True), live.step("open:" + first_c)["tx"], PAYOUT],
              expect="window closed", wait=False)
    live.send("probe:appeal-after-window", "appellant", "appeal", [CS.load()[1]["id"]], expect="window closed", wait=False)
    for s in live.d["steps"]:
        if s["name"].startswith(("settle:", "probe:")) and not s.get("decided"):
            live.await_(s)
    for c in CS.load():
        live.read("final_case:" + c["id"], "get_case", [c["id"]])
        if bond_of.get(c["id"]):
            live.read("final_bond:" + c["id"], "get_bond", [bond_of[c["id"]]])
    for role in ("buyer", "underwriter"):
        live.read("balance:" + role, "balance_of", [live.d["accounts"][role].lower()])
    live.read("info", "info", [])


def p_fetch(live):
    for s in live.d["steps"]:
        if s.get("tx"):
            live.save_tx(s["tx"], live.get_tx(s["tx"]), deploy=s["method"] == "deploy")
    live.save()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=("open", "bonds", "appeal", "settle", "fetch", "all"))
    a = ap.parse_args()
    live = Live()
    phases = {"open": [p_open], "bonds": [p_bonds], "appeal": [p_appeal], "settle": [p_settle], "fetch": [p_fetch],
              "all": [p_open, p_bonds, p_appeal, p_settle, p_fetch]}[a.phase]
    for p in phases:
        live.d.setdefault("phases", {})[p.__name__] = {"started": now()}
        p(live)
        live.d["phases"][p.__name__]["finished"] = now()
        live.d["updated_at"] = now()
        live.save()


if __name__ == "__main__":
    main()
