#!/usr/bin/env python3
"""
Live evaluation of glevidence on GenLayer studionet (real validators fetching real pages).

    python scripts/live_run.py deploy      deploy contracts/evidence_court.py (once)
    python scripts/live_run.py judge       the verdict for the appeal-replay demo (Open-Meteo, London)
    python scripts/live_run.py bench 3     9 endpoints x 3 policies, `capture`, 3 senders
    python scripts/live_run.py appeal      after the page has changed: archive the verdict's snapshot
                                           from the chain, recheck the live page, appeal with the
                                           archived snapshot, appeal with a tampered copy
    python scripts/live_run.py status

Plan: at most 50 transactions (1 deploy, 1 judge, 27 capture, 1 recheck, 2 appeals, retries).
Every transaction hash, consensus result, vote list and the leader's returned evidence record (the
snapshot itself is left out here; tools/archive.py takes it from the chain) go to docs/live/run.json.
Resumable: finished steps are skipped.

Needs genlayer-py >= 0.19. Throw-away keys live OUTSIDE the repository (GLKIT_KEYS, default
~/.config/glkit/keys.json) under new role names "glevidence-*"; they are never printed.
Pacing: studionet is shared (300 requests a minute), so each sender polls every 6 s and backs off
on JSON-RPC error -32029 or HTTP 429.
"""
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
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import archive  # noqa: E402

