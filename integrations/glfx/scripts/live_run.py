#!/usr/bin/env python3
"""
Live run of the FxOracle example contract on GenLayer studionet.

Deploys contracts/fx_oracle.py, sends real transactions (the validators fetch the real ECB,
Frankfurter and World Bank endpoints) and records every transaction hash, consensus result and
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
CONTRACT = "fx_oracle.py"
ROLE = "glfx"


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


def main():
    run = Run()
    a = run.deploy("deploy_fx_oracle")
    # a Friday fixing, cross rate through the euro
    run.write("record_usd_jpy_fri_27_nov", a, "record_rate", ["USD", "JPY", "2026-11-27", 0])
    run.read("rate_usd_jpy", a, "rate", ["USD", "JPY", "2026-11-27"])
    run.read("convert_2_5_usd_to_jpy", a, "convert", ["USD", "JPY", "2026-11-27", 2_500_000])
    # a Saturday has no fixing: must be refused, nothing stored
    run.write("record_eur_usd_sat_28_nov_refused", a, "record_rate", ["EUR", "USD", "2026-11-28", 0])
    run.read("rate_eur_usd_sat", a, "rate", ["EUR", "USD", "2026-11-28"])
    # a Sunday with a 3-day lookback resolves to Friday's fixing
    run.write("record_eur_usd_sun_29_nov_lookback_3", a, "record_rate", ["EUR", "USD", "2026-11-29", 3])
    run.read("rate_eur_usd_sun", a, "rate", ["EUR", "USD", "2026-11-29"])
    run.write("record_gbp_chf_mon_30_nov", a, "record_rate", ["GBP", "CHF", "2026-11-30", 0])
    run.read("rate_gbp_chf", a, "rate", ["GBP", "CHF", "2026-11-30"])
    # World Bank
    run.write("record_deu_inflation_2023", a, "record_indicator", ["DEU", "FP.CPI.TOTL.ZG", 2023])
    run.read("indicator_deu_inflation_2023", a, "indicator", ["DEU", "FP.CPI.TOTL.ZG", 2023])
    run.write("record_usa_gdp_2020", a, "record_indicator", ["USA", "NY.GDP.MKTP.CD", 2020])
    run.read("indicator_usa_gdp_2020", a, "indicator", ["USA", "NY.GDP.MKTP.CD", 2020])
    # a country code the Bank does not know: must be refused
    run.write("record_unknown_country_refused", a, "record_indicator", ["XXQ", "NY.GDP.MKTP.CD", 2020])
    run.read("indicator_unknown_country", a, "indicator", ["XXQ", "NY.GDP.MKTP.CD", 2020])
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
