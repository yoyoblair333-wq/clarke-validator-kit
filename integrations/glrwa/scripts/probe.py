#!/usr/bin/env python3
"""
Capture real answers from candidate statistics endpoints THROUGH GenVM (studionet), so the test
fixtures are exactly what a validator's gl.nondet.web.get returns.

    python scripts/probe.py <batch.json>      # batch: {"keep": 400000, "probes": {"name": "url", ...}}

Deploys docs/live/probe_contract.py once (address kept in docs/live/probe.json), sends one
transaction per batch, reads each answer back in parts and merges it into tests/captured.json.
The throw-away key (role glrwa_probe) lives in ~/.config/glkit/keys.json and is never printed.
"""
import hashlib, json, os, sys, time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(ROOT, "docs", "live", "probe.json")
CAPT = os.path.join(ROOT, "tests", "captured.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "glrwa_probe"


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:120], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def main():
    batch = json.load(open(sys.argv[1]))
    keys = json.load(open(KEYS))
    if ROLE not in keys:
        keys[ROLE] = Account.create().key.hex()
        json.dump(keys, open(KEYS, "w"))
        os.chmod(KEYS, 0o600)
    acct = create_account(keys[ROLE])
    c = create_client(chain=studionet, account=acct)
    pj = json.load(open(PROBE)) if os.path.exists(PROBE) else {"network": "studionet", "txs": []}
    if "contract" not in pj:
        try:
            c.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80])
        src = open(os.path.join(ROOT, "docs", "live", "probe_contract.py")).read()
        h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        r = retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=5000, retries=120))
        pj.update({"contract": r["data"]["contract_address"], "deploy_tx": h,
                   "source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        json.dump(pj, open(PROBE, "w"), indent=1)
    addr = pj["contract"]
    names, urls = list(batch["probes"]), list(batch["probes"].values())
    h = retry(lambda: c.write_contract(address=addr, function_name="probe_many",
                                       args=[json.dumps(names), json.dumps(urls), int(batch.get("keep", 400000))],
                                       fees=c.estimate_transaction_fees()))
    h = h if isinstance(h, str) else h.hex()
    r = retry(lambda: c.wait_for_transaction_receipt(transaction_hash=h, wait_until="decided", interval=5000, retries=160))
    print("tx", h, r.get("result_name"))
    pj["txs"].append({"tx": h, "names": names, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    json.dump(pj, open(PROBE, "w"), indent=1)
    cap = json.load(open(CAPT)) if os.path.exists(CAPT) else {}
    for n in names:
        parts, start = [], 0
        while True:
            p = retry(lambda: c.read_contract(address=addr, function_name="get_part", args=[n, start, 60000]))
            if not p:
                break
            parts.append(p)
            start += 60000
            time.sleep(0.3)
        rec = json.loads("".join(parts)) if parts else {"missing": True}
        rec["probe_tx"] = h
        cap[n] = rec
        print(n, rec.get("status"), rec.get("len"), rec.get("content_type"), (rec.get("exception") or rec.get("body", ""))[:160].replace("\n", " "))
    json.dump(cap, open(CAPT, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
