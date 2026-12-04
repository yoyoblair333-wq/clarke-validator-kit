#!/usr/bin/env python3
"""
Live run of the IndexedClauses example contract on GenLayer studionet.

Deploys contracts/indexed_clauses.py and settles real clauses on official statistics: CPI-indexed
payments (BLS, Statistics Canada), euro-area inflation and unemployment triggers (ECB, with its
publication history), US unemployment and payrolls (BLS) and a World Bank indicator. The
validators fetch the agencies' data themselves; nothing is mocked. Every transaction hash,
consensus result, return value, read and GEN balance is recorded in docs/live/run.json.
Resumable: finished steps are skipped.

    python scripts/live_run.py

Needs genlayer-py >= 0.19. Two throw-away signing keys (payer and payee) are created on first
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
CONTRACT = "indexed_clauses.py"
ROLES = ("glgov_payer", "glgov_payee")
GEN = 10 ** 18
AS_OF, VOID_AFTER = "2026-12-01", "2027-06-30"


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
            transaction_hash=h, wait_until="decided", interval=4000, retries=60)))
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
    a = run.deploy("deploy_indexed_clauses")
    payee = run.d[ROLES[1]]
    run.balances("start")

    def clause(name, method, args, value, settle=True):
        s = run.write("create_" + name, a, method, [payee] + args, value=value)
        cid = int(s["returned"])
        if settle:
            run.write("settle_" + name, a, "settle", [cid])
            run.read("clause_" + name, a, "clause", [cid])
        return cid

    IX, TR = "create_indexed_payment", "create_trigger"
    cap = GEN * 11 // 10
    # 1 GEN indexed to US CPI-U (BLS, not seasonally adjusted), Sep 2024 -> Sep 2025, first release
    clause("cpi_us_sep24_sep25", IX, ["bls:CUUR0000SA0", "2024-09", "2025-09", GEN, "first", AS_OF, VOID_AFTER], cap)
    # the same clause over October: BLS never published October 2025 CPI -> void, deposit returned
    clause("cpi_us_oct24_oct25", IX, ["bls:CUUR0000SA0", "2024-10", "2025-10", GEN, "first", AS_OF, VOID_AFTER], cap)
    # Canada CPI (Statistics Canada vector 41690973), Jun 2024 -> Jun 2025, first release proven by release time
    clause("cpi_ca_jun24_jun25", IX, ["statcan:41690973", "2024-06", "2025-06", GEN, "first", AS_OF, VOID_AFTER], cap)
    # euro-area HICP inflation, first release (ECB publication history)
    clause("hicp_ea_2022_10_ge_10pct", TR, ["ecb:ICP/M.U2.N.000000.4.ANR", "2022-10", ">=", 10_000_000, "first", AS_OF, VOID_AFTER], GEN)
    clause("hicp_ea_2025_06_ge_2_5pct", TR, ["ecb:ICP/M.U2.N.000000.4.ANR", "2025-06", ">=", 2_500_000, "first", AS_OF, VOID_AFTER], GEN)
    # euro-area unemployment Jan 2024: the ECB no longer holds its first release -> "first" is refused,
    # the clause stays open and is voided after its deadline; the "latest" clause settles
    cid = clause("unemp_ea_2024_01_first", TR, ["ecb:LFSI/M.I9.S.UNEHRT.TOTAL0.15_74.T", "2024-01", ">=", 6_000_000,
                                                "first", "2026-11-01", "2026-12-03"], GEN)
    run.write("void_unemp_ea_2024_01_first", a, "void", [cid])
    run.read("clause_unemp_ea_2024_01_first_after_void", a, "clause", [cid])
    clause("unemp_ea_2024_01_latest", TR, ["ecb:LFSI/M.I9.S.UNEHRT.TOTAL0.15_74.T", "2024-01", ">=", 6_000_000,
                                           "latest", AS_OF, VOID_AFTER], GEN)
    # US unemployment rate Sep 2025 (BLS LNS14000000) at or above 4.3%
    clause("unrate_us_2025_09_ge_4_3pct", TR, ["bls:LNS14000000", "2025-09", ">=", 4_300_000, "latest", AS_OF, VOID_AFTER], GEN)
    # US payrolls Oct 2026 are still preliminary ("P") -> refused
    clause("payrolls_us_2026_10_preliminary", TR, ["bls:CES0000000001", "2026-10", ">=", 159_000_000_000, "latest", AS_OF, VOID_AFTER], GEN)
    # World Bank: South Africa unemployment 2024 at or above 30%
    clause("wb_zaf_unemp_2024_ge_30pct", TR, ["wb:ZAF/SL.UEM.TOTL.ZS", "2024", ">=", 30_000_000, "latest", AS_OF, VOID_AFTER], GEN)
    # an as_of inside the settle window is refused before any request
    today = datetime.now(timezone.utc).date().isoformat()
    clause("too_early", TR, ["ecb:ICP/M.U2.N.000000.4.ANR", "2025-06", ">=", 1, "first", today, VOID_AFTER], GEN)
    run.read("reading_hicp_2022_10", a, "reading", ["ecb:ICP/M.U2.N.000000.4.ANR", "2022-10", AS_OF])
    run.read("reading_cpi_us_2025_10", a, "reading", ["bls:CUUR0000SA0", "2025-10", AS_OF])
    run.read("clause_count", a, "clause_count", [])
    run.balances("end")
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
