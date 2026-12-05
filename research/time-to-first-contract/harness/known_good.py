"""Negative control NC1: the kit's own working Studionet recipe must succeed (PREREG section 6).

genlayer-py 0.19.2, the pinned runner from first-contract.mdx (the tutorial's Hello contract, verbatim),
explicit fees from client.estimate_transaction_fees(), test key role "ttfc-control". Deploy, write
set_name, read run(). If this fails, Studionet itself is the problem and that time window is void.

  /tmp/glsrc_venv/bin/python -I harness/known_good.py --run-id NC1-k1
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rpc  # noqa: E402

KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "ttfc-control"


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def load_key(role):
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        keys[role] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        json.dump(keys, open(tmp, "w"))
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def main():
    run_id = sys.argv[sys.argv.index("--run-id") + 1]
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    acct = create_account(load_key(ROLE))
    client = create_client(chain=studionet, account=acct)
    code = open(os.path.join(ROOT, "routes/blocks/NC1_hello.py")).read()
    name = f"ttfc {run_id}"
    logdir = os.path.join(ROOT, "logs", run_id)
    os.makedirs(logdir, exist_ok=True)
    log = open(os.path.join(logdir, "control.log"), "w")
    rec = {"run_id": run_id, "route": "NC1", "sender": acct.address, "start": utc(), "steps": []}

    def step(sid, fn):
        t0, start = time.monotonic(), utc()
        try:
            h = fn()
            h = h if isinstance(h, str) else "0x" + bytes(h).hex()
            dur = time.monotonic() - t0
            c = rpc.confirm(h)
            ok = c.get("status") in rpc.DECIDED and c.get("exec") == "FINISHED_WITH_RETURN"
            s = {"step": sid, "tx": h, "start": start, "send_s": round(dur, 2), "confirm": c, "ok": ok}
        except Exception as e:
            s = {"step": sid, "start": start, "error": str(e)[:300], "ok": False}
        rec["steps"].append(s)
        log.write(json.dumps(s, sort_keys=True) + "\n")
        log.flush()
        print(run_id, sid, s.get("ok"), s.get("confirm", {}).get("status"), s.get("confirm", {}).get("exec"), flush=True)
        return s

    d = step("deploy", lambda: client.deploy_contract(code=code, args=["world"], fees=client.estimate_transaction_fees()))
    if d["ok"]:
        addr = d["confirm"]["to"]
        rec["contract"] = addr
        w = step("write", lambda: client.write_contract(address=addr, function_name="set_name", args=[name],
                                                       fees=client.estimate_transaction_fees()))
        if w["ok"]:
            t0 = time.monotonic()
            try:
                val = client.read_contract(address=addr, function_name="run", args=[])
            except Exception as e:
                val = f"ERROR {str(e)[:200]}"
            r = {"step": "read", "value": val, "expected": f"Hello, {name}", "ok": val == f"Hello, {name}",
                 "dur_s": round(time.monotonic() - t0, 2)}
            rec["steps"].append(r)
            log.write(json.dumps(r, sort_keys=True) + "\n")
            print(run_id, "read", r["ok"], val, flush=True)
    rec["end"] = utc()
    rec["ok"] = len(rec["steps"]) == 3 and all(s.get("ok") for s in rec["steps"])
    log.close()
    os.makedirs(os.path.join(ROOT, "results", "runs"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "runs", f"{run_id}.control.jsonl"), "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    print(run_id, "NC1", "PASS" if rec["ok"] else "FAIL", flush=True)


if __name__ == "__main__":
    main()
