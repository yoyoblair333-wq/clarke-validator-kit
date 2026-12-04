#!/usr/bin/env python3
"""
Check which sports-results endpoints GenVM can reach, and capture their real answers for the tests.

Deploys docs/live/probe_contract.py on GenLayer studionet (once) and sends one probe transaction per
batch: every validator fetches the URLs with gl.nondet.web.get. Status, length, SHA-256 and the body
(first `keep` bytes) are stored on chain, read back, and written to tests/captured.json together with
the probe transaction hash.

    python scripts/probe.py BATCH_NAME urls.json [keep]

urls.json is {"key": "url", ...}. Needs genlayer-py >= 0.19. A throw-away signing key (role
glsports_probe) is created on first run OUTSIDE the repository (GLKIT_KEYS, default
~/.config/glkit/keys.json) and never printed.
"""
import json
import os
import sys
import time

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = os.path.join(ROOT, "tests", "captured.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "glsports_probe"


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            limited = "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


def client():
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if ROLE not in keys:
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        keys[ROLE] = Account.create().key.hex()
        json.dump(keys, open(KEYS, "w"))
        os.chmod(KEYS, 0o600)
    acct = create_account(keys[ROLE])
    c = create_client(chain=studionet, account=acct)
    return c, acct.address


def wait(c, h):
    return dict(retry(lambda: c.wait_for_transaction_receipt(
        transaction_hash=h, wait_until="decided", interval=5000, retries=160)))


def main():
    batch, urls_file = sys.argv[1], sys.argv[2]
    keep = int(sys.argv[3]) if len(sys.argv) > 3 else 60000
    urls = json.load(open(urls_file))
    cap = json.load(open(CAP)) if os.path.exists(CAP) else {"probe_contract": None, "probes": [], "answers": {}}
    c, addr = client()
    if not cap["probe_contract"]:
        try:
            c.fund_account(addr, 10 ** 20)
        except Exception as e:
            print("fund:", str(e)[:80])
        src = open(os.path.join(ROOT, "docs", "live", "probe_contract.py")).read()
        h = retry(lambda: c.deploy_contract(code=src, args=[], fees=c.estimate_transaction_fees()))
        h = h if isinstance(h, str) else h.hex()
        r = wait(c, h)
        cap["probe_contract"] = (r.get("data") or {}).get("contract_address") or r.get("recipient")
        cap["probe_deploy_tx"] = h
        json.dump(cap, open(CAP, "w"), indent=1)
        print("probe deployed", cap["probe_contract"], r.get("result_name"), flush=True)
    a = cap["probe_contract"]
    keys, vals = list(urls), [urls[k] for k in urls]
    h = retry(lambda: c.write_contract(address=a, function_name="probe_many",
                                       args=[json.dumps(keys), json.dumps(vals), keep],
                                       fees=c.estimate_transaction_fees()))
    h = h if isinstance(h, str) else h.hex()
    r = wait(c, h)
    res = str(r.get("result_name") or r.get("result"))
    print("probe", batch, h, res, flush=True)
    cap["probes"].append({"batch": batch, "tx": h, "result": res, "keys": keys,
                          "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    for k in keys:
        head = retry(lambda: c.read_contract(address=a, function_name="get_part", args=[k, 0, 20000]))
        body = head
        n = 20000
        while len(head) == 20000:
            head = retry(lambda: c.read_contract(address=a, function_name="get_part", args=[k, n, 20000]))
            body += head
            n += 20000
            time.sleep(0.3)
        try:
            v = json.loads(body)
        except Exception:
            v = {"read_error": body[:200]}
        v["probe_tx"] = h
        cap["answers"][k] = v
        print(f"  {k}: status={v.get('status')} len={v.get('len')} exc={str(v.get('exception',''))[:120]}", flush=True)
        time.sleep(0.5)
    json.dump(cap, open(CAP, "w"), indent=1)


if __name__ == "__main__":
    main()
