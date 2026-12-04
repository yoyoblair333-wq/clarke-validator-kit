#!/usr/bin/env python3
"""
Live run of the EdgarCovenants example contract on GenLayer studionet.

Deploys contracts/edgar_covenants.py, sends real transactions (the validators fetch the real SEC
EDGAR submissions and XBRL endpoints) and records every transaction hash, consensus result and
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
CONTRACT = "edgar_covenants.py"
ROLE = "gledgar"
BEN = "0x000000000000000000000000000000000000bEEF"     # a placeholder beneficiary; no tokens move


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry(fn, tries=8):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:                      # studionet RPC hiccups are transient
            if i == tries - 1:
                raise
            print("  retry:", str(e)[:90], flush=True)
            time.sleep(10)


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
                step["returned"] = str(res["payload"].get("readable"))[:500]      # the method's return value
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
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


def covenant(run, a, name, method, args):
    """Add a covenant and settle it. The id comes from the add transaction's return value."""
    s = run.write("add_" + name, a, method, args)
    cid = int(s["returned"])
    run.write("settle_" + name, a, "settle", [cid])
    run.read("covenant_" + name, a, "covenant", [cid])
    return cid


def main():
    run = Run()
    a = run.deploy("deploy_edgar_covenants")
    # one filing by accession number: Apple's fiscal 2026 10-K
    run.write("verify_aapl_10k_2026", a, "verify_filing", ["320193", "0000320193-26-000026"])
    run.read("filing_aapl_10k_2026", a, "filing", ["320193", "0000320193-26-000026"])
    # an accession from 2014: only on Apple's older index page, so a second request is needed
    run.write("verify_aapl_10k_2014_older_page", a, "verify_filing", ["320193", "0001193125-14-383437"])
    # another company's accession is not in Apple's index: answered, not stored
    run.write("verify_wrong_company_not_found", a, "verify_filing", ["320193", "0000716634-26-000005"])
    run.read("filing_wrong_company", a, "filing", ["320193", "0000716634-26-000005"])
    F, X = "add_filing_covenant", "add_metric_covenant"
    covenant(run, a, "aapl_10k_by_2026_11_25", F, ["320193", "10-K", "2026-09-27", "2026-11-25", "", BEN])
    covenant(run, a, "aapl_8k_item_2_02_oct_nov", F, ["320193", "8-K", "2026-10-01", "2026-11-30", "2.02", BEN])
    covenant(run, a, "aapl_10k_amendment_2026", F, ["320193", "10-K/A", "2026-01-01", "2026-11-30", "", BEN])
    covenant(run, a, "rdi_10k_by_2026_03_16", F, ["716634", "10-K", "2026-01-01", "2026-03-16", "", BEN])
    covenant(run, a, "rdi_10k_by_2026_04_15", F, ["716634", "10-K", "2026-01-01", "2026-04-15", "", BEN])
    covenant(run, a, "aapl_fy26_revenue_ge_450bn", X, ["320193", "us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax",
                                                       "USD", "2025-09-28", "2026-09-26", "2026-11-30", ">=",
                                                       450_000_000_000 * 10 ** 6, "first", BEN])
    covenant(run, a, "aapl_fy25_diluted_eps_ge_8", X, ["320193", "us-gaap", "EarningsPerShareDiluted", "USD/shares",
                                                       "2024-09-29", "2025-09-27", "2026-11-30", ">=", 8_000_000, "first", BEN])
    covenant(run, a, "rdi_2011_revenue_ge_250m_first", X, ["716634", "us-gaap", "Revenues", "USD", "2011-01-01", "2011-12-31",
                                                          "2026-11-30", ">=", 250_000_000 * 10 ** 6, "first", BEN])
    covenant(run, a, "rdi_2011_revenue_ge_250m_latest", X, ["716634", "us-gaap", "Revenues", "USD", "2011-01-01", "2011-12-31",
                                                           "2026-11-30", ">=", 250_000_000 * 10 ** 6, "latest", BEN])
    # a deadline inside the settle window must be refused without reading EDGAR
    today = datetime.now(timezone.utc).date().isoformat()
    s = run.write("add_too_early", a, F, ["320193", "10-K", "2026-09-27", today, "", BEN])
    run.write("settle_too_early_refused", a, "settle", [int(s["returned"])])
    run.read("covenant_count", a, "covenant_count", [])
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
