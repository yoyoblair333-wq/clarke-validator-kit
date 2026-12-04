# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FanPool - example contract built on glsports
============================================

Free-to-enter fan prediction pools and sponsorship bonuses that pay on an OFFICIAL FINAL result.
Fans never stake anything: a sponsor puts up the bonus, fans make one free pick each, and the
bonus goes to the fans who were right. A sponsor should close picks before the start; the contract
does not force it, so finished games can be replayed (the live demo does exactly that). There is no entry fee, no odds and no house; this is a
promotion, not a wager.

    create_pool(spec, starts_at, play_by, void_after, min_sources,
                picks_close)                                                payable: sponsor locks the bonus
    create_bonus(spec, starts_at, play_by, void_after, min_sources,
                 beneficiary, choice)                                       payable: pays `beneficiary` if
                                                                            the result is `choice`
    pick(pool_id, choice)       free; one pick per address, changeable until picks_close
    settle(pool_id)             anyone, after picks_close and once the result may be read
                                (scheduled start + the sport's margin):
                                  final, played by play_by  -> bonus split equally among correct picks
                                                               (none correct -> back to the sponsor);
                                                               bonus kind: to the beneficiary or back
                                  final, played after play_by, cancelled, abandoned, awarded (forfeit),
                                  or postponed / not final once play_by + margin has passed
                                                            -> void: bonus back to the sponsor
                                  postponed / not final before then        -> reverts ("wait")
                                  sources disagree, or no agreed reading   -> reverts, nothing moves
    void(pool_id)               anyone, after void_after, for a pool that was never settled
    record_result(spec, starts_at)   a result other contracts can reuse; final results are stored once
    pool(pool_id), result(spec), pool_count()

Choices: soccer and MLB "home" | "away" | "draw"; NHL "home" | "away"; F1 a car number ("44");
Dota 2 a team id ("7119388"). Amounts are integers in GEN's smallest unit (studionet test GEN).
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import datetime, timedelta, timezone

# @@GLSPORTS@@

MAX_FANS = 100
UNKNOWN = "the sources did not give validators an agreed answer (outage or unreadable data); nothing changed, try again later"


def _amount_from_message() -> int:
    v = int(gl.message.value)
    if v <= 0:
        sp_fail("send the bonus (in GEN) with this call")
    return v


def _choice(sport: str, c) -> str:
    c = str(c or "").strip().lower()
    if sport in ("soccer", "mlb") and c in ("home", "away", "draw"):
        return c
    if sport == "nhl" and c in ("home", "away"):
        return c
    if sport == "f1" and SP_INT_RE.fullmatch(c) and 1 <= int(c) <= 99:
        return str(int(c))
    if sport == "dota2" and SP_INT_RE.fullmatch(c):
        return str(int(c))
    sp_fail({"soccer": "choice must be home, away or draw", "mlb": "choice must be home, away or draw",
             "nhl": "choice must be home or away", "f1": "choice must be a car number 1-99",
             "dota2": "choice must be a team id"}[sport])


def _addr(x, name: str) -> str:
    try:
        return Address(str(x or "").strip()).as_hex.lower()
    except Exception:
        sp_fail(f"{name} must be a 0x address")


@gl.evm.contract_interface
class _Account:
    """An account on the GenLayer chain (sponsor, fan or beneficiary). Sending GEN to it is an
    external message, per the GenLayer value-transfer docs."""
    class View:
        pass

    class Write:
        pass


class FanPool(gl.Contract):
    pools: TreeMap[str, str]       # pool id -> json pool
    results: TreeMap[str, str]     # canonical spec -> json FINAL result (stored once, never re-read)
    next_id: u256

    def __init__(self):
        self.next_id = u256(1)

    # ------------------------------------------------------------ helpers

    def _now(self) -> datetime:
        return sp_time(gl.message_raw["datetime"])

    def _load(self, pool_id: int) -> dict:
        k = str(int(pool_id))
        if k not in self.pools:
            sp_fail("no such pool")
        return json.loads(self.pools[k])

    def _save(self, pool_id: int, p: dict) -> None:
        self.pools[str(int(pool_id))] = json.dumps(p, sort_keys=True)

    def _pay(self, to: str, amount: int) -> None:
        if amount > 0:
            _Account(Address(to)).emit_transfer(value=u256(amount))

    def _result(self, spec: str, starts_at: str) -> dict:
        if spec in self.results:
            return json.loads(self.results[spec])
        r = event_result(spec, starts_at)
        if r and r.get("state") == "final":
            self.results[spec] = json.dumps(r, sort_keys=True)
        return r

    def _new(self, kind: str, spec, starts_at, play_by, void_after, min_sources, extra: dict) -> int:
        canon = sp_canon(spec)
        sport = canon.split("|")[0]
        st, pb, va = sp_when(starts_at, "starts_at"), sp_when(play_by, "play_by"), sp_when(void_after, "void_after")
        if pb < st:
            sp_fail("play_by must not be before starts_at")
        if va <= pb + timedelta(hours=SP_MARGIN_H[sport]):
            sp_fail(f"void_after must be later than play_by + {SP_MARGIN_H[sport]} h")
        n = len(SP_SOURCES[sport])
        if isinstance(min_sources, bool) or not isinstance(min_sources, int) or not (1 <= min_sources <= n):
            sp_fail(f"min_sources must be 1-{n} for {sport}")
        if canon.startswith("mlb|") and canon.endswith("|-") and min_sources > 1:
            sp_fail("an MLB spec without a TheSportsDB id has one source; set min_sources to 1")
        pid = int(self.next_id)
        self.next_id = u256(pid + 1)
        p = {"kind": kind, "sponsor": gl.message.sender_address.as_hex.lower(), "spec": canon, "sport": sport,
             "starts_at": sp_iso(st), "play_by": sp_iso(pb), "void_after": sp_iso(va), "min_sources": min_sources,
             "settles_from": sp_iso(sp_settles_from(canon, starts_at)), "bonus": _amount_from_message(),
             "state": "open", "picks": {}}
        p.update(extra)
        self._save(pid, p)
        return pid

    # ------------------------------------------------------------ pools

    @gl.public.write.payable
    def create_pool(self, spec: str, starts_at: str, play_by: str, void_after: str, min_sources: int,
                    picks_close: str) -> int:
        pc = sp_when(picks_close, "picks_close")
        if pc >= sp_when(void_after, "void_after"):
            sp_fail("picks_close must be before void_after")
        return self._new("picks", spec, starts_at, play_by, void_after, min_sources, {"picks_close": sp_iso(pc)})

    @gl.public.write.payable
    def create_bonus(self, spec: str, starts_at: str, play_by: str, void_after: str, min_sources: int,
                     beneficiary: str, choice: str) -> int:
        sport = sp_canon(spec).split("|")[0]
        return self._new("bonus", spec, starts_at, play_by, void_after, min_sources,
                         {"beneficiary": _addr(beneficiary, "beneficiary"), "choice": _choice(sport, choice)})

    @gl.public.write
    def pick(self, pool_id: int, choice: str) -> dict:
        p = self._load(pool_id)
        if p["kind"] != "picks" or p["state"] != "open":
            sp_fail("this pool does not take picks")
        if self._now() >= sp_time(p["picks_close"]):
            sp_fail("picks closed at " + p["picks_close"])
        who = gl.message.sender_address.as_hex.lower()
        if who not in p["picks"] and len(p["picks"]) >= MAX_FANS:
            sp_fail(f"this pool is full ({MAX_FANS} fans)")
        p["picks"][who] = _choice(p["sport"], choice)
        self._save(pool_id, p)
        return {"pool": int(pool_id), "fan": who, "choice": p["picks"][who], "fans": len(p["picks"])}

    def _void(self, pool_id: int, p: dict, reason: str) -> dict:
        p["state"], p["void_reason"] = "void", reason
        self._save(pool_id, p)
        self._pay(p["sponsor"], p["bonus"])
        return p

    @gl.public.write
    def settle(self, pool_id: int) -> dict:
        p = self._load(pool_id)
        if p["state"] != "open":
            sp_fail("pool is " + p["state"])
        if p["kind"] == "picks" and self._now() < sp_time(p["picks_close"]):
            sp_fail("picks are open until " + p["picks_close"] + "; settle after that")
        r = self._result(p["spec"], p["starts_at"])
        out = event_outcome(r, p["min_sources"])
        now = self._now()
        deadline = sp_time(p["play_by"]) + timedelta(hours=SP_MARGIN_H[p["sport"]])
        if out == "unknown":
            if r and len(r.get("sources") or []) < p["min_sources"]:
                sp_fail(f"this pool needs {p['min_sources']} sources; the reading has {len(r['sources'])}")
            sp_fail(UNKNOWN)
        if out == "disputed":
            sp_fail("the sources disagree about this event: " + json.dumps(r["views"], sort_keys=True)[:600]
                    + "; nothing changed. If it is never resolved, void() returns the bonus after " + p["void_after"])
        if out in ("wait", "void:postponed"):
            if now < deadline:
                sp_fail(f"the event is {r['state']}; waiting for it to be played by {p['play_by']} "
                        f"(the pool can be voided from {sp_iso(deadline)})")
            p["result"] = {"state": r["state"]}
            return self._void(pool_id, p, f"{r['state']}: not played by play_by")
        p["result"] = {k: r[k] for k in r if k not in ("views",)}
        if out.startswith("void:"):
            return self._void(pool_id, p, out[5:])
        if r["day"] > p["play_by"][:10]:
            return self._void(pool_id, p, f"played on {r['day']}, after play_by")
        p["outcome"] = out
        p["state"] = "settled"
        if p["kind"] == "bonus":
            won = out == p["choice"]
            p["paid_to"] = "beneficiary" if won else "sponsor"
            self._save(pool_id, p)
            self._pay(p["beneficiary"] if won else p["sponsor"], p["bonus"])
            return p
        winners = sorted(a for a, c in p["picks"].items() if c == out)
        share = p["bonus"] // len(winners) if winners else 0
        p["winners"], p["share"] = winners, share
        self._save(pool_id, p)
        for a in winners:
            self._pay(a, share)
        self._pay(p["sponsor"], p["bonus"] - share * len(winners))
        return p

    @gl.public.write
    def void(self, pool_id: int) -> dict:
        p = self._load(pool_id)
        if p["state"] != "open":
            sp_fail("pool is " + p["state"])
        if self._now() < sp_time(p["void_after"]):
            sp_fail("a pool can be voided after " + p["void_after"])
        return self._void(pool_id, p, "void_after passed without a settlement")

    @gl.public.view
    def pool(self, pool_id: int) -> dict:
        k = str(int(pool_id))
        return json.loads(self.pools[k]) if k in self.pools else {}

    @gl.public.view
    def pool_count(self) -> int:
        return int(self.next_id) - 1

    # ------------------------------------------------------------ results

    @gl.public.write
    def record_result(self, spec: str, starts_at: str) -> dict:
        r = self._result(sp_canon(spec), sp_iso(sp_when(starts_at, "starts_at")))
        if not r:
            sp_fail(UNKNOWN)
        return r

    @gl.public.view
    def result(self, spec: str) -> dict:
        k = sp_canon(spec)
        return json.loads(self.results[k]) if k in self.results else {}
