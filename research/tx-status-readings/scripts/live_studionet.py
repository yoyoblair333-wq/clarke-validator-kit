"""Live arm on GenLayer studionet (PREREG.md section 5). Resumable; never re-sends a step that has a hash.

Every request (the runner's own, the genlayer-py sender's and the four SDK readers') goes through a
local counting forwarder, so data/live/rpc_log.jsonl is the complete request log and the budget
(400 requests) is enforced in one place. The test key comes from the kit key file (role
"txstatus-runner"); it is created there if missing and is never printed or written anywhere else.

    /tmp/glsrc_venv/bin/python -I scripts/live_studionet.py
Environment: JS1_ROOT, JS2_ROOT (dirs with node_modules/genlayer-js 1.2.0 / 2.2.0), PY20_PATH
(genlayer-py checkout at 38dc2be), GLKIT_KEYS (default ~/.config/glkit/keys.json).
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPSTREAM = "https://studio.genlayer.com/api"
PORT = 18546
LOCAL = f"http://127.0.0.1:{PORT}"
UA = "tx-status-readings/1 (research client)"
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "txstatus-runner"
LIVE = os.path.join(ROOT, "data/live")
RUN = os.path.join(LIVE, "run.json")
EVENTS = os.path.join(LIVE, "events.jsonl")
RPCLOG = os.path.join(LIVE, "rpc_log.jsonl")
RAW = os.path.join(LIVE, "raw")
BUDGET = 450  # PREREG said 400; raised before the run, see README deviation D1
JS1 = os.environ.get("JS1_ROOT", "/tmp/txsr/js1")
JS2 = os.environ.get("JS2_ROOT", "/tmp/txsr/js2")
PY20 = os.environ.get("PY20_PATH", "/tmp/txsr/src/gpy020")
PYBIN = sys.executable

# (step, raw status) pairs at which all four SDKs also read the transaction live (budget);
# every other recorded record is read by the four SDKs offline through the replay server.
SDK_POINTS = {("T1", "ACCEPTED"), ("T1", "FINALIZED"), ("T2", "UNDETERMINED"), ("T3", "LEADER_TIMEOUT"),
              ("T3", "FINALIZED"), ("T4", "CANCELED"), ("T5", "VALIDATORS_TIMEOUT"), ("T5", "FINALIZED")}
DECIDED = ("ACCEPTED", "UNDETERMINED", "LEADER_TIMEOUT", "VALIDATORS_TIMEOUT")
END = ("FINALIZED", "CANCELED")

lock = threading.Lock()
count = {"n": 0, "by": {}}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


# ------------------------------------------------------------------ counting forwarder
def _forward(body):
    req = urllib.request.Request(UPSTREAM, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Fwd(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            doc = json.loads(body)
        except Exception:
            doc = {}
        reqs = doc if isinstance(doc, list) else [doc]
        who = self.headers.get("X-Client", "") or self.headers.get("User-Agent", "")[:40]
        with lock:
            count["n"] += len(reqs)
            for r in reqs:
                m = r.get("method")
                count["by"][m] = count["by"].get(m, 0) + 1
            n = count["n"]
        if n > BUDGET:
            data = json.dumps({"jsonrpc": "2.0", "id": reqs[0].get("id"),
                               "error": {"code": -32099, "message": "local request budget exhausted"}}).encode()
            code = 200
        else:
            code, data = 0, b""
            for attempt in range(6):
                code, data = _forward(body)
                rate_limited = code == 429 or b"-32029" in data[:400]
                if not rate_limited and code not in (502, 503, 504):
                    break
                time.sleep(15 * (attempt + 1))
        with open(RPCLOG, "a") as f:
            for r in reqs:
                p = r.get("params")
                if r.get("method") in ("eth_sendRawTransaction", "sim_cancelTransaction"):
                    p = "(omitted: signed payload)"
                f.write(json.dumps({"t": now(), "n": n, "method": r.get("method"), "params": p, "client": who,
                                    "http": code}) + "\n")
        self.send_response(code or 502)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def rpc(method, params, timeout=90):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(LOCAL, data=body, headers={"Content-Type": "application/json", "X-Client": "runner"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        doc = json.load(r)
    if "error" in doc:
        raise RuntimeError(f"{method}: {doc['error']}")
    return doc.get("result")


# ------------------------------------------------------------------ state
def load():
    return json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "upstream": UPSTREAM, "steps": {}}


def save(run):
    tmp = RUN + ".tmp"
    with open(tmp, "w") as f:
        json.dump(run, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, RUN)


def event(**kw):
    kw["t"] = now()
    with lock:
        with open(EVENTS, "a") as f:
            f.write(json.dumps(kw, default=str) + "\n")


def load_key():
    from eth_account import Account
    keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
    if ROLE not in keys:
        keys[ROLE] = Account.create().key.hex()
        tmp = KEYS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(keys, f)
        os.chmod(tmp, 0o600)
        os.replace(tmp, KEYS)
    return keys[ROLE]


# ------------------------------------------------------------------ SDK reads
def sdk_reads(h, tag):
    """All four SDKs read h live (through the forwarder). Returns {sdk_label: output}."""
    env = dict(os.environ, READ_KIND="live")
    jobs = {
        "js1.2.0": ["node", os.path.join(ROOT, "scripts/read_js.mjs"), JS1, LOCAL, "get", h],
        "js2.2.0": ["node", os.path.join(ROOT, "scripts/read_js.mjs"), JS2, LOCAL, "get", h],
        "py0.19.2": [PYBIN, "-I", os.path.join(ROOT, "scripts/read_py.py"), LOCAL, "get", h],
        "py0.20": [PYBIN, os.path.join(ROOT, "scripts/read_py.py"), LOCAL, "get", h],
    }
    out = {}
    for k, cmd in jobs.items():
        e = dict(env, PYTHONPATH=PY20) if k == "py0.20" else env
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=e)
            out[k] = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {"stderr": p.stderr[-400:]}
        except Exception as ex:
            out[k] = {"error": str(ex)[:200]}
    return out


# ------------------------------------------------------------------ tracker
class Tracker(threading.Thread):
    def __init__(self, run):
        super().__init__(daemon=True)
        self.state = run
        self.tx = {}          # hash -> {"label", "last", "since", "fast", "sdk": bool}
        self.stop = False

    def add(self, h, label, sdk=True, fast=False):
        # On a resume, a step whose recorded status already ended is not polled again, and the
        # sequence numbers continue from the files already written.
        ended, seq = None, 0
        if os.path.exists(EVENTS):
            for line in open(EVENTS):
                e = json.loads(line)
                if e.get("kind") == "status" and e.get("label") == label:
                    seq = max(seq, int(e["file"].split("_")[1]))
                    if e.get("raw_status") in END:
                        ended = e["raw_status"]
        with lock:
            self.tx[h] = {"label": label, "last": ended, "since": time.time(), "fast": fast, "sdk": sdk, "seq": seq}

    def snapshot(self, h, st, code):
        t = self.tx[h]
        t["seq"] += 1
        snap = {"label": t["label"], "hash": h, "seq": t["seq"], "status_object": {"status": st, "statusCode": code},
                "at": now()}
        calls = [("raw", "eth_getTransactionByHash", [h]), ("lifecycle", "gen_getTransactionLifecycle", [{"txId": h}])]
        if st in DECIDED + END or t["seq"] == 1:
            calls.append(("status_positional", "gen_getTransactionStatus", [h]))
        for name, m, p in calls:
            try:
                snap[name] = rpc(m, p)
            except Exception as e:
                snap[name] = {"_error": str(e)[:300]}
        raw = snap["raw"] if isinstance(snap["raw"], dict) else {}
        rs = raw.get("status")
        os.makedirs(RAW, exist_ok=True)
        fn = f"{t['label']}_{t['seq']:02d}_{rs or st}.json"
        with open(os.path.join(RAW, fn), "w") as f:
            json.dump(snap, f, indent=1, sort_keys=True)
            f.write("\n")
        sdk = None
        done_before = any(x.startswith(f"{t['label']}_") and x.endswith(f"_{rs}.sdk_live.json") for x in os.listdir(RAW))
        if t["sdk"] and (t["label"], rs) in SDK_POINTS and not done_before:
            sdk = sdk_reads(h, t["label"])
            with open(os.path.join(RAW, fn.replace(".json", ".sdk_live.json")), "w") as f:
                json.dump(sdk, f, indent=1, sort_keys=True)
                f.write("\n")
        event(kind="status", label=t["label"], hash=h, polled=st, polled_code=code, raw_status=rs, file=fn,
              sdk_read=bool(sdk))
        print(f"{now()} {t['label']:<4} {st:<20} code={code} raw={rs} n={count['n']}", flush=True)
        return raw

    def interval(self, t):
        if t["last"] in DECIDED:
            # 6 s while a 30 s finality window could still be open, then 20 s: on studionet a decided
            # transaction can wait much longer for finalization behind a stalled one on the same contract
            return 6 if time.time() - t["since"] < 45 else 20
        if t["fast"]:
            return 2
        return 8 if time.time() - t["since"] < 60 else 20

    def run(self):  # noqa: C901
        due = {}
        while not self.stop:
            with lock:
                items = [(h, t) for h, t in self.tx.items() if t["last"] not in END]
            for h, t in items:
                if time.time() < due.get(h, 0):
                    continue
                try:
                    so = rpc("gen_getTransactionStatus", [{"txId": h}], timeout=30)
                    st, code = so.get("status"), so.get("statusCode")
                except Exception as e:
                    event(kind="poll_error", label=t["label"], error=str(e)[:200])
                    due[h] = time.time() + 10
                    continue
                if st != t["last"]:
                    t["last"] = st
                    t["since"] = time.time()
                    self.snapshot(h, st, code)
                due[h] = time.time() + self.interval(t)
            time.sleep(0.5)

    def wait(self, h, states, limit=3000):
        t0 = time.time()
        while time.time() - t0 < limit:
            if self.tx[h]["last"] in states:
                return self.tx[h]["last"]
            time.sleep(0.5)
        raise TimeoutError(f"{self.tx[h]['label']} still {self.tx[h]['last']}")


# ------------------------------------------------------------------ main
def main():  # noqa: C901
    os.makedirs(LIVE, exist_ok=True)
    if os.path.exists(RPCLOG):  # budget counts across restarts
        count["n"] = sum(1 for _ in open(RPCLOG))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Fwd)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    from eth_account import Account
    from eth_account.messages import encode_defunct
    from genlayer_py import create_account, create_client
    from genlayer_py.chains import studionet
    from web3 import Web3

    run = load()
    S = run["steps"]
    key = load_key()
    acct = create_account(key)
    client = create_client(chain=studionet, endpoint=LOCAL, account=acct)
    run["sender"] = acct.address
    run["started_at"] = run.get("started_at") or now()
    run["chain_id"] = int(rpc("eth_chainId", []), 16)
    if "finality_window" not in run:
        try:
            run["finality_window"] = rpc("sim_getFinalityWindowTime", [])
        except Exception as e:
            run["finality_window"] = {"_error": str(e)[:200]}
    if "fund" not in S:
        try:
            client.fund_account(acct.address, 10 ** 21)
            S["fund"] = {"ok": True, "at": now()}
        except Exception as e:
            S["fund"] = {"ok": False, "error": str(e)[:200], "at": now()}
    cc = os.path.join(LIVE, "consensus_contract.json")
    if not os.path.exists(cc):  # served by the replay server, so py reads take the same path offline
        try:
            res = rpc("sim_getConsensusContract", ["ConsensusMain"])
        except Exception as e:
            res = {"_error": str(e)[:200]}
        with open(cc, "w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
            f.write("\n")
    save(run)

    tr = Tracker(run)
    tr.start()

    def fees(appeal_rounds=0):
        return client.estimate_transaction_fees({"leaderTimeunitsAllocation": 100, "validatorTimeunitsAllocation": 200,
                                                 "rotations": [0] * (appeal_rounds + 1), "appealRounds": appeal_rounds})

    def send(step, fn, sdk=True, fast=False):
        if step in S and S[step].get("tx"):
            h = S[step]["tx"]
        else:
            h = fn()
            h = h if isinstance(h, str) else "0x" + bytes(h).hex()
            S[step] = {"tx": h, "sent_at": now()}
            save(run)
        tr.add(h, step, sdk=sdk, fast=fast)
        event(kind="sent", label=step, hash=h)
        return h

    code = open(os.path.join(ROOT, "contracts/status_lab.py")).read()
    # D1, D2 -----------------------------------------------------------------------------------
    d1 = send("D1", lambda: client.deploy_contract(code=code, args=[], fees=fees()), sdk=False)
    d2 = send("D2", lambda: client.deploy_contract(code=code, args=[], fees=fees()), sdk=False)
    for step, h in (("D1", d1), ("D2", d2)):
        tr.wait(h, ("ACCEPTED", "FINALIZED") + END)
        if "address" not in S[step]:
            raw = rpc("eth_getTransactionByHash", [h])
            S[step]["address"] = (raw.get("data") or {}).get("contract_address") or raw.get("to_address")
            save(run)
    A, B = Web3.to_checksum_address(S["D1"]["address"]), Web3.to_checksum_address(S["D2"]["address"])
    run["lab_A"], run["lab_B"] = A, B
    save(run)

    # Lab A: T1 agree, T2 vote(0), T3 stall(leader), T4 agree then cancel ----------------------------
    send("T1", lambda: client.write_contract(address=A, function_name="agree", args=[], fees=fees()))
    send("T2", lambda: client.write_contract(address=A, function_name="vote", args=[0], fees=fees()))
    send("T3", lambda: client.write_contract(address=A, function_name="stall", args=["leader"], fees=fees()))
    t4 = send("T4", lambda: client.write_contract(address=A, function_name="agree", args=[], fees=fees()))
    if "cancel" not in S["T4"]:
        time.sleep(3)
        msg = Web3.keccak(b"cancel_transaction" + Web3.to_bytes(hexstr=t4))
        sig = Account.sign_message(encode_defunct(primitive=msg), private_key=key).signature.hex()
        sig = sig if sig.startswith("0x") else "0x" + sig
        try:
            S["T4"]["cancel"] = {"response": rpc("sim_cancelTransaction", [t4, sig]), "at": now()}
        except Exception as e:
            S["T4"]["cancel"] = {"error": str(e)[:300], "at": now()}
        save(run)

    # Lab B: T6 agree with one appeal round, appeal A1, then T5 stall(validators) ------------------
    t6 = send("T6", lambda: client.write_contract(address=B, function_name="agree", args=[], fees=fees(1)), fast=True)
    if "A1" not in S:
        st = tr.wait(t6, DECIDED + END, limit=1200)
        rec = {"decided_seen_as": st, "decided_seen_at": now()}
        if st in DECIDED:
            try:
                lc = rpc("gen_getTransactionLifecycle", [{"txId": t6}], timeout=10)
                did = int(lc.get("decisionId") or 1)
            except Exception as e:
                lc, did = {"_error": str(e)[:200]}, 1
            value, src = 20000, "fixed value above the quotes seen in research/gas-simulator-scenarios (Studio refunds surplus)"
            try:
                q = rpc("gen_estimateLatestAppealCharge", [{"txId": t6}], timeout=6)
                value, src = int(q["bond"]) + int(q.get("funding") or 0), "quote"
                rec["quote"] = q
            except Exception as e:
                rec["quote_error"] = str(e)[:200]
            try:
                a = client.appeal_transaction(transaction_id=t6, value=value, expected_decision_id=did)
                rec.update({"submitted_at": now(), "value": value, "value_source": src, "decision_id": did,
                            "lifecycle_before": lc, "returned": a if isinstance(a, str) else "0x" + bytes(a).hex()})
            except Exception as e:
                rec.update({"error": str(e)[:300], "at": now(), "value": value, "decision_id": did})
        S["A1"] = rec
        save(run)
        tr.tx[t6]["fast"] = False
    tr.wait(t6, END, limit=3000)
    send("T5", lambda: client.write_contract(address=B, function_name="stall", args=["validators"], fees=fees()))

    # wait for everything to end ----------------------------------------------------------------
    t0 = time.time()
    while time.time() - t0 < 3600:
        open_ = [t["label"] for t in tr.tx.values() if t["last"] not in END]
        if not open_:
            break
        time.sleep(5)
    tr.stop = True
    run["ended_at"] = now()
    run["requests"] = {"total": count["n"], "by_method": count["by"], "budget": BUDGET}
    run["open_at_end"] = [t["label"] for t in tr.tx.values() if t["last"] not in END]
    save(run)
    print("done", json.dumps(run["requests"]), "open:", run["open_at_end"], flush=True)


if __name__ == "__main__":
    main()
