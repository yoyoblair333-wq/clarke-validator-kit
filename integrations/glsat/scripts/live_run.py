#!/usr/bin/env python3
"""
Live run of the ParametricCropInsurance example contract on GenLayer studionet.

Deploys contracts/crop_insurance.py and replays eight real seasons as insurance policies: four
documented droughts or floods and four normal seasons. The validators fetch NASA POWER, ERA5 (Open-
Meteo), MODIS (ORNL DAAC) and NOAA GHCN-Daily themselves; nothing is mocked. Every transaction hash,
consensus result, return value, read and GEN balance is recorded in docs/live/run.json.
Resumable: finished steps are skipped.

    python scripts/live_run.py

Needs genlayer-py >= 0.19. Two throw-away signing keys (insurer and insured) are created on first
run and kept OUTSIDE the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json). They are never
printed.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone

from eth_account import Account
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "docs", "live", "run.json")
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
CONTRACT = "crop_insurance.py"
ROLES = ("glsat_insurer", "glsat_insured")
GEN = 10 ** 18
COVER, PREMIUM = GEN, GEN // 10
SALE_ENDS, VOID_AFTER = "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z"

# Real seasons replayed as policies. Thresholds: drought = 50% of the 2010-2024 mean of the index
# for that window, flood = 200%, rounded down to 5 mm (see README, "How the thresholds were set").
CASES = [
    # name,               peril,     lat_e4,  lon_e4,  start,        end,          threshold, expected
    ("illinois_2012",     "drought", 397000, -893000, "2012-06-01", "2012-07-31", 11000, "paid"),
    ("illinois_2014",     "drought", 397000, -893000, "2014-06-01", "2014-07-31", 11000, "no_claim"),
    ("zambia_2024",       "drought", -168000, 269500, "2024-01-15", "2024-03-15", 18500, "paid"),
    ("zambia_2023",       "drought", -168000, 269500, "2023-01-15", "2023-03-15", 18500, "no_claim"),
    ("kenya_2022",        "drought", 23300, 379900, "2022-10-01", "2022-12-31", 8500, "paid"),
    ("kenya_2021",        "drought", 23300, 379900, "2021-10-01", "2021-12-31", 8500, "unknown"),
    ("pakistan_2022",     "flood",   267300, 677800, "2022-08-01", "2022-08-31", 24500, "paid"),
    ("pakistan_2021",     "flood",   267300, 677800, "2021-08-01", "2021-08-31", 24500, "no_claim"),
]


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
        self.d = json.load(open(RUN)) if os.path.exists(RUN) else {"network": "studionet", "steps": [], "reads": [],
                                                                  "balances": []}
        keys = json.load(open(KEYS)) if os.path.exists(KEYS) else {}
        for role in ROLES:
            if role not in keys:
                os.makedirs(os.path.dirname(KEYS), exist_ok=True)
                keys[role] = Account.create().key.hex()
                json.dump(keys, open(KEYS, "w"))
                os.chmod(KEYS, 0o600)
        self.c = {}
        for role in ROLES:
            acct = create_account(keys[role])
            self.c[role] = create_client(chain=studionet, account=acct)
            if self.d.get(role) != acct.address:
                try:
                    self.c[role].fund_account(acct.address, 10 ** 20)
                except Exception as e:
                    print("fund:", str(e)[:80])
                self.d[role] = acct.address
                self.save()

    def save(self):
        os.makedirs(os.path.dirname(RUN), exist_ok=True)
        json.dump(self.d, open(RUN, "w"), indent=1)

    def done(self, name):
        return next((s for s in self.d["steps"] if s["name"] == name), None)

    def _send(self, name, role, send, extra):
        s = self.done(name)
        if s:
            return s
        c = self.c[role]
        h = retry(lambda: send(c))
        h = h if isinstance(h, str) else h.hex()
        r = dict(retry(lambda: c.wait_for_transaction_receipt(
            transaction_hash=h, wait_until="decided", interval=5000, retries=160)))
        step = {"name": name, "from": role, "tx": h, "at": now(), "result": str(r.get("result_name") or r.get("result"))}
        cd = r.get("consensus_data") or {}
        leader = cd.get("leader_receipt")
        leader = leader[0] if isinstance(leader, list) and leader else leader
        if isinstance(leader, dict):
            step["execution"] = str(leader.get("execution_result"))
            res = leader.get("result")
            if step["execution"] != "SUCCESS" and res is not None:
                step["error"] = json.dumps(res, default=str)[:600]
            elif isinstance(res, dict) and isinstance(res.get("payload"), dict):
                step["returned"] = str(res["payload"].get("readable"))[:1500]      # the method's return value
        votes = cd.get("votes")
        if isinstance(votes, dict):
            step["votes"] = sorted(str(v) for v in votes.values())
        step["address"] = (r.get("data") or {}).get("contract_address") or r.get("recipient") or r.get("to_address")
        step.update(extra)
        self.d["steps"].append(step)
        self.save()
        print(name, step["result"], step.get("execution"), step.get("votes"), step.get("error", "")[:200], flush=True)
        time.sleep(2)                                # the network is shared: pace the run
        return step

    def deploy(self, name):
        src = open(os.path.join(ROOT, "contracts", CONTRACT)).read()
        return self._send(name, ROLES[0], lambda c: c.deploy_contract(
            code=src, args=[], fees=c.estimate_transaction_fees()),
            {"source_sha256": hashlib.sha256(src.encode()).hexdigest()})["address"]

    def write(self, name, address, fn, args, value=0, role=ROLES[0]):
        extra = {"method": fn, "args": args}
        if value:
            extra["value"] = value
        return self._send(name, role, lambda c: c.write_contract(
            address=address, function_name=fn, args=args, value=value, fees=c.estimate_transaction_fees()), extra)

    def read(self, name, address, fn, args):
        try:
            v = retry(lambda: self.c[ROLES[0]].read_contract(address=address, function_name=fn, args=args), tries=3)
            v = json.loads(json.dumps(v, default=str))
        except Exception as e:
            v = {"read_error": str(e)[:200]}
        self.d["reads"] = [x for x in self.d["reads"] if x["name"] != name] + [
            {"name": name, "at": now(), "method": fn, "args": args, "value": v}]
        self.save()
        print("read", name, json.dumps(v)[:300], flush=True)
        return v

    def balances(self, label):
        """GEN balances of the two accounts, as the studionet RPC reports them."""
        if any(b["label"] == label for b in self.d["balances"]):
            return
        row = {"label": label, "at": now()}
        for role in ROLES:
            try:
                row[role] = int(retry(lambda: self.c[role].get_balance(self.d[role]), tries=3))
            except Exception as e:
                row[role] = "error: " + str(e)[:100]
        self.d["balances"].append(row)
        self.save()
        print("balances", label, row, flush=True)


def main():
    run = Run()
    a = run.deploy("deploy_crop_insurance")
    insured = run.d[ROLES[1]]
    if "void_after_kenya_2021" not in run.d:        # short sale and void windows so the run can show void()
        t = datetime.now(timezone.utc)
        run.d["sale_ends_kenya_2021"] = (t + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        run.d["void_after_kenya_2021"] = (t + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        run.save()
    run.balances("start")
    ids = {}
    for name, peril, lat, lon, start, end, thr, _ in CASES:
        se, va = SALE_ENDS, VOID_AFTER
        if name == "kenya_2021":
            se, va = run.d["sale_ends_kenya_2021"], run.d["void_after_kenya_2021"]
        s = run.write(f"create_{name}", a, "create_policy",
                      [insured, peril, lat, lon, start, end, thr, 5000, PREMIUM, se, va], value=COVER)
        ids[name] = int(s["returned"])
        run.write(f"pay_premium_{name}", a, "pay_premium", [ids[name]], value=PREMIUM, role=ROLES[1])
    run.balances("after_premiums")
    for name, *_ in CASES:
        run.write(f"settle_{name}", a, "settle", [ids[name]])
        run.read(f"policy_{name}", a, "policy", [ids[name]])
    run.balances("after_settlements")
    # refusals: a settled policy cannot settle twice; a window whose data is not final yet is refused
    run.write("settle_illinois_2012_again_refused", a, "settle", [ids["illinois_2012"]])
    run.write("record_rain_not_final_refused", a, "record_rain", [397000, -893000, "2026-07-01", "2026-08-31"])
    # an insurer can withdraw an offer nobody has paid for
    s = run.write("create_offer_to_cancel", a, "create_policy",
                  [insured, "drought", 397000, -893000, "2027-06-01", "2027-07-31", 11000, 5000, PREMIUM,
                   "2027-05-31T00:00:00Z", "2028-06-30T00:00:00Z"], value=COVER)
    run.write("cancel_offer", a, "cancel", [int(s["returned"])])
    # satellite vegetation and a rain gauge for the Illinois case
    run.write("record_ndvi_illinois_2012", a, "record_ndvi", [397000, -893000, "2012-07-01", "2012-08-31"])
    run.write("record_ndvi_illinois_2014", a, "record_ndvi", [397000, -893000, "2014-07-01", "2014-08-31"])
    run.write("record_station_springfield_2012", a, "record_station", ["USW00093822", "2012-06-01", "2012-07-31"])
    for k in ("rain|397000|-893000|2012-06-01|2012-07-31", "ndvi|397000|-893000|2012-07-01|2012-08-31",
              "ndvi|397000|-893000|2014-07-01|2014-08-31", "station|USW00093822|2012-06-01|2012-07-31",
              "rain|23300|379900|2021-10-01|2021-12-31"):
        run.read("reading_" + k.replace("|", "_"), a, "reading", [k])
    # the Kenya 2021 policy could not be settled (sources disagree): after void_after the premium goes back
    wait = (datetime.fromisoformat(run.d["void_after_kenya_2021"].replace("Z", "+00:00")) - datetime.now(timezone.utc)).total_seconds()
    if wait > 0 and not run.done("void_kenya_2021"):
        print(f"waiting {int(wait) + 30}s for void_after", flush=True)
        time.sleep(wait + 30)
    run.write("void_kenya_2021", a, "void", [ids["kenya_2021"]])
    run.read("policy_kenya_2021_after_void", a, "policy", [ids["kenya_2021"]])
    run.read("policy_count", a, "policy_count", [])
    run.balances("end")
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
