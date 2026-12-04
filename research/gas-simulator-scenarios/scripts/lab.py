"""Shared helpers for the live scenario runs on GenLayer studionet.

The throw-away signing key lives OUTSIDE the repository (GLKIT_KEYS, default
~/.config/glkit/keys.json, role "glsim"). It is created on first use and never printed.
"""
import json
import os
import time
from datetime import datetime, timezone

import requests
from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
RUNS = os.path.join(DATA, "runs.json")
SCEN = os.path.join(DATA, "scenarios")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
RPC = "https://studio.genlayer.com/api"
ROLE = "glsim"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=6):
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
            j = r.json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:  # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            print("  rpc retry:", str(e)[:120], flush=True)
            time.sleep(5)


def get_tx(h):
    return rpc("eth_getTransactionByHash", [h])


def retry(fn, tries=6):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:120], flush=True)
            time.sleep(8)


class Lab:
    def __init__(self):
        self.runs = json.load(open(RUNS)) if os.path.exists(RUNS) else {"network": "studionet", "chain_id": 61999}
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[ROLE] = Account.create().key.hex()
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        self.acct = create_account(keys[ROLE])
        self.c = create_client(chain=studionet, account=self.acct)
        if self.runs.get("sender") != self.acct.address:
            self.c.fund_account(self.acct.address, 10 ** 21)
            self.runs["sender"] = self.acct.address
            self.save()

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        json.dump(self.runs, open(RUNS, "w"), indent=1)

    def done(self, name):
        p = os.path.join(SCEN, f"{name}.json")
        return json.load(open(p)) if os.path.exists(p) else None

    def fees(self, leader=100, validator=200, rotations=(0,), appeal_rounds=0):
        return self.c.estimate_transaction_fees({
            "leaderTimeunitsAllocation": leader,
            "validatorTimeunitsAllocation": validator,
            "rotations": list(rotations),
            "appealRounds": appeal_rounds,
        })

    def deploy(self, name, path):
        c = self.runs.setdefault("contracts", {})
        if name in c:
            return c[name]["address"]
        import hashlib
        src = open(path).read()
        h = retry(lambda: self.c.deploy_contract(code=src, args=[], fees=self.fees()))
        h = h if isinstance(h, str) else h.hex()
        r = self.wait(h, ("ACCEPTED", "FINALIZED"))
        addr = (r.get("data") or {}).get("contract_address") or r.get("to_address")
        c[name] = {"address": addr, "deploy_tx": h, "source": os.path.relpath(path, ROOT),
                   "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        self.save()
        return addr

    def parity(self, addr):
        return int(rpc("eth_getBalance", [addr, "latest"]), 16) % 2

    def set_parity(self, addr, want):
        """want: 0 even, 1 odd. Flips by funding 1 wei (studionet faucet)."""
        if self.parity(addr) != want:
            rpc("sim_fundAccount", [addr, 1])
        assert self.parity(addr) == want
        return want

    def quote(self, h, deadline_s=40):
        """Appeal quote from Studio (gen_estimateLatestAppealCharge), polled with short timeouts:
        the appeal window is only ~30 s and single RPC calls can take 5-15 s."""
        t0 = time.time()
        last = None
        while time.time() - t0 < deadline_s:
            try:
                r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "gen_estimateLatestAppealCharge",
                                             "params": [{"txId": h}]}, timeout=6).json()
                if isinstance(r.get("result"), dict):
                    return r["result"]
                last = r.get("error")
            except Exception as e:
                last = str(e)[:120]
            time.sleep(1)
        raise RuntimeError(f"no appeal quote: {last}")

    def appeal(self, h, decision_id, fallback_value=20000, quick=False):
        """Submit an appeal inside the ~30 s window. One quick quote attempt; if the RPC is too
        slow, submit with the decision id already seen and a value above any quote seen in these
        runs (Studio refunds the surplus and records it as surplusRefund)."""
        try:
            if quick:
                raise TimeoutError("skip quote")
            q = self.quote(h, deadline_s=8)
            value, did, src = int(q["bond"]) + int(q["funding"]), int(q["decisionId"]), "quote"
        except Exception:
            q, value, did, src = None, fallback_value, int(decision_id), "fixed value above every quote seen (quote skipped to save time)"
        t = self.c.appeal_transaction(transaction_id=h, value=value, expected_decision_id=did)
        return {"quote": q, "value": value, "value_source": src,
                "submitted": t if isinstance(t, str) else t.hex()}

    def send(self, address, fn, args, fees):
        h = retry(lambda: self.c.write_contract(address=address, function_name=fn, args=args, fees=fees))
        return h if isinstance(h, str) else h.hex()

    def status(self, h):
        """gen_getTransactionStatus: a ~0.3 s call (a full transaction fetch takes 3-17 s)."""
        return requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "gen_getTransactionStatus",
                                        "params": [h]}, timeout=10).json()["result"]

    def wait(self, h, statuses, timeout=3600, every=2, full=True):
        t0 = time.time()
        last = None
        while time.time() - t0 < timeout:
            try:
                st = self.status(h)
            except Exception:
                time.sleep(1)
                continue
            if st != last:
                print(f"  {h[:12]} {st} {now()}", flush=True)
                last = st
            if st in statuses:
                return get_tx(h) if full else {"hash": h, "status": st}
            time.sleep(every)
        raise TimeoutError(f"{h} still {last}")

    def point(self, name, try_name, h, meta):
        """data/scenarios/<name>.json for a retried scenario: which try qualified (no raw copy)."""
        os.makedirs(SCEN, exist_ok=True)
        json.dump({**meta, "name": name, "qualifying_try": try_name, "tx": h, "recorded_at": now()},
                  open(os.path.join(SCEN, f"{name}.json"), "w"), indent=1)

    def record(self, name, h, meta):
        tx = get_tx(h)
        os.makedirs(RAW, exist_ok=True)
        json.dump(tx, open(os.path.join(RAW, f"{name}.json"), "w"), indent=1)
        fa = (tx.get("data") or {}).get("fee_accounting") or {}
        cd = tx.get("consensus_data") or {}
        s = {
            **meta,
            "name": name,
            "tx": h,
            "recorded_at": now(),
            "status": tx.get("status"),
            "result_name": tx.get("result_name"),
            "appealed": tx.get("appealed"),
            "rounds": [c.get("consensus_round") for c in (tx.get("consensus_history") or {}).get("consensus_results") or []],
            "settlement_rounds": fa.get("settlement_rounds"),
            "votes_last_round": cd.get("votes"),
            "fees_distribution": fa.get("fees_distribution"),
            "appeal_bond_settlements": fa.get("appeal_bond_settlements"),
        }
        os.makedirs(SCEN, exist_ok=True)
        json.dump(s, open(os.path.join(SCEN, f"{name}.json"), "w"), indent=1)
        print(name, s["status"], s["result_name"], s["rounds"], json.dumps(s["settlement_rounds"]), flush=True)
        return tx
