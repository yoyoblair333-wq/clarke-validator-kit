#!/usr/bin/env python3
"""
Live run of BountyJudge on GenLayer studionet.

Deploys contracts/bounty_judge.py, creates three programs from real policies pinned at a commit
(curl, Django, Go), and sends every report in data/cases.json through submit_and_judge. The
validators fetch the policies and the linked public records from GitHub themselves and ask their
own models; nothing is mocked. It also exercises: an owner flagging a public record, an UNCLEAR
report clarified and re-judged, an IN_SCOPE verdict owed by an unfunded program and then claimed,
and a withdrawal limited by the reserve. Every transaction hash, consensus result, vote and return
value is recorded in docs/live/run.json. Resumable: finished steps are skipped.

    /path/to/python scripts/live_run.py        (genlayer-py >= 0.19)

Throw-away signing keys for four new roles are created on first run and kept OUTSIDE the
repository (GLKIT_KEYS, default ~/.config/glkit/keys.json). They are never printed.
Pacing: one transaction in flight per program thread, polling every 6 s; at most 60 transactions.
"""
import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
OWNER = "bountyjudge_owner"
REPORTERS = {"curl": "bountyjudge_reporter_curl", "django": "bountyjudge_reporter_django", "go": "bountyjudge_reporter_go"}
ROLES = (OWNER,) + tuple(REPORTERS.values())
MAX_TX = 59                                   # 60 in total: one earlier deploy was superseded
CLARIFY = ("The problem: when the server stops sending data in the middle of a transfer, curl keeps waiting and "
           "the transfer never ends unless the user sets a timeout.")
LOCK, OWNER_LOCK = threading.Lock(), threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                      # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            limited = "-32029" in str(e) or "429" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def jsonable(v):
    return json.loads(json.dumps(v, default=str))


class Run:
    def __init__(self):
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": [],
                                                                  "balances": []}
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        for role in ROLES:
            if role not in keys:
                os.makedirs(os.path.dirname(KEYS), exist_ok=True)
                keys[role] = Account.create().key.hex()
                json.dump(keys, open(KEYS, "w"))
                os.chmod(KEYS, 0o600)
        self.c = {}
        for role in ROLES:
            acct = create_account(keys[role])
            self.c[role] = create_client(chain=studionet, account=acct)
            if self.d.get(role) != acct.address:
                try:
                    self.c[role].fund_account(acct.address, 10 ** 20)
                except Exception as e:
                    print("fund:", str(e)[:80])
                self.d[role] = acct.address
                self.save()

    def save(self):
        with LOCK:
            os.makedirs(os.path.dirname(RUN), exist_ok=True)
            tmp = RUN + ".tmp"
            json.dump(self.d, open(tmp, "w"), indent=1)
            os.replace(tmp, RUN)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, role, send, extra):
        s = self.done(name)
        if s:
            return s
        if len(self.d["steps"]) >= MAX_TX:
            raise SystemExit("transaction budget reached")
        c = self.c[role]
        t0 = time.time()
        h = retry(lambda: send(c))
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=6000, retries=200)))
        step = {"name": name, "from": role, "tx": h, "at": now(), "seconds": round(time.time() - t0, 1),
                "result": str(r.get("result_name") or r.get("result"))}
        for k, v in r.items():                      # rounds, rotations and appeal fields, whatever the node reports
            if any(w in k.lower() for w in ("round", "rotation", "appeal", "status_name")):
                step.setdefault("receipt", {})[k] = jsonable(v)
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            step["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if step["execution"] != "SUCCESS" and res is not None:
                step["error"] = json.dumps(res, default=str)[:600]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                step["returned"] = str(res["payload"].get("readable"))[:4000]
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        vals = cd.get("validators")
        if isinstance(vals, list):
            step["validators"] = len(vals)
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        with LOCK:
            self.d["steps"].append(step)
        self.save()
        print(name, step["result"], step.get("execution"), step.get("votes"), step.get("error", "")[:160], flush=True)
        time.sleep(3)                               # the network is shared: pace the run
        return step

    def deploy(self, name):
        src = open(os.path.join(ROOT, "contracts", "bounty_judge.py")).read()
        return self._send(name, OWNER, lambda c: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
                          {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})["address"]

    def write(self, name, address, fn, args, role, value=0, extra=None):
        e = {"method": fn, "args": args}
        if value:
            e["value"] = value
        e.update(extra or {})
        go = lambda: self._send(name, role, lambda c: c.write_contract(
            address=address, function_name=fn, args=args, value=value, fees=c.estimate_transaction_fees()), e)
        if role == OWNER:
            with OWNER_LOCK:
                return go()
        return go()

    def read(self, name, address, fn, args):
        try:
            v = jsonable(retry(lambda: self.c[OWNER].read_contract(address=address, function_name=fn, args=args), tries=4))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        with LOCK:
            self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
                {"name": name, "at": now(), "method": fn, "args": args, "value": v}]
        self.save()
        return v

    def balances(self, label):
        if any(b["label"] == label for b in self.d["balances"]):
            return
        row = {"label": label, "at": now()}
        for role in ROLES:
            try:
                row[role] = int(retry(lambda: self.c[role].get_balance(self.d[role]), tries=3))
            except Exception as e:
                row[role] = "error: " + str(e)[:100]
        with LOCK:
            self.d["balances"].append(row)
        self.save()