RUN = os.path.join(ROOT, "docs", "live", "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
TX_BUDGET = 50
LOCK = threading.Lock()

DROP = {"profile": "json", "drop": ["generationtime_ms"]}
METEO = "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true"
QUESTION = "Does this weather report say the current temperature is above 0 degrees Celsius?"

# (name, kind, url): static = settled content addressed by id or version; volatile = changes by design
ENDPOINTS = [
    ("raw.githubusercontent.com", "static", "https://raw.githubusercontent.com/genlayerlabs/genvm/main/README.md"),
    ("api.osv.dev", "static", "https://api.osv.dev/v1/vulns/GHSA-jfh8-c2jp-5v3q"),
    ("earthquake.usgs.gov", "static", "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&eventid=us7000pn9s"),
    ("arxiv.org", "static", "https://arxiv.org/abs/1706.03762"),
    ("docs.genlayer.com", "static", "https://docs.genlayer.com/"),
    ("github.com", "volatile", "https://github.com/genlayerlabs"),
    ("cloudflare.com", "volatile", "https://cloudflare.com/cdn-cgi/trace"),
    ("api.open-meteo.com", "volatile", METEO),
    ("eth.blockscout.com", "volatile", "https://eth.blockscout.com/api/v2/main-page/blocks"),
]
POLICIES = [("raw", "raw", "exact"), ("canonical", "auto", "exact"), ("canonical+digits", "auto", "digits")]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    return json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": []}


def save(d):
    """Merge with what is on disk first, so two commands running at once never drop each other's steps."""
    with LOCK:
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        if os.path.exists(RUN):
            disk = json.load(open(RUN))
            mine = {s["name"] for s in d["steps"]}
            d["steps"].extend(s for s in disk.get("steps", []) if s["name"] not in mine)
            for k, v in disk.items():
                d.setdefault(k, v)
        tmp = RUN + ".tmp"
        json.dump(d, open(tmp, "w"), indent=1)
        os.replace(tmp, RUN)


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
    except Exception as e:
        print("fund:", str(e)[:80])
    return c, acct.address


def strip_snapshot(returned):
    """The returned record without the snapshot text (that is archived separately, from the chain)."""
    try:
        r = json.loads(returned) if isinstance(returned, str) else returned
    except ValueError:
        return returned
    if isinstance(r, dict):
        r = dict(r)
        for k in ("snapshot", "snapshot_b64"):
            if r.get(k) is not None:
                r[k + "_chars"] = len(r[k])
            r.pop(k, None)
    return r


FINAL = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")


def wait(c, h, limit=1800):
    """Poll every 6 s until the transaction is decided (own loop: visible, bounded, rate-limit aware)."""
    import requests
    t0 = time.time()
    while True:
        time.sleep(6)
        try:
            j = requests.post("https://studio.genlayer.com/api", json={"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionByHash",
                                                                     "params": [h]}, timeout=60).json()
            if "error" in j:
                raise RuntimeError(str(j["error"])[:120])
            st = str((j.get("result") or {}).get("status"))
        except Exception as e:
            print("  poll:", str(e)[:80], flush=True)
            time.sleep(20 if "429" in str(e) or "-32029" in str(e) else 4)
            continue
        if st in FINAL or time.time() - t0 > limit:
            r = dict(retry(lambda: c.get_transaction(transaction_hash=h)))
            r["status_seen"] = st
            return r


def adopt(d, c, addr):
    """Record capture transactions that were decided but not logged (a sender stopped while waiting)."""
    import requests
    txs = requests.post("https://studio.genlayer.com/api", json={"jsonrpc": "2.0", "id": 1, "method": "sim_getTransactionsForAddress",
                                                              "params": [addr]}, timeout=60).json()["result"]
    known = {s["tx"] for s in d["steps"]}
    for t in txs:
        if t["hash"] in known:
            continue
        r = dict(c.get_transaction(transaction_hash=t["hash"]))
        s = archive.summary(r)
        ret = s.get("returned")
        try:
            ev = json.loads(ret)["evidence"]
        except Exception:
            continue
        pol = {("raw", "exact"): "raw", ("auto", "exact"): "canonical", ("auto", "digits"): "canonical+digits"}.get(
            (ev["profile"]["profile"], ev["level"]))
        e = next((e for e in ENDPOINTS if e[2] == ev["url"]), None)
        if not pol or not e:
            continue
        step = {"name": f"capture:{pol}:{e[0]}", "tx": t["hash"], "at": str(t.get("created_at"))[:19] + "Z",
                "sender": "adopted", "seconds": None}
        s["returned"] = strip_snapshot(ret)
        step.update(s)
        step.update({"method": "capture", "host": e[0], "kind": e[1], "policy": pol, "profile": ev["profile"]["profile"],
                     "level": ev["level"], "url": e[2], "note": "logged after the run from the decided transaction"})
        if not any(x["name"] == step["name"] for x in d["steps"]):
            d["steps"].append(step)
            print("adopted", step["name"], step["result"], step.get("votes"), flush=True)
    save(d)


def send(d, c, sender, name, fn, extra):
    with LOCK:
        if any(s["name"] == name for s in d["steps"]):
            return next(s for s in d["steps"] if s["name"] == name)
        if sum(1 for s in d["steps"] if s.get("tx")) >= TX_BUDGET:
            raise SystemExit("transaction budget reached")
    t0 = time.time()
    h = retry(fn)
    h = h if isinstance(h, str) else h.hex()
    r = wait(c, h)
    step = {"name": name, "tx": h, "at": now(), "sender": sender, "seconds": round(time.time() - t0, 1)}
    s = archive.summary(r)
    s["returned"] = strip_snapshot(s.get("returned"))
    step.update(s)
    step.update(extra)
    with LOCK:
        d["steps"].append(step)
    save(d)
    print(name, step["result"], step.get("execution"), step.get("votes"), str(step.get("returned"))[:140], flush=True)
    return step


def deploy(d):
    if d.get("contract"):
        return d["contract"]
    c, a = client("glevidence-deploy")
    src = open(os.path.join(ROOT, "contracts", "evidence_court.py")).read()
    s = send(d, c, a, "deploy", lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
             {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    d["contract"] = s["address"]
    save(d)
    return d["contract"]


def judge(d):
    addr = deploy(d)
    c, a = client("glevidence-court")
    send(d, c, a, "judge:open-meteo", lambda: c.write_contract(
        address=addr, function_name="judge", args=[QUESTION, METEO, "GET", json.dumps(DROP), "exact"],
        fees=c.estimate_transaction_fees(), consensus_max_rotations=1),
         {"method": "judge", "url": METEO, "profile": DROP, "level": "exact"})


def bench(d, workers):
    addr = deploy(d)
    jobs = [(e, p) for p in POLICIES for e in ENDPOINTS]
    clients = [client(f"glevidence-w{k}") for k in range(workers)]

    def work(k):
        c, a = clients[k]
        for i, ((host, kind, url), (pname, prof, level)) in enumerate(jobs):
            if i % workers != k:
                continue
            try:
                send(d, c, a, f"capture:{pname}:{host}", lambda url=url, prof=prof, level=level: c.write_contract(
                    address=addr, function_name="capture", args=[url, "GET", prof, level],
                    fees=c.estimate_transaction_fees(), consensus_max_rotations=1),
                     {"method": "capture", "host": host, "kind": kind, "policy": pname, "profile": prof,
                      "level": level, "url": url})
            except SystemExit:
                raise
            except Exception as e:
                print("FAILED", host, pname, str(e)[:200], flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, range(workers)))


def appeal(d):
    addr = deploy(d)
    c, a = client("glevidence-court")
    j = next(s for s in d["steps"] if s["name"] == "judge:open-meteo")
    vid = j["returned"]["id"]
    # 1. archive the snapshot from the chain (not from a new fetch), checked against contract storage
    man = archive.archive_tx(j["tx"], addr, os.path.join(ROOT, "evidence"), client=c)
    d["archive"] = man
    save(d)
    snap = open(os.path.join(ROOT, "evidence", man["file"]), encoding="utf-8").read()
    # 2. the live page now
    send(d, c, a, "recheck:open-meteo", lambda: c.write_contract(
        address=addr, function_name="recheck", args=[vid], fees=c.estimate_transaction_fees(),
        consensus_max_rotations=1), {"method": "recheck", "of": vid})
    # 3. a new jury on the archived evidence
    send(d, c, a, "appeal:archived", lambda: c.write_contract(
        address=addr, function_name="appeal", args=[vid, snap], fees=c.estimate_transaction_fees(),
        consensus_max_rotations=1), {"method": "appeal", "of": vid, "snapshot_sha256": hashlib.sha256(snap.encode()).hexdigest()})
    # 4. the same appeal with one digit of the evidence changed
    k = next(i for i, ch in enumerate(snap) if ch.isdigit() and i > snap.find("temperature"))
    bad = snap[:k] + str((int(snap[k]) + 1) % 10) + snap[k + 1:]
    send(d, c, a, "appeal:tampered", lambda: c.write_contract(
        address=addr, function_name="appeal", args=[vid, bad], fees=c.estimate_transaction_fees(),
        consensus_max_rotations=1), {"method": "appeal", "of": vid, "snapshot_sha256": hashlib.sha256(bad.encode()).hexdigest(),
                                     "tamper": f"digit at character {k} changed"})
    reads = {}
    for i in (vid,) + tuple(s["returned"]["id"] for s in d["steps"] if s["name"] in ("recheck:open-meteo", "appeal:archived", "appeal:tampered")):
        reads[str(i)] = retry(lambda i=i: c.read_contract(address=addr, function_name="get", args=[i]), 4)
    d["reads"] = json.loads(json.dumps(reads, default=str))
    save(d)


def main():
    d = load()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "deploy":
        print(deploy(d))
    elif cmd == "judge":
        judge(d)
    elif cmd == "bench":
        bench(d, int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    elif cmd == "adopt":
        adopt(d, client("glevidence-court")[0], deploy(d))
    elif cmd == "appeal":
        appeal(d)
    else:
        print(sum(1 for s in d["steps"] if s.get("tx")), "transactions")
        return
    d["finished_at"] = now()
    save(d)


if __name__ == "__main__":
    main()
