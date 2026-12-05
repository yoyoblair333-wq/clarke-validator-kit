"""Studionet helpers for the deep-appeal-paths live arm.

Throw-away keys live OUTSIDE the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json) under
the roles deep-appeal-sender, deep-appeal-funder-a and deep-appeal-funder-b. They are created on
first use and never printed. Every signed transaction (deploy, write, appeal) is counted in
data/budget.json; the runner refuses to send past the hard cap frozen in prereg/plan.json.
Saved records are scrubbed: every validator node_config block is reduced to its address.
"""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
SCEN = os.path.join(DATA, "scenarios")
RUNS = os.path.join(DATA, "runs.json")
BUDGET = os.path.join(DATA, "budget.json")
PLAN = json.load(open(os.path.join(ROOT, "prereg", "plan.json")))
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
RPC = "https://studio.genlayer.com/api"
ROLES = ("deep-appeal-sender", "deep-appeal-funder-a", "deep-appeal-funder-b")
HARD_CAP = int(PLAN["budget"]["hard_cap_signed_transactions"])


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=6, timeout=60):
    for i in range(tries):
        try:
            j = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                              timeout=timeout).json()
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j["result"]
        except Exception as e:  # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            print("  rpc retry:", str(e)[:120], flush=True)
            time.sleep(5)


def scrub(obj):
    """Reduce validator configuration blocks to their address (no models, endpoints or key names)."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "node_config" and isinstance(v, dict):
                out[k] = {"address": v.get("address")}
            elif k == "leader_timeout_validators" and isinstance(v, list):
                out[k] = [{"address": x.get("address")} if isinstance(x, dict) else x for x in v]
            elif isinstance(v, dict) and ("plugin_config" in v or "api_key_env_var" in v or "provider" in v and "model" in v):
                out[k] = {"address": v.get("address")} if "address" in v else "[validator config removed]"
            else:
                out[k] = scrub(v)
        return out
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    return obj


SCRUB_KEY = re.compile(r"(model|provider|plugin|token_usage|tokens?_(in|out|used)|usage)", re.I)
SCRUB_TOKENS = set(json.load(open(os.path.join(ROOT, "prereg", "scrub_token_hashes.json")))["sha256"])


def _names_provider(text):
    return any(hashlib.sha256(t.encode()).hexdigest() in SCRUB_TOKENS for t in re.findall(r"[a-z0-9]+", str(text).lower()))


def scrub_deep(obj):
    """Second pass: drop any remaining key that names a model, provider, plugin or per-model token
    usage, and blank any string that names a model provider."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if SCRUB_KEY.search(str(k)) or _names_provider(k):
                continue
            out[k] = scrub_deep(v)
        return out
    if isinstance(obj, list):
        return [scrub_deep(x) for x in obj]
    if isinstance(obj, str) and _names_provider(obj):
        return "[removed]"
    return obj


def get_tx(h):
    return scrub_deep(scrub(rpc("eth_getTransactionByHash", [h])))


class Budget:
    def __init__(self):
        self.b = json.load(open(BUDGET)) if os.path.exists(BUDGET) else {"signed": [], "faucet_calls": 0}

    def spend(self, kind, label):
        if len(self.b["signed"]) >= HARD_CAP:
            raise SystemExit(f"hard cap of {HARD_CAP} signed transactions reached; stopping")
        self.b["signed"].append({"kind": kind, "label": label, "at": now()})
        self.save()

    def faucet(self):
        self.b["faucet_calls"] += 1
        self.save()

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        json.dump(self.b, open(BUDGET, "w"), indent=1)


