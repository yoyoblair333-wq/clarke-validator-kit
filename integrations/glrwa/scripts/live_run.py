#!/usr/bin/env python3
"""
Live run of the ReserveCovenant example contract on GenLayer studionet.

Deploys contracts/reserve_covenant.py, sends real transactions (the validators fetch the issuers'
real reserve and attestation endpoints) and records every transaction hash, consensus result and
read in docs/live/run.json. Resumable: finished steps are skipped.

    python scripts/live_run.py

Needs genlayer-py >= 0.19. The throw-away signing key is created on first run and kept OUTSIDE
the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json). It is never printed.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = "reserve_covenant.py"
ROLE = "glrwa"


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                      # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            limited = "-32029" in str(e) or "rate" in str(e).lower()
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(30 * (i + 1) if limited else 10)


class Run:
    def __init__(self):
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": []}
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
        json.dump(self.d, open(RUN, "w"), indent=1)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, send, extra):
        s = self.done(name)
        if s:
            return s
        h = retry(send)
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: self.c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=5000, retries=120)))
        step = {"name": name, "tx": h, "at": now(), "result": str(r.get("result_name") or r.get("result"))}
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            step["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if step["execution"] != "SUCCESS" and res is not None:
                step["error"] = json.dumps(res, default=str)[:300]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                step["returned"] = str(res["payload"].get("readable"))[:1500]      # the method's return value
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
        time.sleep(3)                               # pace: studionet is shared (300 req/min)
        print(name, step["result"], step.get("execution"), step.get("votes"), step.get("error", ""), flush=True)
        return step

    def deploy(self, name):
        src = open(os.path.join(ROOT, "contracts", CONTRACT)).read()
        return self._send(name, lambda: self.c.deploy_contract(
            code=src, args=[], fees=self.c.estimate_transaction_fees()),
            {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})["address"]

    def write(self, name, address, fn, args):
        return self._send(name, lambda: self.c.write_contract(
            address=address, function_name=fn, args=args, fees=self.c.estimate_transaction_fees()),
            {"method": fn, "args": args})

    def read(self, name, address, fn, args):
        try:
            v = retry(lambda: self.c.read_contract(address=address, function_name=fn, args=args), tries=3)
            v = json.loads(json.dumps(v, default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": fn, "args": args, "value": v}]
        self.save()
        print("read", name, json.dumps(v)[:300], flush=True)
        return v


def watch(run, a, name, source, min_bps, max_age):
    """Create a covenant and refresh it once. The id comes from the watch transaction's return value."""
    s = run.write("watch_" + name, a, "watch", [source, min_bps, max_age])
    cid = int(s["returned"])
    run.write("refresh_" + name, a, "refresh", [cid])
    run.read("covenant_" + name, a, "covenant", [cid])
    run.read("is_healthy_" + name, a, "is_healthy", [cid])
    return cid


def main():
    run = Run()
    a = run.deploy("deploy_reserve_covenant")
    # Tether: the current quarterly ISAE 3000R figures (BDO), three rules on the same report
    t_ok = watch(run, a, "tether_1to1_120d", "tether-usdt", 10000, 120)
    watch(run, a, "tether_105pct_120d", "tether-usdt", 10500, 120)
    watch(run, a, "tether_1to1_60d", "tether-usdt", 10000, 60)
    run.write("index_tether_attestations", a, "index_attestations", ["tether-usdt"])
    run.read("attestation_index_tether", a, "attestation_index", ["tether-usdt"])
    run.write("audit_tether_2026q3", a, "audit", [t_ok, "2026-09-30"])
    run.write("audit_tether_2026q2_pdf_only", a, "audit", [t_ok, "2026-06-30"])        # expected: reverts (PDF-only)
    # Superstate USTB / USCC: daily NAV rows, latest settled row and dated past rows
    u = watch(run, a, "ustb_1to1_3d", "superstate-ustb", 10000, 3)
    run.write("audit_ustb_2026_11_30", a, "audit", [u, "2026-11-30"])
    run.write("audit_ustb_2025_12_31", a, "audit", [u, "2025-12-31"])                 # historical: stale under a 3-day rule
    watch(run, a, "uscc_1to1_7d", "superstate-uscc", 10000, 7)
    # Hashnote USYC: daily on-chain price rounds, rolling window
    h = watch(run, a, "usyc_99_9pct_3d", "hashnote-usyc", 9990, 3)
    run.write("audit_usyc_2026_11_16", a, "audit", [h, "2026-11-16"])
    run.write("audit_usyc_2026_11_26_holiday", a, "audit", [h, "2026-11-26"])        # expected: found False
    run.write("audit_usyc_2026_09_01_aged_out", a, "audit", [h, "2026-09-01"])       # expected: reverts (unknown)
    # TrueUSD: live real-time attestation feed
    watch(run, a, "tusd_1to1_1d", "trueusd-tusd", 10000, 1)
    watch(run, a, "tusd_102pct_1d", "trueusd-tusd", 10200, 1)
    run.read("covenant_count", a, "covenant_count", [])
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
