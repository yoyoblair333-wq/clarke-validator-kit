"""Studionet I/O: read-only refresh of receipts, and the optional hourly heartbeat.

    python -m glweather refresh [--address 0x.. ...] [--top 10] [--gap 2.5] [--max-calls 40]
        One sim_getTransactionsForAddress call per contract address (each returns full transactions with every
        consensus round) plus one sim_getAllValidators call. Appends new transactions to
        data/studionet/receipts.jsonl (decoded seats) and data/studionet/raw-<UTC>.jsonl.gz (raw), never
        re-writing what is there. Default addresses: the --top most-used contracts in the atlas plus the
        heartbeat contract if one was deployed.

    python -m glweather heartbeat [--beats 1] [--every 3600] [--max-tx 24]
        Deploys data/studionet/heartbeat.json's contract on first use, then sends beats (needs genlayer-py).
        Hard cap: 24 transactions in total across all runs, deploy included.

Etiquette: every HTTP request is spaced >= `gap` seconds, a custom User-Agent is sent, and caps are enforced.
The throw-away key lives in ~/.config/glkit/keys.json under role "glweather", is written only under an
exclusive lock on keys.json.lock, and is never printed or logged.
"""
import collections
import datetime as dt
import gzip
import json
import os
import time
import urllib.request

from . import ingest as I

RPC = "https://studio.genlayer.com/api"
UA = "glkit-glweather/0.1 (research; clarke-validator-kit)"
ST = os.path.join(I.DATA, "studionet")
RECEIPTS = os.path.join(ST, "receipts.jsonl")
VALIDATORS = os.path.join(ST, "validators.json")
FETCH_LOG = os.path.join(ST, "fetch_log.jsonl")
HEARTBEAT = os.path.join(ST, "heartbeat.json")
CONTRACT = os.path.join(os.path.dirname(I.DATA), "contracts", "glweather_heartbeat.py")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "glweather"
TX_CAP = 24
DROP_RAW = ("contract_snapshot",)   # the contract's full storage snapshot: large, and not a receipt field


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Rpc:
    def __init__(self, url=RPC, gap=2.5, max_calls=40):
        self.url, self.gap, self.max_calls, self.calls, self.last = url, gap, max_calls, 0, 0.0

    def call(self, method, params):
        if self.calls >= self.max_calls:
            raise SystemExit("request cap %d reached" % self.max_calls)
        d = self.last + self.gap - time.time()
        if d > 0:
            time.sleep(d)
        self.last = time.time()
        self.calls += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self.calls, "method": method, "params": params}).encode()
        req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=90) as r:
            out = json.loads(r.read())
        if "error" in out:
            raise RuntimeError("%s: %s" % (method, out["error"]))
        return out["result"]


def registry_from(vals):
    return {v["address"].lower(): {"family": I.family_of(v.get("model")), "gateway": v.get("provider") or ""} for v in vals}


def default_addresses(top=10):
    tx = I.read_csv_gz(os.path.join(I.ATLAS, "atlas_tx.csv.gz"))
    c = collections.Counter(t["contract"] for t in tx if t["contract"])
    addrs = [a for a, _ in c.most_common(top)]
    if os.path.exists(HEARTBEAT):
        hb = json.load(open(HEARTBEAT))
        if hb.get("contract"):
            addrs.append(hb["contract"])
    return addrs


def known_hashes():
    if not os.path.exists(RECEIPTS):
        return set()
    return {json.loads(l)["hash"] for l in open(RECEIPTS) if l.strip()}