class Lab:
    def __init__(self):
        from eth_account import Account
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        self.runs = json.load(open(RUNS)) if os.path.exists(RUNS) else {"network": "studionet", "chain_id": 61999}
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        changed = False
        for role in ROLES:
            if role not in keys:
                keys[role] = Account.create().key.hex()
                changed = True
        if changed:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        self.budget = Budget()
        self.accts = {r: create_account(keys[r]) for r in ROLES}
        self.clients = {r: create_client(chain=studionet, account=a) for r, a in self.accts.items()}
        self.c = self.clients["deep-appeal-sender"]
        ids = self.runs.setdefault("accounts", {})
        for r, a in self.accts.items():
            if ids.get(r) != a.address:
                self.c.fund_account(a.address, 10 ** 21)
                self.budget.faucet()
                ids[r] = a.address
        self.save()

    def addr(self, role):
        return self.accts[role].address

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        json.dump(self.runs, open(RUNS, "w"), indent=1)

    def done(self, name):
        p = os.path.join(SCEN, f"{name}.json")
        return json.load(open(p)) if os.path.exists(p) else None

    def fees(self, leader, validator, rotations, appeal_rounds):
        return self.c.estimate_transaction_fees({
            "leaderTimeunitsAllocation": leader, "validatorTimeunitsAllocation": validator,
            "rotations": list(rotations), "appealRounds": appeal_rounds})

    def deploy(self, name, path):
        import hashlib
        c = self.runs.setdefault("contracts", {})
        if name in c:
            return c[name]["address"]
        src = open(path).read()
        self.budget.spend("deploy", name)
        h = self.c.deploy_contract(code=src, args=[], fees=self.fees(100, 200, (0,), 0))
        h = h if isinstance(h, str) else h.hex()
        r = self.wait(h, ("ACCEPTED", "FINALIZED"))
        addr = (r.get("data") or {}).get("contract_address") or r.get("to_address")
        c[name] = {"address": addr, "deploy_tx": h, "source": os.path.relpath(path, ROOT),
                   "source_sha256": hashlib.sha256(src.encode()).hexdigest()}
        self.save()
        return addr

    def switch(self, key):
        """A fresh address whose balance parity is a scenario switch (no key exists for it)."""
        from eth_account import Account
        s = self.runs.setdefault("switches", {})
        if key not in s:
            s[key] = Account.create().address
            self.save()
        return s[key]

    def parity(self, addr):
        return int(rpc("eth_getBalance", [addr, "latest"]), 16) % 2

    def set_parity(self, addr, want):
        if self.parity(addr) != want:
            rpc("sim_fundAccount", [addr, 1])
            self.budget.faucet()
        assert self.parity(addr) == want
        return want

    def status(self, h):
        return requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "gen_getTransactionStatus",
                                        "params": [h]}, timeout=10).json()["result"]

    def quote(self, h, timeout=6):
        """One gen_estimateLatestAppealCharge call; None when not appealable or too slow."""
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "gen_estimateLatestAppealCharge",
                                         "params": [{"txId": h}]}, timeout=timeout).json()
            return r.get("result") if isinstance(r.get("result"), dict) else None
        except Exception:
            return None

    def wait(self, h, statuses, timeout=3600, every=1.0, full=True):
        t0, last = time.time(), None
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

    def wait_decision(self, h, decision_id, timeout=3600):
        """Poll the appeal quote until it names `decision_id` (a later decision of the same
        transaction becomes appealable), or the transaction finalizes."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            q = self.quote(h)
            if q and int(q.get("decisionId") or 0) == decision_id:
                return q
            try:
                if self.status(h) in ("FINALIZED", "CANCELED"):
                    return None
            except Exception:
                pass
            time.sleep(1)
        return None

    def send(self, role, address, fn, args, fees, label):
        self.budget.spend("write", label)
        h = self.clients[role].write_contract(address=address, function_name=fn, args=args, fees=fees)
        return h if isinstance(h, str) else h.hex()

    def appeal(self, role, h, decision_id, value, label):
        """Submit an appeal from `role`. The value is at least the quoted bond + funding when a
        quote is in hand, otherwise a fixed over-payment (Studio refunds the surplus)."""
        self.budget.spend("appeal", label)
        t0 = time.time()
        try:
            t = self.clients[role].appeal_transaction(transaction_id=h, value=int(value),
                                                     expected_decision_id=int(decision_id))
            return {"submitted": t if isinstance(t, str) else t.hex(), "role": role,
                    "appealer": self.addr(role), "decision_id": int(decision_id), "value": int(value),
                    "seconds": round(time.time() - t0, 1), "at": now()}
        except Exception as e:  # a refusal is a result, recorded verbatim
            return {"refused": str(e)[:400], "role": role, "appealer": self.addr(role),
                    "decision_id": int(decision_id), "value": int(value), "at": now()}

    def record(self, name, h, meta):
        tx = get_tx(h)
        os.makedirs(RAW, exist_ok=True)
        json.dump(tx, open(os.path.join(RAW, f"{name}.json"), "w"), indent=1)
        fa = (tx.get("data") or {}).get("fee_accounting") or {}
        s = {**meta, "name": name, "tx": h, "recorded_at": now(), "status": tx.get("status"),
             "result_name": tx.get("result_name"),
             "rounds": [c.get("consensus_round") for c in (tx.get("consensus_history") or {}).get("consensus_results") or []],
             "settlement_rounds": fa.get("settlement_rounds"),
             "appeal_bond_settlements": fa.get("appeal_bond_settlements")}
        os.makedirs(SCEN, exist_ok=True)
        json.dump(s, open(os.path.join(SCEN, f"{name}.json"), "w"), indent=1)
        print(name, s["status"], s["rounds"], flush=True)
        return tx, s
