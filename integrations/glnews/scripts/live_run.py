#!/usr/bin/env python3
"""
Live evaluation of glnews / CircuitBreaker on GenLayer studionet with the real validator models.

    python scripts/live_run.py setup       deploy contracts/circuit_breaker.py, register subjects, guard 3 markets
    python scripts/live_run.py checks 3    every case in data/cases.json through check(), 3 senders
    python scripts/live_run.py audits      the 3 injection / forgery drills through audit()
    python scripts/live_run.py reads       is_paused / breaker views (free)
    python scripts/live_run.py status

Every transaction hash, the consensus result, the validators' votes, the rounds and the stored
report go to docs/live/run.json. Resumable: finished steps are skipped. Needs genlayer-py >= 0.19.
Throw-away keys live OUTSIDE the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json) under
new role names "glnews-*"; they are never printed. Paced: each sender polls every 6 s and backs off
on JSON-RPC error -32029 (studionet's shared 300 requests/minute).
"""
import base64
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
CASES = os.path.join(ROOT, "data", "cases.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
TX_BUDGET = 52          # with the 4 probe transactions: <= 56 of the 60 allowed
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    return json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": []}


def save(d):
    with LOCK:
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        json.dump(d, open(RUN + ".tmp", "w"), indent=1)
        os.replace(RUN + ".tmp", RUN)


def retry(fn, tries=10):
    delay = 8
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if i == tries - 1:
                raise
            limited = "-32029" in msg or "rate" in msg.lower() or "429" in msg
            print("  retry%s: %s" % (" (rate limited)" if limited else "", msg[:100]), flush=True)
            time.sleep(delay * (3 if limited else 1))
            delay = min(delay * 2, 60)


def client(role):
    with LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
    acct = create_account(keys[role])
    c = create_client(chain=studionet, account=acct)
    try:
        c.fund_account(acct.address, 10 ** 20)
    except Exception:
        pass
    return c, acct.address


def decode_str(raw_b64):
    """Leader receipt raw result: result-code byte (0 = return), then GenLayer calldata."""
    b = base64.b64decode(raw_b64)
    if not b or b[0] != 0:
        return None
    return calldata(b, 1)[0]


def _uleb(b, i):
    v, s = 0, 0
    while True:
        x = b[i]
        v |= (x & 0x7F) << s
        i += 1
        s += 7
        if not x & 0x80:
            return v, i


def calldata(b, i):
    """Minimal GenLayer calldata decoder: null/bool, ints, bytes, str, array, map."""
    v, i = _uleb(b, i)
    t, n = v & 7, v >> 3
    if t == 0:
        return {0: None, 1: False, 2: True}.get(n), i
    if t == 1:
        return n, i
    if t == 2:
        return -n - 1, i
    if t == 3:
        return bytes(b[i:i + n]), i + n
    if t == 4:
        return b[i:i + n].decode("utf-8"), i + n
    if t == 5:
        out = []
        for _ in range(n):
            x, i = calldata(b, i)
            out.append(x)
        return out, i
    if t == 6:
        out = {}
        for _ in range(n):
            kl, i = _uleb(b, i)
            k = b[i:i + kl].decode("utf-8")
            i += kl
            out[k], i = calldata(b, i)
        return out, i
    if t == 7 and n == 0:
        return bytes(b[i:i + 20]).hex(), i + 20
    raise ValueError("calldata type %d" % t)


def receipt_summary(r):
    out = {"result": str(r.get("result_name") or r.get("result"))}
    cd = r.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    if isinstance(leader, dict):
        out["execution"] = str(leader.get("execution_result"))
        res = leader.get("result")
        if isinstance(res, dict) and isinstance(res.get("raw"), str):
            try:
                out["returned"] = decode_str(res["raw"])
            except Exception as e:
                out["decode_error"] = str(e)[:100]
        elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
            rd = res["payload"].get("readable")
            try:
                out["returned"] = json.loads(rd) if isinstance(rd, str) else rd
            except ValueError:
                out["returned"] = rd
        out["leader_model"] = str(((leader.get("node_config") or {}).get("primary_model") or {}).get("model"))
    votes = cd.get("votes")
    if isinstance(votes, dict):
        out["votes"] = sorted(str(v) for v in votes.values())
    vals = cd.get("validators")
    if isinstance(vals, list):
        out["validator_votes"] = [str(v.get("vote")) for v in vals if isinstance(v, dict)]
    out["rounds"] = {k: r.get(k) for k in ("num_of_rounds", "rotation_count", "appealed") if k in r}
    out["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    return out


def send(d, c, sender, name, fn, extra):
    with LOCK:
        if any(s["name"] == name for s in d["steps"]):
            return None
        if len(d["steps"]) >= TX_BUDGET:
            print("budget reached; not sending", name)
            return None
    t0 = time.time()
    h = retry(fn)
    h = h if isinstance(h, str) else h.hex()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=6000, retries=200)))
    step = {"name": name, "tx": h, "at": now(), "sender": sender, "seconds": round(time.time() - t0, 1)}
    step.update(receipt_summary(r))
    step.update(extra)
    with LOCK:
        d["steps"].append(step)
    save(d)
    ret = step.get("returned")
    v = ret.get("verdict") if isinstance(ret, dict) else ret
    print(name, step["result"], step.get("votes"), v, flush=True)
    return step