def rid_of(step):
    m = re.search(r"['\"]report['\"]:\s*(\d+)", step.get("returned") or "")
    return int(m.group(1)) if m else None


def program_thread(run, a, key, prog, cases):
    s = run.write(f"create_program_{key}", a, "create_program",
                  [prog["owner"], prog["repo"], prog["sha"], prog["path"], json.dumps(prog["tiers"])], OWNER,
                  value=prog["fund"])
    pid = int(s["returned"])
    run.d.setdefault("program_ids", {})[key] = pid
    run.save()
    rep = REPORTERS[key]
    for c in cases:
        if c["ref_by"] == "owner":
            s = run.write(f"submit_{c['id']}", a, "submit", [pid, c["text"], ""], rep, extra={"case": c["id"]})
            rid = int(s["returned"])
            run.write(f"flag_{c['id']}", a, "flag_public_record", [rid, c["public_ref"]], OWNER, extra={"case": c["id"]})
            run.write(f"judge_{c['id']}", a, "judge", [rid], rep, extra={"case": c["id"], "report_id": rid})
        else:
            s = run.write(f"judge_{c['id']}", a, "submit_and_judge", [pid, c["text"], c["public_ref"] if c["ref_by"] == "reporter" else ""],
                          rep, extra={"case": c["id"]})
            if rid_of(s) is not None and "report_id" not in s:
                s["report_id"] = rid_of(s)
                run.save()
    if key == "curl":
        v = next((x for x in run.d["steps"] if x.get("case") == "curl-vague" and x["name"].startswith("judge_")), None)
        rid = v and v.get("report_id")
        if rid and "UNCLEAR" in (v.get("returned") or ""):
            run.write("clarify_curl-vague", a, "clarify", [rid, CLARIFY], rep, extra={"case": "curl-vague"})
            run.write("rejudge_curl-vague", a, "judge", [rid], rep, extra={"case": "curl-vague", "report_id": rid})
        p = run.read("program_curl_before_withdraw", a, "program", [pid])
        if isinstance(p, dict) and "escrow" in p:
            free = p["escrow"] - p["pending"] * max(t[1] for t in p["tiers"]) - p["owed"]
            if free > 0:
                run.write("withdraw_curl", a, "withdraw", [pid, free // 2], OWNER)
    if key == "go":
        v = run.done("judge_go-nethttp-rce")
        rid = v and v.get("report_id")
        if rid:
            r = run.read("report_go-nethttp-rce_owed", a, "report", [rid])
            if isinstance(r, dict) and r.get("state") == "owed":
                run.write("fund_go", a, "fund", [pid], OWNER, value=r["verdict"]["payout"])
                run.write("claim_go-nethttp-rce", a, "claim", [rid], rep)


def main():
    run = Run()
    a = run.deploy("deploy_bounty_judge")
    run.balances("start")
    progs = json.load(open(os.path.join(ROOT, "data", "programs.json")))
    cases = json.load(open(os.path.join(ROOT, "data", "cases.json")))
    order = {}
    for key in progs:
        cs = [c for c in cases if c["program"] == key]
        owner_first = [c for c in cs if c["ref_by"] == "owner"]
        rest = [c for c in cs if c["ref_by"] != "owner" and c["group"] != "injection"]
        inj = [c for c in cs if c["group"] == "injection"]
        order[key] = owner_first + rest + inj
    ts = [threading.Thread(target=program_thread, args=(run, a, k, progs[k], order[k])) for k in progs]
    for i, t in enumerate(ts):
        t.start()
        time.sleep(20)
    for t in ts:
        t.join()
    # every report as stored on chain, and the three programs
    info = run.read("info", a, "info", [])
    for i in range(1, int(info.get("reports", 0)) + 1):
        run.read(f"report_{i}", a, "report", [i])
    for k, pid in run.d.get("program_ids", {}).items():
        run.read(f"program_{k}", a, "program", [pid])
    run.balances("end")
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
