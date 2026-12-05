"""Run the snippet suite against GenLayer studionet with whichever genlayer-py the interpreter has.

    <venv>/bin/python -I scripts/run_snippets.py <label> data/runs/<label>.json

Steps, all recorded in the output file:
  1. fund a per-version test account (studionet faucet RPC);
  2. deploy contracts/migration_probe.py;                         (live tx)
  3. write set_blob(bytearray(0a0b)) and read get_blob back;     (live tx: shows how bytearray is sent)
  4. write set_blob(b"\x00\x01\xff") and read it back;            (live tx: the value the snippets read)
  5. run every snippets/*_before.py and *_after.py; record pass, or the exception class and message.
The run is resumable: finished live steps are kept in the output file and not re-sent.

Keys: the private key for role "glpymig-<label>" is read from GLKIT_KEYS (default
~/.config/glkit/keys.json) and created there if missing. It is never printed or written anywhere else.
"""
import glob
import importlib.metadata
import importlib.util
import json
import os
import sys
import time
import traceback
from datetime import datetime, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RPC = "https://studio.genlayer.com/api"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=8):
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
            if r.status_code == 429:
                time.sleep(15 * (i + 1))
                continue
            j = r.json()
            if "error" in j:
                if j["error"].get("code") == -32029:
                    time.sleep(15 * (i + 1))
                    continue
                raise RuntimeError(str(j["error"])[:200])
            return j["result"]
        except (requests.RequestException, ValueError):
            time.sleep(10)
    raise RuntimeError(f"{method} failed after {tries} tries")


def tx_summary(h):
    t = rpc("eth_getTransactionByHash", [h]) or {}
    lr = None
    hist = (t.get("consensus_history") or {}).get("consensus_results") or []
    if hist:
        x = hist[-1].get("leader_result") or []
        x = x[0] if isinstance(x, list) and x else x if isinstance(x, dict) else {}
        lr = x.get("execution_result")
    return {"status": t.get("status"), "result_name": t.get("result_name"),
            "exec": t.get("txExecutionResultName") or lr, "to": t.get("to_address"),
            "contract_address": (t.get("data") or {}).get("contract_address") if isinstance(t.get("data"), dict) else None}


def wait(h, limit=900):
    t0 = time.time()
    while True:
        time.sleep(6)
        s = tx_summary(h)
        if s["status"] in DONE or time.time() - t0 > limit:
            s["waited_s"] = round(time.time() - t0)
            return s


def load_key(role):
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if role not in keys:
        keys[role] = Account.create().key.hex()
        os.makedirs(os.path.dirname(KEYS), exist_ok=True)
        tmp = KEYS + ".tmp"
        json.dump(keys, open(tmp, "w"))
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[role]


def main(label, dest):
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    out = json.load(open(dest)) if os.path.exists(dest) else {"label": label, "live": {}, "snippets": {}}
    out.update({"genlayer_py": importlib.metadata.version("genlayer-py"), "web3": importlib.metadata.version("web3"),
                "network": "studionet", "rpc": RPC, "chain_id": studionet.id})
    save = lambda: json.dump(out, open(dest, "w"), indent=1, default=str)  # noqa: E731

    account = create_account(load_key(f"glpymig-{label}"))
    client = create_client(chain=studionet, account=account)
    out["sender"] = account.address
    live = out["live"]

    if "fund" not in live:
        try:
            client.fund_account(account.address, 10 ** 20)
            live["fund"] = {"ok": True, "at": now()}
        except Exception as e:
            live["fund"] = {"ok": False, "error": str(e)[:160], "at": now()}
        save()

    def send(step, fn):
        if step in live and live[step].get("tx") and live[step].get("receipt", {}).get("status") in DONE:
            return live[step]
        h = None
        for i in range(5):
            try:
                h = fn()
                break
            except Exception as e:
                print(f"  retry {step}: {str(e)[:120]}", flush=True)
                time.sleep(15 * (i + 1))
        if h is None:
            raise RuntimeError(f"could not send {step}")
        h = h if isinstance(h, str) else h.hex()
        if not h.startswith("0x"):
            h = "0x" + h
        live[step] = {"tx": h, "sent_at": now()}
        save()
        live[step]["receipt"] = wait(h)
        save()
        r = live[step]["receipt"]
        print(f"{label} {step}: {h} {r['status']} {r['result_name']} exec={r['exec']} {r['waited_s']}s", flush=True)
        return live[step]

    src = open(os.path.join(ROOT, "contracts", "migration_probe.py")).read()
    d = send("deploy", lambda: client.deploy_contract(code=src, args=[f"genlayer-py {label}"],
                                                      fees=client.estimate_transaction_fees()))
    address = d["receipt"].get("contract_address") or d["receipt"].get("to")
    if not address:
        t = client.get_transaction(transaction_hash=d["tx"])
        address = (dict(t).get("data") or {}).get("contract_address") or dict(t).get("to_address")
    live["deploy"]["address"] = address
    out["contract"] = address
    save()

    def read(step, fn_name, args):
        try:
            v = client.read_contract(address=address, function_name=fn_name, args=args)
            live[step] = {"ok": True, "type": type(v).__name__,
                          "value": bytes(v).hex() if isinstance(v, (bytes, memoryview, bytearray)) else v, "at": now()}
        except Exception as e:
            live[step] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}", "at": now()}
        save()

    if "read_note" not in live:
        read("read_note", "get_note", [])
    send("write_bytearray", lambda: client.write_contract(address=address, function_name="set_blob",
                                                          args=[bytearray(b"\x0a\x0b")],
                                                          fees=client.estimate_transaction_fees()))
    read("read_after_bytearray_write", "get_blob", [])
    send("write_bytes", lambda: client.write_contract(address=address, function_name="set_blob",
                                                       args=[b"\x00\x01\xff"], fees=client.estimate_transaction_fees()))
    read("read_after_bytes_write", "get_blob", [])

    ctx = {"client": client, "account": account, "address": address, "chain": studionet}
    for path in sorted(glob.glob(os.path.join(ROOT, "snippets", "*_before.py")) +
                       glob.glob(os.path.join(ROOT, "snippets", "*_after.py"))):
        name = os.path.basename(path)[:-3]
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        rec = {"at": now()}
        try:
            spec.loader.exec_module(mod)
            rec.update({"outcome": "pass", "value": mod.run(ctx)})
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)
            rec.update({"outcome": type(e).__name__, "message": str(e)[:200],
                        "where": f"{os.path.basename(tb[-1].filename)}:{tb[-1].lineno}" if tb else None})
        out["snippets"][name] = rec
        print(f"{label} {name}: {rec['outcome']}", flush=True)
        save()
    out["finished_at"] = now()
    save()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
