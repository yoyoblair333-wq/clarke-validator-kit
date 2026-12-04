#!/usr/bin/env python3
"""Live probe on GenLayer studionet: how the most-used web endpoints behave when GenVM fetches them.

Plan (at most 57 studionet transactions; this run's actual count is in data/probe_run.json):
    1   deploy contracts/web_probe.py
    4   observe round A: every target once (plus a plain GET beside each rendered page, for status
        and headers), 12 per transaction, leader only fetches
    4   observe round B, about 5 minutes later
    30  agree: one transaction per endpoint; leader and validators fetch and vote on the raw bytes
    4   observe round C, about 40 minutes after A
    <=14 agree again at the digit-masked level, for the endpoints whose raw-level vote split

Paced: one transaction at a time, receipts polled every 6 s, JSON-RPC backoff on -32029 (the shared
300 requests/minute limit). Every endpoint is fetched a few dozen times at most over an hour.
Resumable: finished steps are skipped. The throw-away key lives outside the repository
(GLKIT_KEYS, default ~/.config/glkit/keys.json) under the role "webdeps-probe" and is never printed.

    python scripts/probe_live.py [--dry-run]
"""
import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from targets import TARGETS, AGREE_N  # noqa: E402

RPC = "https://studio.genlayer.com/api"
RUN = os.path.join(ROOT, "data", "probe_run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ROLE = "webdeps-probe"
BATCH = 12
TX_BUDGET = 57
MAX_ROTATIONS = 2     # a split vote may be retried by at most two new leaders (bounds the extra fetches)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rpc(method, params, tries=8):
    for i in range(tries):
        try:
            r = requests.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=60)
            j = r.json()
            if "error" in j:
                if j["error"].get("code") == -32029 or r.status_code == 429:
                    time.sleep(15 * (i + 1))
                    continue
                raise RuntimeError(str(j["error"])[:200])
            return j["result"]
        except (requests.RequestException, ValueError):
            time.sleep(10)
    raise RuntimeError(f"{method} failed after {tries} tries")


def observe_specs():
    """Every target, plus a plain GET of each rendered page (status and headers are only seen by GET)."""
    out = []
    for host, spec, _why in TARGETS:
        out.append({"host": host, "spec": spec, "role": "as_used"})
        if spec["m"] == "RENDER":
            out.append({"host": host, "spec": {"u": spec["u"], "m": "GET"}, "role": "headers"})
    return out


def summarise_tx(h):
    """The parts of a finished transaction this study uses."""
    t = rpc("eth_getTransactionByHash", [h])
    rounds = []
    for cr in (t.get("consensus_history") or {}).get("consensus_results") or []:
        lr = cr.get("leader_result") or []
        lr = lr[0] if isinstance(lr, list) and lr else (lr if isinstance(lr, dict) else {})
        rounds.append({
            "round": cr.get("consensus_round"),
            "leader": {"exec": lr.get("execution_result"), "s": lr.get("processing_time"),
                       "eq": lr.get("eq_outputs"), "nondet_disagree": lr.get("nondet_disagree")},
            "validators": [{"vote": v.get("vote"), "nondet_disagree": v.get("nondet_disagree"),
                            "s": v.get("processing_time"), "exec": v.get("execution_result")}
                           for v in cr.get("validator_results") or []],
        })
    return {"status": t.get("status"), "result_name": t.get("result_name"), "exec": t.get("txExecutionResultName"),
            "rounds": rounds, "created_at": t.get("created_at"), "to": t.get("to_address")}


