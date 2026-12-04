# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
CircuitBreaker - example contract for glnews
============================================
A lending protocol registers the outside events that should pause one of its markets ("pause
the USDC market if Circle halts redemptions", "pause the FTT market if FTX becomes insolvent").
Anyone (a keeper) may then ask whether the event happened in a closed time window; glnews asks
up to 14 key-free sources, a model labels each source separately, and code trips the breaker only
on CONFIRMED: at least k independent operators report it, and no more deny it.

    register(entries)                            owner: who each subject is, where to look
    guard(market, subject, event)                owner: this market pauses on that event
    check(subject, event, t0, t1)                anyone: consensus verdict for the window; trips
                                                 every market that guards (subject, event) on CONFIRMED
    audit(subject, event, t0, t1, payloads)      anyone: the same pipeline on supplied bytes, for
                                                 tests and drills; stored apart, NEVER trips
    reset(subject, event)                        owner: un-trip after review
    is_paused(market) / breaker(subject, event) / report(id)     views a lending pool reads

Verdicts: CONFIRMED / NOT_FOUND / CONTRADICTED / UNKNOWN. Only CONFIRMED changes state. UNKNOWN
(window still open, too few sources answered, a single uncorroborated report) can be asked again;
the other three are final for that window.
"""
from genlayer import *

import json
import re
from datetime import datetime, timezone

# @@GLSHIELD@@

# @@GLNEWS@@


def _fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def _ts(s: str) -> int:
    t = gln_parse_time(s)
    if t < 0:
        _fail("times must be ISO-8601 UTC, such as 2023-03-13T00:00:00Z")
    return t


def _now() -> int:
    s = str(gl.message_raw["datetime"])
    t = gln_parse_time(s)
    if t < 0:
        _fail("transaction time unreadable")
    return t


class CircuitBreaker(gl.Contract):
    owner: Address
    subjects: TreeMap[str, str]       # subject -> json {"aliases", "wiki", "forum", "k"}
    guards: TreeMap[str, str]         # market -> "subject|EVENT"
    tripped: TreeMap[str, u256]       # "subject|EVENT" -> report id that tripped it
    done: TreeMap[str, u256]          # "subject|EVENT|t0|t1" -> final report id (not UNKNOWN)
    reports: TreeMap[u256, str]       # id -> json report
    next_id: u256

    def __init__(self):
        self.owner = gl.message.sender_address
        self.next_id = u256(0)

    # ------------------------------------------------------------ helpers

    def _only_owner(self):
        if gl.message.sender_address != self.owner:
            _fail("owner only")

    def _event(self, subject: str, event: str, t0: str, t1: str) -> dict:
        if subject not in self.subjects:
            _fail("unknown subject; the owner registers it first")
        reg = json.loads(self.subjects[subject])
        try:
            return gln_event(subject, event, _ts(t0), _ts(t1), reg["aliases"], reg["wiki"], reg["forum"], reg["k"])
        except ValueError as e:
            _fail(str(e))

    def _store(self, rec: dict) -> dict:
        n = int(self.next_id) + 1
        self.next_id = u256(n)
        rec = dict(rec)
        rec["id"] = n
        self.reports[u256(n)] = json.dumps(rec, sort_keys=True)
        return rec

    def _compact(self, ev: dict, res: dict, now_s: int, kind: str) -> dict:
        return {"kind": kind, "subject": ev["subject"], "event": ev["event"], "t0": gln_iso(ev["t0"]),
                "t1": gln_iso(ev["t1"]), "checked_at": gln_iso(now_s), "verdict": res["verdict"],
                "reason": res["reason"], "reports": res["reports"], "denies": res["denies"],
                "answered": res["answered"], "k": ev["k"],
                "sources": [{x: r[x] for x in ("id", "op", "label", "covered", "n", "quote", "at", "note")}
                            for r in res.get("sources", [])]}

    # ------------------------------------------------------------ owner

    @gl.public.write
    def register(self, entries: str) -> int:
        """entries: JSON list of {"subject", "aliases", "wiki", "forum", "k"} (wiki: an English
        Wikipedia article title or ""; forum: the subject's official Discourse host or "")."""
        self._only_owner()
        try:
            rows = json.loads(entries)
        except Exception:
            rows = None
        if not isinstance(rows, list) or not 1 <= len(rows) <= 40:
            _fail("entries: a JSON list of 1-40 subjects")
        for e in rows:
            if not isinstance(e, dict):
                _fail("each entry is an object")
            try:
                ev = gln_event(e.get("subject", ""), "EXPLOIT", 0, 1, e.get("aliases") or [], e.get("wiki", ""),
                               e.get("forum", ""), e.get("k", 2))
            except ValueError as err:
                _fail(str(err))
            self.subjects[ev["subject"]] = json.dumps({"aliases": ev["aliases"][1:], "wiki": ev["wiki"],
                                                       "forum": ev["forum"], "k": ev["k"]}, sort_keys=True)
        return len(rows)

    @gl.public.write
    def guard(self, market: str, subject: str, event: str) -> None:
        self._only_owner()
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", market) or subject not in self.subjects or event not in GLN_EVENTS:
            _fail("market id, a registered subject and an event type are required")
        self.guards[market] = subject + "|" + event

    @gl.public.write
    def reset(self, subject: str, event: str) -> None:
        self._only_owner()
        key = subject + "|" + event
        if key in self.tripped:
            del self.tripped[key]

    # ------------------------------------------------------------ anyone

    @gl.public.write
    def check(self, subject: str, event: str, t0: str, t1: str) -> dict:
        ev = self._event(subject, event, t0, t1)
        key = "%s|%s|%d|%d" % (ev["subject"], ev["event"], ev["t0"], ev["t1"])
        if key in self.done:
            return json.loads(self.reports[self.done[key]])
        now_s = _now()
        res = gln_run(ev, now_s)                     # the whole integration
        rec = self._store(self._compact(ev, res, now_s, "check"))
        if rec["verdict"] != "UNKNOWN":
            self.done[key] = u256(rec["id"])
        if rec["verdict"] == "CONFIRMED":
            bkey = ev["subject"] + "|" + ev["event"]
            if bkey not in self.tripped:
                self.tripped[bkey] = u256(rec["id"])
        return rec

    @gl.public.write
    def audit(self, subject: str, event: str, t0: str, t1: str, payloads: str) -> dict:
        """Run the identical pipeline on supplied bytes: payloads is a JSON object url -> text
        (null = that fetch failed). URLs the plan needs but the object lacks count as failed.
        Stored as kind "audit"; never trips a breaker and never settles a window."""
        ev = self._event(subject, event, t0, t1)
        try:
            pay = json.loads(payloads)
        except Exception:
            pay = None
        if not isinstance(pay, dict) or len(payloads) > 400_000:
            _fail("payloads: a JSON object url -> text, at most 400000 characters")
        now_s = _now()

        def replay(url):
            v = pay.get(url)
            return v.encode("utf-8") if isinstance(v, str) else None

        res = gln_run(ev, now_s, replay)
        return self._store(self._compact(ev, res, now_s, "audit"))

    # ------------------------------------------------------------ views

    @gl.public.view
    def is_paused(self, market: str) -> bool:
        return market in self.guards and self.guards[market] in self.tripped

    @gl.public.view
    def breaker(self, subject: str, event: str) -> dict:
        key = subject + "|" + event
        if key not in self.tripped:
            return {"tripped": False}
        return {"tripped": True, "report": json.loads(self.reports[self.tripped[key]])}

    @gl.public.view
    def report(self, report_id: int) -> dict:
        k = u256(int(report_id))
        if k not in self.reports:
            _fail("no such report")
        return json.loads(self.reports[k])

    @gl.public.view
    def plan(self, subject: str, event: str, t0: str, t1: str, now: str) -> list:
        """The exact URLs check() would read for this window at time `now` (free; no fetch)."""
        ev = self._event(subject, event, t0, t1)
        return gln_plan(ev, _ts(now))

    @gl.public.view
    def count(self) -> int:
        return int(self.next_id)
