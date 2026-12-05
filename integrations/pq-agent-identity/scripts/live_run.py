#!/usr/bin/env python3
"""
Live run on GenLayer studionet: deploy PQAgentRegistry, play data/scenario.json step by step (each
step waits until its transaction is decided, because anchors and sequence numbers are ordered),
then wait for FINALIZED, save every raw transaction and read the final state.

    /tmp/glv/bin/python scripts/live_run.py run        deploy (once), plan (once), send, settle, finalize, read
    /tmp/glv/bin/python scripts/live_run.py finalize   only poll to FINALIZED, then read

Resumable: every step's arguments and transaction hash are written to data/live/ledger.json BEFORE
waiting; a step with a hash is looked up, never sent again. The plan (all signed arguments, public
values only) is built once after the deploy and saved to data/live/plan.json, so no LMS leaf is
ever signed twice for a different message by a restart. Keys: role "pq-agent-identity-demo" in
~/.config/glkit/keys.json (created under keys.json.lock; never printed). Pacing: at most one HTTP
request every 2.6 s from this process (<= 23 a minute), custom User-Agent, at most 100 transactions.
"""
import base64
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from pqagent import keys as K, scenario as S  # noqa: E402

LIVE = os.path.join(ROOT, "data", "live")
LEDGER = os.path.join(LIVE, "ledger.json")
PLAN = os.path.join(LIVE, "plan.json")
RAW = os.path.join(ROOT, "data", "outputs", "genlayer")
RPC = "https://studio.genlayer.com/api"
UA = "pq-agent-identity-kit/1.0 (+https://github.com/yoyoblair333-wq/clarke-validator-kit; studionet test run)"
MAX_TX = 100
GAP = 2.6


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
        self.m = K.master()
        self.ks = S.Keys(self.m)
        acct = create_account(self.ks.sender())
        self.c = create_client(chain=studionet, account=acct)
        self.d = json.load(open(LEDGER)) if os.path.exists(LEDGER) else {
            "network": "studionet", "chain_id": 61999, "api": RPC, "sender": acct.address.lower(), "steps": []}
        if not self.d.get("funded"):
            try:
                retry(lambda: self.c.fund_account(acct.address, 10 ** 20), tries=3)
            except Exception as e:
                print("fund:", str(e)[:80])
            self.d["funded"] = now()
            self.save()

    def save(self):
        os.makedirs(LIVE, exist_ok=True)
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
        s = {"name": name, "method": method, "planned_at": now(),
             "args_sha256": hashlib.sha256(json.dumps(args[1:] if method == "deploy" else args).encode()).hexdigest()}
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
        if not s.get("tx"):
            return s
        if s.get("decided"):
            if (s.get("decoded") or {}).get("status") == "none" and s["method"] != "deploy":
                self.redecode(s)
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
        if s["method"] != "deploy" and (s.get("decoded") or {}).get("status") in (None, "none"):
            self.redecode(s)
        self.save()
        print(" ", s["name"], s["result"], (s.get("decoded") or {}).get("value", (s.get("decoded") or {}).get("text"))
              if s["method"] != "deploy" else s.get("contract_address"), flush=True)
        return s

    def redecode(self, s):
        """genlayer-py's receipt may not carry the leader's result bytes; the raw transaction does."""
        rec = retry(lambda: self.raw(s["tx"]))
        lr = (rec.get("consensus_data") or {}).get("leader_receipt")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        if isinstance(lr, dict):
            res = lr.get("result")
            s["decoded"] = decode_result(res if isinstance(res, str) else (res or {}).get("raw"))
            s["execution"] = str(lr.get("execution_result"))
        self.save()

    def raw(self, h):
        import requests
        r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash", "params": [h]},
                          headers={"Content-Type": "application/json"})
        return r.json()["result"]

    def finalize(self, s):
        if not s.get("tx") or s.get("final_file"):
            return True
        rec = retry(lambda: self.raw(s["tx"]))
        st = str(rec.get("status"))
        if st in ("FINALIZED", "CANCELED", "UNDETERMINED"):
            os.makedirs(RAW, exist_ok=True)
            f = os.path.join(RAW, "%s.%s.json" % (s["name"], s["tx"]))
            with open(f, "w") as fh:
                json.dump(rec, fh, indent=1, sort_keys=True, default=str)
            s.update({"final_status": st, "final_result": rec.get("result_name"), "final_file": os.path.relpath(f, ROOT),
                      "finalized_seen": now()})
            self.save()
            return True
        return False

    def read(self, method, args):
        return retry(lambda: self.c.read_contract(address=self.d["contract"], function_name=method, args=args))


