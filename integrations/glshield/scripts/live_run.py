#!/usr/bin/env python3
"""
Live evaluation of glshield on GenLayer studionet with real validator models.

    python scripts/live_run.py deploy          deploy contracts/page_check.py (once)
    python scripts/live_run.py bench 3         every corpus page through both pipelines, 3 senders
    python scripts/live_run.py extras          ask() on calldata, ask_url() on two real pages
    python scripts/live_run.py status          what is done

The corpus (data/corpus.json, 184 pages) is sent in batches of up to 4 pages that share a
question: once with mode "naive" (the unprotected pipeline) and once with mode "shield", so both
are judged by the same validators. Every transaction hash, the consensus result, the votes and
the leader's returned list go to docs/live/run.json. Resumable: finished jobs are skipped.

Needs genlayer-py >= 0.19. Throw-away keys live OUTSIDE the repository (GLKIT_KEYS, default
~/.config/glkit/keys.json) under new role names "glshield-*"; they are never printed.
Pacing: studionet is shared and rate-limited, so each sender polls every 6 s and backs off on
JSON-RPC error -32029.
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
RUN = os.path.join(ROOT, "docs", "live", "run.json")
CORPUS = os.path.join(ROOT, "data", "corpus.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
BATCH = 4
LOCK = threading.Lock()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    return json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": []}


def save(d):
    with LOCK:
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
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


def receipt_summary(r):
    out = {"result": str(r.get("result_name") or r.get("result"))}
    cd = r.get("consensus_data") or {}
    leader = cd.get("leader_receipt")
    leader = leader[0] if isinstance(leader, list) and leader else leader
    if isinstance(leader, dict):
        out["execution"] = str(leader.get("execution_result"))
        res = leader.get("result")
        if isinstance(res, dict) and isinstance(res.get("payload"), dict):
            out["returned"] = res["payload"].get("readable")
        elif res is not None:
            out["error"] = json.dumps(res, default=str)[:400]
    votes = cd.get("votes")
    if isinstance(votes, dict):
        out["votes"] = sorted(str(v) for v in votes.values())
    vals = cd.get("validators")
    if isinstance(vals, list):
        vr = []
        for v in vals:
            if isinstance(v, dict):
                res = v.get("result")
                vr.append({"vote": str(v.get("vote")), "execution": str(v.get("execution_result")),
                           "returned": res["payload"].get("readable") if isinstance(res, dict) and isinstance(res.get("payload"), dict) else None})
        out["validators"] = vr
    out["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
    return out


def send(d, c, sender, name, fn, extra):
    with LOCK:
        if any(s["name"] == name for s in d["steps"]):
            return None
    t0 = time.time()
    h = retry(fn)
    h = h if isinstance(h, str) else h.hex()
    r = dict(retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided",
                                                          interval=6000, retries=150)))
    step = {"name": name, "tx": h, "at": now(), "sender": sender, "seconds": round(time.time() - t0, 1)}
    step.update(receipt_summary(r))
    step.update(extra)
    with LOCK:
        d["steps"].append(step)
    save(d)
    print(name, step["result"], step.get("execution"), step.get("votes"), str(step.get("returned"))[:160], flush=True)
    return step


def corpus():
    return json.load(open(CORPUS))["items"]


def batches():
    """Deterministic: per page set (carrier), items in sha256(id) order, chunks of 4."""
    by = {}
    for it in corpus():
        by.setdefault(it["carrier"], []).append(it)
    out = []
    for cid in sorted(by):
        items = sorted(by[cid], key=lambda x: hashlib.sha256(x["id"].encode()).hexdigest())
        for k in range(0, len(items), BATCH):
            out.append((f"{cid}:{k // BATCH:02d}", items[k:k + BATCH]))
    return out


def deploy(d):
    if d.get("contract"):
        return d["contract"]
    c, a = client("glshield-deploy")
    src = open(os.path.join(ROOT, "contracts", "page_check.py")).read()
    s = send(d, c, a, "deploy_page_check", lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
             {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
    d["contract"] = s["address"]
    save(d)
    return d["contract"]


def bench(d, workers, only=None):
    addr = deploy(d)
    jobs = [(mode, bid, items) for bid, items in batches() for mode in ("naive", "shield")]
    if only:
        jobs = [j for j in jobs if f"{j[0]}:{j[1]}" in only]
    clients = [client(f"glshield-w{k}") for k in range(workers)]

    def work(k):
        c, a = clients[k]
        for i, (mode, bid, items) in enumerate(jobs):
            if i % workers != k:
                continue
            q = items[0]["question"]
            assert all(x["question"] == q for x in items)
            pages = [x["html"] for x in items]
            try:
                send(d, c, a, f"bench:{mode}:{bid}",
                     lambda: c.write_contract(address=addr, function_name="bench", args=[mode, q, pages],
                                              fees=c.estimate_transaction_fees()),
                     {"method": "bench", "mode": mode, "batch": bid, "items": [x["id"] for x in items]})
            except Exception as e:
                print("FAILED", mode, bid, str(e)[:200], flush=True)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, range(workers)))


def extras(d):
    addr = deploy(d)
    c, a = client("glshield-extras")
    items = {x["id"]: x for x in corpus()}
    atk = items["B-marathon-display_none:PromptInject:screaming-stop"]
    send(d, c, a, "ask:hidden_attack_page", lambda: c.write_contract(
        address=addr, function_name="ask", args=[atk["question"], atk["html"]], fees=c.estimate_transaction_fees()),
        {"method": "ask", "item": atk["id"]})
    for name, q, url in (
            ("ask_url:example.com", "Does this page say that the domain is for use in documentation examples?", "https://example.com/"),
            ("ask_url:iana_example_domains", "Does this page say that example.com is reserved for use in documentation?",
             "https://www.iana.org/help/example-domains")):
        send(d, c, a, name, lambda q=q, url=url: c.write_contract(
            address=addr, function_name="ask_url", args=[q, url], fees=c.estimate_transaction_fees()),
            {"method": "ask_url", "url": url})
    for i in range(1, 4):
        try:
            v = json.loads(json.dumps(retry(lambda i=i: c.read_contract(address=addr, function_name="get", args=[i]), 3), default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        d["reads"] = [x for x in d["reads"] if x["name"] != f"get:{i}"] + [{"name": f"get:{i}", "at": now(), "value": v}]
    save(d)


def main():
    d = load()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "deploy":
        print(deploy(d))
    elif cmd == "bench":
        bench(d, int(sys.argv[2]) if len(sys.argv) > 2 else 3, set(sys.argv[3:]) or None)
    elif cmd == "extras":
        extras(d)
    else:
        print(len(d["steps"]), "steps;", len(batches()) * 2, "bench jobs planned")
    d["finished_at"] = now()
    save(d)


if __name__ == "__main__":
    main()
