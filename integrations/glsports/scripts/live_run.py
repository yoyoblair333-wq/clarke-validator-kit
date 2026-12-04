#!/usr/bin/env python3
"""
Live run of the FanPool example contract on GenLayer studionet.

Deploys contracts/fan_pool.py and replays real, finished games and races as free fan pools and
sponsorship bonuses: the 2022 World Cup final (penalties), the 2024 Belgian GP (the first car across
the line disqualified), the 2025 Las Vegas GP (both McLarens disqualified), an NHL overtime game and
an NHL shootout, an MLB game postponed by rain and played the next day, and a Dota 2 TI 2023 game.
The validators fetch ESPN, TheSportsDB, NHL.com, the MLB Stats API, Jolpica, OpenF1 and OpenDota
themselves; nothing is mocked. Every transaction hash, consensus result, return value, read and
balance is recorded in docs/live/run.json. Resumable: finished steps are skipped.

    python scripts/live_run.py

Needs genlayer-py >= 0.19. Four throw-away signing keys (sponsor, two fans, athlete) are created on
first run and kept OUTSIDE the repository (GLKIT_KEYS, default ~/.config/glkit/keys.json). They are
never printed. The athlete account is never funded: what it holds at the end came from the contract.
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
CONTRACT = "fan_pool.py"
ROLES = ("glsports_sponsor", "glsports_fan1", "glsports_fan2", "glsports_athlete")
FUNDED = ROLES[:3]
GEN = 10 ** 18

WC = "soccer|fifa.world|633850|1666948|2022-12-18"           # Argentina 3-3 France, 4-2 on penalties
WC_WRONG = "soccer|fifa.world|633850|1580024|2022-12-18"     # same ESPN id, TheSportsDB id of another match
BEL = "f1|2024|14|9574"                                      # Russell first across the line, disqualified
LV = "f1|2025|22|9858"                                       # Norris and Piastri disqualified
NHL_OT = "nhl|2023021254|401560481|2024-04-10"               # Arizona 4-3 at Vancouver, overtime
NHL_SO = "nhl|2023021270|401560497|2024-04-13"               # Rangers 3-2 Islanders, shootout
MLB = "mlb|745848|1924082"                                   # Brewers at Mets: rained out 28 Mar, played 29 Mar
NHL_SO_OTHER = "nhl|2023021276|401560504|2024-04-13"         # Canadiens at Senators, shootout (never read)
DOTA = "dota2|15728|7406531302"                              # TI 2023 grand final: Team Spirit (7119388)
START = {WC: "2022-12-18T15:00:00Z", WC_WRONG: "2022-12-18T15:00:00Z", BEL: "2024-07-28T13:00:00Z",
         LV: "2025-11-23T04:00:00Z", NHL_OT: "2024-04-11T02:00:00Z", NHL_SO: "2024-04-13T16:30:00Z",
         MLB: "2024-03-28T17:10:00Z", DOTA: "2023-10-29T23:00:00Z"}
PLAY_BY = {WC: "2022-12-20T00:00:00Z", WC_WRONG: "2022-12-20T00:00:00Z", BEL: "2024-07-31T00:00:00Z",
           LV: "2025-11-25T00:00:00Z", NHL_OT: "2024-04-12T00:00:00Z", NHL_SO: "2024-04-14T00:00:00Z",
           MLB: "2024-03-31T00:00:00Z", DOTA: "2023-10-31T00:00:00Z"}
VOID_AFTER = "2027-06-30T00:00:00Z"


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
                    if role in FUNDED:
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
        time.sleep(3)                                # the network is shared: pace the run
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
        """GEN balances of the four accounts, as the studionet RPC reports them."""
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
    a = run.deploy("deploy_fan_pool")
    fan1, fan2, athlete = run.d[ROLES[1]], run.d[ROLES[2]], run.d[ROLES[3]]
    if "picks_close" not in run.d:                 # short windows so the run can close picks and show void()
        t = datetime.now(timezone.utc)
        run.d["picks_close"] = (t + timedelta(minutes=22)).strftime("%Y-%m-%dT%H:%M:%SZ")
        run.d["void_after_dispute"] = (t + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        run.save()
    pc = run.d["picks_close"]
    run.balances("start")
    ids = {}

    def pool(name, spec, min_sources=2, void_after=VOID_AFTER):
        s = run.write(f"create_pool_{name}", a, "create_pool",
                      [spec, START[spec], PLAY_BY[spec], void_after, min_sources, pc], value=GEN)
        ids[name] = int(s["returned"])

    def pick(name, role, choice):
        run.write(f"pick_{name}_{role[9:]}", a, "pick", [ids[name], choice], role=role)

    def bonus(name, spec, choice, play_by=None):
        s = run.write(f"create_bonus_{name}", a, "create_bonus",
                      [spec, START[spec], play_by or PLAY_BY[spec], VOID_AFTER, 2, athlete, choice], value=GEN)
        ids[name] = int(s["returned"])

    # free fan pools: the sponsor puts up 1 GEN, fans pick for free
    pool("wc_final", WC)
    pick("wc_final", ROLES[1], "home")             # Argentina
    pick("wc_final", ROLES[2], "away")             # France
    pool("belgium_2024", BEL)
    pick("belgium_2024", ROLES[1], "63")           # Russell: first across the line
    pick("belgium_2024", ROLES[2], "44")           # Hamilton
    pool("mlb_postponed", MLB)
    pick("mlb_postponed", ROLES[1], "away")        # Brewers
    pick("mlb_postponed", ROLES[2], "home")        # Mets
    pool("nhl_overtime", NHL_OT)
    pick("nhl_overtime", ROLES[1], "home")         # Vancouver (lost in overtime)
    pool("dota_ti2023", DOTA, min_sources=1)
    pick("dota_ti2023", ROLES[2], "7119388")       # Team Spirit
    pool("wc_wrong_id", WC_WRONG, void_after=run.d["void_after_dispute"])
    # sponsorship bonuses to the athlete account (no picks; settle right away)
    bonus("nhl_shootout", NHL_SO, "home")          # Rangers win, in a shootout
    run.write("settle_nhl_shootout", a, "settle", [ids["nhl_shootout"]])
    bonus("las_vegas_2025", LV, "4")               # Norris, later disqualified
    run.write("settle_las_vegas_2025", a, "settle", [ids["las_vegas_2025"]])
    bonus("mlb_played_too_late", MLB, "away", play_by="2024-03-28T23:59:59Z")
    run.write("settle_mlb_played_too_late", a, "settle", [ids["mlb_played_too_late"]])
    # Las Vegas 2025 is stored as final by now (settled above): asking again with another start time is
    # served from storage, with no web request and no margin check. (This step was meant as a refusal;
    # see the next one for that.)
    t = run.d.setdefault("lv_early_start", (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    run.save()
    run.write("record_result_f1_too_early_refused", a, "record_result", [LV, t])
    run.balances("before_pool_settlements")
    wait = (datetime.fromisoformat(pc.replace("Z", "+00:00")) - datetime.now(timezone.utc)).total_seconds()
    if wait > 0 and not run.done("settle_wc_final"):
        print(f"waiting {int(wait) + 20}s for picks_close", flush=True)
        time.sleep(wait + 20)
    for name in ("wc_final", "belgium_2024", "mlb_postponed", "nhl_overtime", "dota_ti2023", "wc_wrong_id"):
        run.write(f"settle_{name}", a, "settle", [ids[name]])
        run.read(f"pool_{name}", a, "pool", [ids[name]])
    run.write("settle_wc_final_again_refused", a, "settle", [ids["wc_final"]])
    for spec in (WC, BEL, LV, NHL_SO, NHL_OT, MLB, DOTA):
        run.read("result_" + spec.replace("|", "_"), a, "result", [spec])
    wait = (datetime.fromisoformat(run.d["void_after_dispute"].replace("Z", "+00:00")) - datetime.now(timezone.utc)).total_seconds()
    if wait > 0 and not run.done("void_wc_wrong_id"):
        print(f"waiting {int(wait) + 20}s for void_after", flush=True)
        time.sleep(wait + 20)
    run.write("void_wc_wrong_id", a, "void", [ids["wc_wrong_id"]])
    run.read("pool_wc_wrong_id_after_void", a, "pool", [ids["wc_wrong_id"]])
    for name in ("nhl_shootout", "las_vegas_2025", "mlb_played_too_late"):
        run.read(f"pool_{name}", a, "pool", [ids[name]])
    run.read("pool_count", a, "pool_count", [])
    run.balances("end")
    # refusal: an NHL result that is not stored is not read until 24 h after the start (here 1 h ago)
    t = run.d.setdefault("nhl_early_start", (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    run.save()
    run.write("record_result_nhl_too_early_refused", a, "record_result", [NHL_SO_OTHER, t])
    run.read("result_" + NHL_SO_OTHER.replace("|", "_"), a, "result", [NHL_SO_OTHER])
    run.d["finished_at"] = now()
    run.save()


if __name__ == "__main__":
    main()