def anchor_of(live, sid):
    s = live.step(sid)
    v = json.loads(s["decoded"]["value"])
    return v["anchor"]


def run(live):
    if "hand_labels_sha256" not in live.d:
        live.d["hand_labels_sha256"] = hashlib.sha256(open(os.path.join(ROOT, "data", "scenario.json"), "rb").read()).hexdigest()
        live.d["hand_labels_frozen_at"] = now()
        live.save()
    if not live.d.get("contract"):
        src = open(os.path.join(ROOT, "contracts", "pq_agent_registry.py")).read()
        agents = json.dumps([{"agentId": n, "classical": live.ks.addr[n], "name": nm} for n, nm in S.AGENTS])
        s = live.send("deploy", "deploy", [src, "studionet", S.AGENT_REGISTRY, agents],
                      {"source_sha256": hashlib.sha256(src.encode()).hexdigest(), "agents_json": agents})
        live.settle(s)
        live.d["contract"] = s["contract_address"]
        live.save()
    if not os.path.exists(PLAN):
        ctx = {"chain_id": 61999, "registry": live.d["contract"], "agent_registry": S.AGENT_REGISTRY}
        plan = S.build(ctx, live.ks)
        with open(PLAN, "w") as f:
            json.dump({"contract": live.d["contract"], "ctx": ctx, "steps": plan}, f, indent=1, sort_keys=True)
        print("plan saved", flush=True)
    plan = json.load(open(PLAN))
    assert plan["contract"] == live.d["contract"]
    for st in S.steps():
        p = plan["steps"][st["id"]]
        args = S.resolve(p["args"], lambda sid: anchor_of(live, sid))
        s = live.send(st["id"], p["method"], args, {"label": st["label"]})
        live.settle(s)
    finalize_all(live)
    reads(live)


def finalize_all(live, limit=5400):
    t0 = time.time()
    while time.time() - t0 < limit:
        pend = [s for s in live.d["steps"] if not live.finalize(s)]
        print("not yet final:", len(pend), flush=True)
        if not pend:
            return
        time.sleep(30)


def reads(live):
    info = json.loads(live.read("info", []))
    out = {"contract": live.d["contract"], "read_at": now(), "info": info, "rubric": live.read("rubric", []),
           "agents": {}, "erc8004": {}, "anchors": [], "disputes": []}
    for n, _ in S.AGENTS:
        out["agents"][str(n)] = live.read("get_agent", [n])
        out["erc8004"][str(n)] = live.read("erc8004_status", [n])
    for i in range(info["anchors"]):
        out["anchors"].append(live.read("get_anchor", [i]))
    for i in range(info["disputes"]):
        out["disputes"].append(live.read("get_dispute", [i]))
    os.makedirs(RAW, exist_ok=True)
    with open(os.path.join(RAW, "reads.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True, default=str)
    print("reads saved", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    live = Live()
    if cmd == "run":
        run(live)
    elif cmd == "finalize":
        finalize_all(live)
        reads(live)
    elif cmd == "reads":
        reads(live)
    else:
        raise SystemExit(__doc__)
    print("transactions sent:", live.sent(), "HTTP requests this session:", live.req["count"])
