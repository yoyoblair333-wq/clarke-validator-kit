"""Ground truth on GenLayer Studionet (PREREG.md section 4). Resumable: finished cases are kept.

For every case: deploy (no constructor args), send the pre-registered write calls one after another, then
read the pre-registered view. Each transaction is polled until it reaches a final status. A slimmed copy of
each transaction record (status, votes, leader/validator execution results, GenVM stderr and error fields,
validator models) is written to data/runtime/<case>.json. Classification is done later by analyze.py.

Needs genlayer-py 0.19.2 (signing) in the interpreter that runs this. Test keys: GLKIT_KEYS (default
~/.config/glkit/keys.json), roles "glint-gt-0".."glint-gt-<W-1>", created if missing; never printed.

python -I scripts/lintgt_live.py [--workers 6] [--only ID,ID]
"""
import base64
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RPC = "https://studio.genlayer.com/api"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
OUT = os.path.join(ROOT, "data", "runtime")
DONE = ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
KEY_LOCK = threading.Lock()
RATE_SLEEP = 90


def rate_limited(msg):
    return "-32029" in msg or "rate limit" in msg.lower()


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=30):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for a in range(tries):
        req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json",
                                                              "User-Agent": "glint-ground-truth/1"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                doc = json.load(r)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last = e
            time.sleep(5 * (a + 1))
            continue
        if "error" in doc:
            if (doc["error"] or {}).get("code") == -32029:  # rate limit: wait, do not count as an answer
                time.sleep(RATE_SLEEP)
                continue
            raise RuntimeError(str(doc["error"])[:500])
        return doc.get("result")
    raise RuntimeError(f"rpc failed: {last}")


def load_key(role):
    from eth_account import Account
    with KEY_LOCK:
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if role not in keys:
            keys[role] = Account.create().key.hex()
            tmp = KEYS + ".tmp"
            with open(tmp, "w") as f:
                json.dump(keys, f)
            os.chmod(tmp, 0o600)
            os.replace(tmp, KEYS)
        return keys[role]


def _txt(b64):
    if not b64:
        return None
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return str(b64)[:400]
    return raw[:400].decode("utf-8", "replace")


def slim_receipt(r):
    g = r.get("genvm_result") or {}
    nc = r.get("node_config") or {}
    pm = nc.get("primary_model") or {}
    return {"mode": r.get("mode"), "vote": r.get("vote"), "execution_result": r.get("execution_result"),
            "result_b64": r.get("result"), "result_text": _txt(r.get("result")),
            "stderr": (g.get("stderr") or "")[-3000:], "error_code": g.get("error_code"),
            "error_description": (str(g.get("error_description"))[:1500] if g.get("error_description") else None),
            "raw_error": (str(g.get("raw_error"))[:1500] if g.get("raw_error") else None),
            "nondet_disagree": r.get("nondet_disagree"), "address": nc.get("address"),
            "model": {k: pm.get(k) for k in ("provider", "model", "plugin")} if isinstance(pm, dict) else None,
            "contract_state_hash": r.get("contract_state_hash")}


def slim_tx(t):
    cd = t.get("consensus_data") or {}
    leader = cd.get("leader_receipt") or []
    return {"hash": t.get("hash"), "status": t.get("status"), "result_name": t.get("result_name"),
            "exec": t.get("txExecutionResultName"), "to": t.get("to_address"),
            "contract_address": (t.get("data") or {}).get("contract_address"),
            "votes": cd.get("votes"), "leader": [slim_receipt(x) for x in leader],
            "validators": [slim_receipt(x) for x in (cd.get("validators") or [])],
            "appealed": t.get("appealed"), "rotation_count": t.get("rotation_count"),
            "leader_only": t.get("leader_only"), "created_at": t.get("created_at"),
            "triggered_transactions": t.get("triggered_transactions")}


def wait(h, limit=900):
    t0 = time.time()
    time.sleep(8)
    while True:
        try:
            t = rpc("eth_getTransactionByHash", [h]) or {}
        except RuntimeError:
            t = {}
        if t.get("status") in DONE or time.time() - t0 > limit:
            s = slim_tx(t) if t else {"hash": h, "status": None}
            s["waited_s"] = round(time.time() - t0)
            if t.get("status") not in DONE:
                s["timed_out_waiting"] = True
            return s
        time.sleep(10)


def read_view(client, addr, c):
    for _ in range(25):
        try:
            v = client.read_contract(address=addr, function_name=c["view"]["fn"], args=c["view"]["args"])
            return {"ok": True, "value": v if isinstance(v, (str, int, bool, type(None))) else repr(v)[:2000]}
        except Exception as e:
            msg = str(e)[:1500]
            if rate_limited(msg):
                time.sleep(RATE_SLEEP)
                continue
            return {"ok": False, "error": msg}
    raise RuntimeError("gave up reading view (rate limit)")


