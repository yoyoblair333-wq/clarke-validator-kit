#!/usr/bin/env python3
"""GenLayer studionet side of the live run. Run with genlayer-py 0.19.x (/tmp/glv/bin/python).

    glside.py deploy                                   deploy contracts/refund_court.py (once)
    glside.py judge TAG CONTRACT CASE.json             file one case (CASE: payment_id, request, response, spec, note as files/strings)
    glside.py wait HASH [finalized|accepted]           poll until that status; saves the raw record
    glside.py raw HASH                                 one raw eth_getTransactionByHash read, saved
    glside.py read CONTRACT FN ARGS_JSON               a view call

Every sent transaction is written to docs/live/gl_ledger.json BEFORE waiting, keyed by a tag; a
tag already in the ledger is looked up by its hash and never sent again. Pacing: at most 25
requests a minute from this process, descriptive User-Agent, -32029 backs off. The throw-away key
is role "x402court" in ~/.config/glkit/keys.json, created under keys.json.lock, never printed.
"""
import fcntl
import json
import os
import sys
import time
from collections import deque

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RPC = "https://studio.genlayer.com/api"
UA = "x402court/0.1 (clarke-validator-kit; GenLayer studionet test run)"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "x402court"
LEDGER = os.path.join(ROOT, "docs", "live", "gl_ledger.json")
RAW = os.path.join(ROOT, "data", "outputs", "genlayer")
MAX_SENDS = 60
_T = deque()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def pace(per_min=25):
    while True:
        t = time.time()
        while _T and t - _T[0] > 60:
            _T.popleft()
        if len(_T) < per_min:
            _T.append(t)
            return
        time.sleep(60 - (t - _T[0]) + 0.1)


def install_limiter():
    import genlayer_py.provider.provider as prov
    real = requests.post

    def post(url, *a, **k):
        pace()
        h = dict(k.pop("headers", None) or {})
        h["User-Agent"] = UA
        for i in range(6):
            r = real(url, *a, headers=h, **k)
            if r.status_code == 429 or '"-32029"' in r.text or "-32029" in r.text[:300]:
                time.sleep(15 * (i + 1))
                continue
            return r
        return r
    prov.requests = type("R", (), {"post": staticmethod(post), "exceptions": requests.exceptions})


def rpc(method, params):
    for i in range(6):
        pace()
        r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          headers={"User-Agent": UA, "Content-Type": "application/json"}, timeout=60)
        j = r.json()
        if "error" in j and (j["error"].get("code") == -32029 or r.status_code == 429):
            time.sleep(15 * (i + 1))
            continue
        if "error" in j:
            raise RuntimeError(str(j["error"])[:300])
        return j["result"]
    raise RuntimeError("rate limited")


def key():
    from eth_account import Account
    os.makedirs(os.path.dirname(KEYS), exist_ok=True)
    with open(KEYS + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            keys[ROLE] = Account.create().key.hex()
            tmp = KEYS + ".x402court.tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return keys[ROLE]


def client():
    install_limiter()
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(key())
    return create_client(chain=studionet, account=acct), acct.address


def ledger():
    return json.load(open(LEDGER)) if os.path.exists(LEDGER) else {"network": "studionet", "sends": {}}


def save_ledger(d):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    tmp = LEDGER + ".tmp"
    json.dump(d, open(tmp, "w"), indent=1)
    os.replace(tmp, LEDGER)


def send(tag, fn, extra):
    d = ledger()
    if tag in d["sends"]:
        return d["sends"][tag]["tx"], True
    if len(d["sends"]) >= MAX_SENDS:
        raise SystemExit("transaction budget reached")
    h = fn()
    h = h if isinstance(h, str) else h.hex()
    h = h if h.startswith("0x") else "0x" + h
    d["sends"][tag] = {"tx": h, "at": now(), **extra}
    save_ledger(d)
    return h, False


def save_raw(h, rec, label):
    os.makedirs(RAW, exist_ok=True)
    json.dump(rec, open(os.path.join(RAW, f"{h}.{label}.json"), "w"), indent=1, sort_keys=True, default=str)


def wait(h, until="FINALIZED", every=8, limit=1800):
    t0, seen = time.time(), []
    while time.time() - t0 < limit:
        rec = rpc("eth_getTransactionByHash", [h])
        st = str(rec.get("status"))
        if not seen or seen[-1][1] != st:
            seen.append([now(), st])
            print(f"  {h[:10]} {st}", file=sys.stderr, flush=True)
            if st == "ACCEPTED":
                save_raw(h, rec, "accepted")
        if st == until or st in ("FINALIZED", "CANCELED") or (until == "ACCEPTED" and st == "FINALIZED"):
            save_raw(h, rec, st.lower())
            return rec, seen
        time.sleep(every)
    raise SystemExit(f"timeout waiting for {h}")


def main(argv):
    cmd = argv[0]
    if cmd == "deploy":
        c, sender = client()
        src = open(os.path.join(ROOT, "contracts", "refund_court.py")).read()
        import hashlib
        h, reused = send("deploy", lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()),
                         {"method": "deploy", "source_sha256": hashlib.sha256(src.encode()).hexdigest(), "sender": sender})
        try:
            c.fund_account(sender, 10 ** 20)
        except Exception:
            pass
        rec, seen = wait(h, "ACCEPTED")
        addr = (rec.get("data") or {}).get("contract_address") or rec.get("to_address") or rec.get("recipient")
        print(json.dumps({"tx": h, "contract": addr, "reused": reused, "status": rec.get("status"), "seen": seen}))
    elif cmd == "judge":
        tag, contract, case = argv[1], argv[2], json.load(open(argv[3]))
        c, sender = client()
        args = [case["payment_id"], bytes.fromhex(case["request_hex"]), bytes.fromhex(case["response_hex"]),
                bytes.fromhex(case["spec_hex"]), case["note"]]
        h, reused = send(tag, lambda: c.write_contract(address=contract, function_name="judge", args=args,
                                                       fees=c.estimate_transaction_fees()),
                         {"method": "judge", "contract": contract, "payment_id": case["payment_id"], "sender": sender})
        print(json.dumps({"tx": h, "reused": reused}))
    elif cmd == "wait":
        rec, seen = wait(argv[1], (argv[2] if len(argv) > 2 else "finalized").upper())
        print(json.dumps({"tx": argv[1], "status": rec.get("status"), "result_name": rec.get("result_name"), "seen": seen}))
    elif cmd == "raw":
        rec = rpc("eth_getTransactionByHash", [argv[1]])
        save_raw(argv[1], rec, str(rec.get("status")).lower())
        print(json.dumps({"status": rec.get("status")}))
    elif cmd == "read":
        c, _ = client()
        v = c.read_contract(address=argv[1], function_name=argv[2], args=json.loads(argv[3]))
        print(json.dumps(v, default=str))
    elif cmd == "fund":
        c, sender = client()
        c.fund_account(sender, 10 ** 20)
        print(json.dumps({"funded": True}))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