def refresh(addresses=None, top=10, gap=2.5, max_calls=40):
    os.makedirs(ST, exist_ok=True)
    rpc = Rpc(gap=gap, max_calls=max_calls)
    vals = rpc.call("sim_getAllValidators", [])
    json.dump({"fetched_at": now(), "validators": [{k: v.get(k) for k in ("address", "provider", "model", "stake")} for v in vals]},
              open(VALIDATORS, "w"), indent=1)
    reg = registry_from(vals)
    seen = known_hashes()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    raw_path = os.path.join(ST, "raw-%s.jsonl.gz" % stamp)
    new = 0
    log = []
    with gzip.open(raw_path, "wt") as raw, open(RECEIPTS, "a") as rec:
        for a in addresses or default_addresses(top):
            entry = {"at": now(), "address": a}
            try:
                txs = rpc.call("sim_getTransactionsForAddress", [a])
            except Exception as e:
                entry["error"] = str(e)[:200]
                log.append(entry)
                continue
            entry["returned"] = len(txs)
            k = 0
            for t in txs:
                h = t.get("hash")
                if not h or h in seen or t.get("status") not in ("FINALIZED", "ACCEPTED", "UNDETERMINED", "CANCELED"):
                    continue
                seats = I.decode_tx(t, reg)
                raw.write(json.dumps({k: v for k, v in t.items() if k not in DROP_RAW}, default=str) + "\n")
                rec.write(json.dumps({"hash": h, "listed_for": a, "created_at": t.get("created_at"), "status": t.get("status"),
                                      "result": t.get("result_name") or t.get("result"), "fetched_at": now(), "seats": seats}) + "\n")
                seen.add(h)
                k += 1
            entry["new"] = k
            new += k
            log.append(entry)
    with open(FETCH_LOG, "a") as f:
        for e in log:
            f.write(json.dumps(e) + "\n")
    if new == 0:
        os.remove(raw_path)
    return {"requests": rpc.calls, "new_transactions": new, "addresses": len(log), "raw": None if new == 0 else os.path.basename(raw_path)}


# ------------------------------------------------------------------ heartbeat (writes; capped)

def _account():
    """Throw-away key for role 'glweather', created on first use under an exclusive lock. Never printed."""
    import fcntl
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            keys[ROLE] = Account.create().key.hex()
            tmp = KEYS + "." + ROLE + ".tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        key = keys[ROLE]
    return Account.from_key(key)


def _hb_state():
    return json.load(open(HEARTBEAT)) if os.path.exists(HEARTBEAT) else {"network": "studionet", "chain_id": 61999, "steps": []}


def _save(d):
    tmp = HEARTBEAT + ".tmp"
    json.dump(d, open(tmp, "w"), indent=1, sort_keys=True, default=str)
    os.replace(tmp, HEARTBEAT)


def heartbeat(beats=1, every=3600, max_tx=TX_CAP):
    import hashlib
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    max_tx = min(max_tx, TX_CAP)
    acct = _account()
    c = create_client(chain=studionet, account=create_account(acct.key.hex()))
    d = _hb_state()
    sent = lambda: sum(1 for s in d["steps"] if s.get("tx"))
    if d.get("sender") != acct.address:
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80])
        d["sender"] = acct.address
    src = open(CONTRACT).read()

    def send(name, fn):
        if sent() >= max_tx:
            raise SystemExit("transaction cap %d reached" % max_tx)
        h = fn()
        h = h if isinstance(h, str) else h.hex()
        h = h if h.startswith("0x") else "0x" + h
        step = {"name": name, "tx": h, "sent_at": now()}
        d["steps"].append(step)
        _save(d)
        r = c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=6000, retries=150)
        r = json.loads(json.dumps(dict(r), default=lambda o: o.hex() if isinstance(o, (bytes, bytearray)) else str(o)))
        step.update({"decided_at": now(), "status": r.get("status_name") or r.get("status"),
                     "result": r.get("result_name") or r.get("result")})
        _save(d)
        return step, r

    if not d.get("contract"):
        d["contract_sha256"] = hashlib.sha256(src.encode()).hexdigest()
        step, r = send("deploy", lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
        addr = (r.get("data") or {}).get("contract_address") or r.get("to_address") or r.get("recipient")
        d["contract"] = addr
        _save(d)
        print("deployed", addr, step["result"], flush=True)
    for i in range(beats):
        if i:
            time.sleep(every)
        tag = "beat-%s" % now()
        step, _ = send(tag, lambda: c.write_contract(address=d["contract"], function_name="beat", args=[tag],
                                                    fees=c.estimate_transaction_fees()))
        print(tag, step["status"], step["result"], flush=True)
    d["transactions_sent"] = sent()
    _save(d)
    return d