def run_case(c, client, acct, fees):
    from web3 import Web3
    path = os.path.join(OUT, c["id"] + ".json")
    if os.path.exists(path):
        return json.load(open(path))
    rec = {"id": c["id"], "sender": acct.address, "started": now(), "deploy": None, "calls": [], "view": None}
    code = open(os.path.join(ROOT, "corpus", c["file"]), encoding="utf-8").read()

    def send(fn):
        last = None
        for i in range(25):
            try:
                h = fn()
                return (h if isinstance(h, str) else "0x" + bytes(h).hex()), None
            except Exception as e:  # RPC-level refusal or transport error
                last = str(e)[:1500]
                if rate_limited(last):
                    time.sleep(RATE_SLEEP)
                    continue
                if "timed out" in last.lower() or "502" in last or "503" in last or "504" in last:
                    time.sleep(15 * (min(i, 4) + 1))
                    continue
                return None, last
        raise RuntimeError("gave up sending: " + str(last)[:200])

    h, err = send(lambda: client.deploy_contract(code=code, args=[], fees=fees()))
    if h is None:
        rec["deploy"] = {"rpc_error": err}
    else:
        rec["deploy"] = wait(h)
    addr = rec["deploy"].get("to") or rec["deploy"].get("contract_address") if rec["deploy"] else None
    ok_deploy = bool(rec["deploy"] and rec["deploy"].get("status") in ("ACCEPTED", "FINALIZED")
                     and rec["deploy"].get("exec") == "FINISHED_WITH_RETURN")
    if addr and ok_deploy:
        addr = Web3.to_checksum_address(addr)
        rec["address"] = addr
        for call in c["calls"]:
            h, err = send(lambda call=call: client.write_contract(
                address=addr, function_name=call["fn"], args=call["args"], fees=fees()))
            rec["calls"].append({"fn": call["fn"], "rpc_error": err} if h is None else dict(wait(h), fn=call["fn"]))
        if c["view"]["fn"]:
            rec["view"] = read_view(client, addr, c)
    rec["finished"] = now()
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True, default=str)
        f.write("\n")
    os.replace(tmp, path)
    return rec


def main():
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 6
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
    os.makedirs(OUT, exist_ok=True)
    cases = [c for c in json.load(open(os.path.join(ROOT, "corpus", "cases.json")))["cases"]
             if c["id"] != "E103-import-missing" and (only is None or c["id"] in only)]
    if "--fix-views" in sys.argv:  # re-read views that were refused only by the rate limiter
        acct = create_account(load_key("glint-gt-0"))
        client = create_client(chain=studionet, account=acct)
        for c in cases:
            p = os.path.join(OUT, c["id"] + ".json")
            if not os.path.exists(p):
                continue
            r = json.load(open(p))
            if r.get("view") and not r["view"].get("ok") and rate_limited(r["view"].get("error", "")):
                r["view_first_attempt"] = r["view"]
                r["view"] = read_view(client, r["address"], c)
                with open(p, "w") as f:
                    json.dump(r, f, indent=1, sort_keys=True, default=str)
                    f.write("\n")
                print("fixed view", c["id"], r["view"], flush=True)
        return
    queue = list(cases)
    qlock = threading.Lock()

    def worker(i):
        acct = create_account(load_key(f"glint-gt-{i}"))
        client = create_client(chain=studionet, account=acct)
        try:
            client.fund_account(acct.address, 10 ** 20)
        except Exception as e:
            print(f"w{i} fund: {str(e)[:120]}", flush=True)
        cache = {}

        def fees():
            if "f" not in cache or time.time() - cache["t"] > 1800:
                for _ in range(25):
                    try:
                        cache["f"] = client.estimate_transaction_fees()
                        cache["t"] = time.time()
                        break
                    except Exception as e:
                        if not rate_limited(str(e)):
                            raise
                        time.sleep(RATE_SLEEP)
            return cache["f"]
        while True:
            with qlock:
                if not queue:
                    return
                c = queue.pop(0)
            try:
                r = run_case(c, client, acct, fees)
                d = r.get("deploy") or {}
                print(f"w{i} {c['id']}: deploy={d.get('status') or 'RPC-ERR'}/{d.get('exec')} "
                      f"calls={[x.get('status') or 'RPC-ERR' for x in r['calls']]} view={r.get('view')}", flush=True)
            except Exception as e:
                print(f"w{i} {c['id']}: CRASH {str(e)[:300]}", flush=True)

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(workers)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()


if __name__ == "__main__":
    main()