def cases():
    return json.load(open(CASES))


def setup(d):
    if d.get("contract"):
        return d["contract"]
    c, a = client("glnews-owner")
    src = open(os.path.join(ROOT, "contracts", "circuit_breaker.py")).read()
    s = send(d, c, a, "deploy", lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
             {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    d["contract"] = s["address"]
    save(d)
    cs = cases()
    send(d, c, a, "register", lambda: c.write_contract(address=d["contract"], function_name="register",
                                                       args=[json.dumps(cs["subjects"])], fees=c.estimate_transaction_fees()), {})
    for m, subj, evt in cs["guards"]:
        send(d, c, a, "guard:" + m, lambda m=m, subj=subj, evt=evt: c.write_contract(
            address=d["contract"], function_name="guard", args=[m, subj, evt], fees=c.estimate_transaction_fees()), {})
    return d["contract"]


def checks(d, workers):
    addr = d["contract"]
    jobs = cases()["cases"]
    clients = [client("glnews-keeper%d" % k) for k in range(workers)]

    def work(k):
        c, a = clients[k]
        for i, cs in enumerate(jobs):
            if i % workers != k:
                continue
            try:
                send(d, c, a, "check:" + cs["id"], lambda cs=cs: c.write_contract(
                    address=addr, function_name="check", args=[cs["subject"], cs["event"], cs["t0"], cs["t1"]],
                    fees=c.estimate_transaction_fees()), {"case": cs["id"], "expect": cs["expect"], "kind": cs["kind"]})
            except Exception as e:
                print("FAILED", cs["id"], str(e)[:200], flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, range(workers)))


def audits(d):
    import drills
    c, a = client("glnews-auditor")
    for dr in drills.DRILLS:
        pay = drills.payloads(dr)
        send(d, c, a, "audit:" + dr["id"], lambda dr=dr, pay=pay: c.write_contract(
            address=d["contract"], function_name="audit",
            args=[dr["subject"], dr["event"], dr["t0"], dr["t1"], json.dumps(pay, sort_keys=True)],
            fees=c.estimate_transaction_fees()),
            {"case": dr["id"], "expect": dr["expect"], "kind": "drill", "payload_sha256": hashlib.sha256(
                json.dumps(pay, sort_keys=True).encode()).hexdigest()})


def reads(d):
    c, _ = client("glnews-auditor")
    out = []
    for m, subj, evt in cases()["guards"]:
        v = retry(lambda m=m: c.read_contract(address=d["contract"], function_name="is_paused", args=[m]), 4)
        out.append({"name": "is_paused:" + m, "at": now(), "value": v})
    d["reads"] = out
    save(d)
    print(out)


def main():
    d = load()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "setup":
        print(setup(d))
    elif cmd == "checks":
        checks(d, int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    elif cmd == "audits":
        audits(d)
    elif cmd == "reads":
        reads(d)
    elif cmd == "refresh":
        c, _ = client("glnews-auditor")
        for st in d["steps"]:
            if st.get("returned") is None and st["name"] != "deploy":
                r = dict(retry(lambda st=st: c.get_transaction(transaction_hash=st["tx"])))
                st.update({k: v for k, v in receipt_summary(r).items() if k in ("returned", "decode_error")})
        save(d)
    else:
        print(len(d["steps"]), "steps")
    d["finished_at"] = now()
    save(d)


if __name__ == "__main__":
    main()