class Run:
    def __init__(self, dry):
        self.dry = dry
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": []}
        if dry:
            return
        from eth_account import Account
        from genlayer_py import create_account, create_client
        from genlayer_py.chains import studionet
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        if ROLE not in keys:
            os.makedirs(os.path.dirname(KEYS), exist_ok=True)
            keys[ROLE] = Account.create().key.hex()
            json.dump(keys, open(KEYS, "w"))
            os.chmod(KEYS, 0o600)
        acct = create_account(keys[ROLE])
        self.c = create_client(chain=studionet, account=acct)
        if self.d.get("sender") != acct.address:
            try:
                self.c.fund_account(acct.address, 10 ** 20)
            except Exception as e:
                print("fund:", str(e)[:80])
            self.d["sender"] = acct.address
            self.save()

    def save(self):
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        tmp = RUN + ".tmp"
        json.dump(self.d, open(tmp, "w"), indent=1)
        os.replace(tmp, RUN)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def n_tx(self):
        return sum(1 for s in self.d["steps"] if s.get("tx"))

    def send(self, name, fn, extra):
        s = self.done(name)
        if s:
            return s
        if self.n_tx() >= TX_BUDGET:
            raise SystemExit(f"transaction budget {TX_BUDGET} reached")
        if self.dry:
            print("would send", name, json.dumps(extra)[:160])
            return {"name": name, "dry": True}
        h = None
        for i in range(6):
            try:
                h = fn()
                break
            except Exception as e:
                print("  retry send:", str(e)[:100], flush=True)
                time.sleep(15 * (i + 1))
        h = h if isinstance(h, str) else h.hex()
        t0 = time.time()
        while True:
            time.sleep(6)
            t = rpc("eth_getTransactionByHash", [h])
            if t.get("status") in ("ACCEPTED", "FINALIZED", "UNDETERMINED", "CANCELED", "LEADER_TIMEOUT",
                                   "VALIDATORS_TIMEOUT"):
                break
            if time.time() - t0 > 1500:
                break
        step = {"name": name, "tx": h, "sent_at": now(), "waited_s": round(time.time() - t0)}
        step.update(extra)
        step["receipt"] = summarise_tx(h)
        self.d["steps"].append(step)
        self.save()
        r = step["receipt"]
        votes = [v["vote"] for v in (r["rounds"][-1]["validators"] if r["rounds"] else [])]
        print(f"{name}: {r['status']} {r['result_name']} rounds={len(r['rounds'])} votes={votes}", flush=True)
        return step

    def deploy(self):
        src = open(os.path.join(ROOT, "contracts", "web_probe.py")).read()
        s = self.send("deploy", lambda: self.c.deploy_contract(code=src, args=[], fees=self.c.estimate_transaction_fees()),
                      {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})
        if self.dry:
            return "0xDRY"
        if not s.get("address"):
            s["address"] = s["receipt"]["to"]
            if not s["address"]:
                r = dict(self.c.get_transaction(transaction_hash=s["tx"]))
                s["address"] = (r.get("data") or {}).get("contract_address") or r.get("to_address")
            self.save()
        return s["address"]

    def write(self, name, address, fn, args, extra):
        return self.send(name, lambda: self.c.write_contract(
            address=address, function_name=fn, args=args, consensus_max_rotations=MAX_ROTATIONS,
            fees=self.c.estimate_transaction_fees()),
                         dict(extra, method=fn))


def observe_round(run, addr, tag):
    specs = observe_specs()
    for i in range(0, len(specs), BATCH):
        chunk = specs[i:i + BATCH]
        run.write(f"observe_{tag}_{i // BATCH}", addr, "observe",
                  [f"{tag}{i // BATCH}", json.dumps([c["spec"] for c in chunk])],
                  {"round": tag, "items": [{"host": c["host"], "role": c["role"], "m": c["spec"]["m"]} for c in chunk]})


def agree_split(step):
    """True when an agree transaction did not end with every non-idle validator agreeing in one round."""
    r = step.get("receipt") or {}
    if len(r.get("rounds") or []) != 1:
        return True
    return any(v["vote"] not in ("agree", "idle") for v in r["rounds"][0]["validators"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    run = Run(a.dry_run)
    addr = run.deploy()
    observe_round(run, addr, "A")
    a_end = time.time()
    if not run.done("observe_B_0") and not a.dry_run:
        time.sleep(max(0, 300 - (time.time() - a_end)))
    observe_round(run, addr, "B")
    t_a = run.done("observe_A_0")
    for host, spec, _why in TARGETS[:AGREE_N]:
        run.write(f"agree_raw_{host}", addr, "agree", [host, json.dumps(spec), "raw"],
                  {"host": host, "level": "raw", "m": spec["m"]})
    if t_a and not a.dry_run and not run.done("observe_C_0"):
        started = datetime.strptime(t_a["sent_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        time.sleep(max(0, started + 2400 - time.time()))
    observe_round(run, addr, "C")
    follow = [h for h, s, _ in TARGETS[:AGREE_N] if run.done(f"agree_raw_{h}") and agree_split(run.done(f"agree_raw_{h}"))]
    for host in follow[:14]:
        spec = next(s for h, s, _ in TARGETS if h == host)
        run.write(f"agree_mask_{host}", addr, "agree", [host, json.dumps(spec), "mask"],
                  {"host": host, "level": "mask", "m": spec["m"]})
    run.d["finished_at"] = now()
    run.d["transactions"] = run.n_tx()
    if not a.dry_run:
        try:
            run.d["stored_runs"] = run.c.read_contract(address=addr, function_name="get_runs", args=[])
            run.d["stored_agrees"] = run.c.read_contract(address=addr, function_name="get_agrees", args=[])
        except Exception as e:
            run.d["read_error"] = str(e)[:200]
    run.save()
    print("done:", run.n_tx(), "transactions")


if __name__ == "__main__":
    main()
