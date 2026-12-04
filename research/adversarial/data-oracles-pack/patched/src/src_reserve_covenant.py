# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ReserveCovenant - example contract built on glrwa
=================================================

A reserve watchdog that other DeFi contracts can read before they accept a stablecoin or a
tokenised fund as collateral:

    watch("tether-usdt", 10000, 120)       -> 0
        "USDT reserves must cover its liabilities 1:1, from a report no older than 120 days"
    refresh(0)    -> {"state": "ok", "coverage_bps": 10434, "report_date": "2026-09-30", "age_days": 65, ...}
    is_healthy(0) -> True              (a lending market reads this before it lists the asset)
    audit(0, "2026-11-30")  -> the same rule applied to one dated past report (daily sources)

How a covenant is judged (on each refresh / audit)
  * under_collateralised : coverage_bps (reserves / liabilities in basis points, from the issuer's own
                           published figures) is below min_coverage_bps, or the issuer's own feed
                           raised its ripcord (attestation paused)
  * stale                : the report is older than max_age_days (UTC days, transaction date
                           minus report date)
  * ok                   : neither
  Both flags are kept; `state` is the worse of the two (under_collateralised beats stale).
  * unknown (source unreachable, a bot wall, a page that fails its own arithmetic, validators
    disagreeing) -> the call reverts and the last agreed status stays in place. Nothing is ever
    judged from an outage. A consumer should also look at `checked_at`: a status nobody has
    refreshed for a long time is old news, and `max_status_age_days` in is_healthy_within() says
    how old is too old.

This example records a status; it does not move tokens. It is not investment advice: it reports
whether an issuer's own published figures meet a rule the contract owner chose.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import date, timedelta

# @@GLRWA@@

UNKNOWN = "the reserve source gave validators no agreed answer (outage, bot wall, inconsistent page or disagreement); status unchanged, try again later"


def _judge(fact: dict, min_cov: int, max_age: int) -> dict:
    age = rw_age_days(fact["report_date"])
    cov = fact["coverage_bps"]
    under = cov is None or cov < min_cov or bool(fact.get("ripcord", False))
    stale = age > max_age
    state = "under_collateralised" if under else ("stale" if stale else "ok")
    if state == "ok" and fact.get("consistent") is False:
        state = "inconsistent"      # F-R1: the issuer's own arithmetic does not close; never "ok"
    ev = {k: fact[k] for k in ("source", "issuer", "asset", "unit", "kind", "report_date", "reserves_micro",
                               "liabilities_micro", "supply_micro", "coverage_bps", "attestor", "document")}
    for k in ("round", "nav_micro", "equity_micro", "ripcord", "onchain_tx", "consistent"):
        if k in fact:
            ev[k] = fact[k]
    ev["composition"] = fact["composition"]
    return {"state": state, "under_collateralised": under, "stale": stale, "age_days": age,
            "coverage_bps": cov, "report_date": fact["report_date"], "evidence": ev,
            "checked_at": str(gl.message_raw["datetime"])[:19] + "Z"}


class ReserveCovenant(gl.Contract):
    covenants: TreeMap[str, str]       # "<id>" -> json {source, min_coverage_bps, max_age_days, owner, status...}
    audits: TreeMap[str, str]          # "<id>|<report_date>" -> json judgement of one dated report
    documents: TreeMap[str, str]       # source -> json attestation report index
    figures: TreeMap[str, str]         # F-R3: source -> json {report_date, reserves, liabilities} last agreed
    next_id: u256

    def __init__(self):
        self.next_id = u256(0)

    def _get(self, covenant_id: int) -> tuple:
        key = str(int(covenant_id))
        if key not in self.covenants:
            rw_fail("no such covenant")
        return key, json.loads(self.covenants[key])

    @gl.public.write
    def watch(self, source: str, min_coverage_bps: int, max_age_days: int) -> int:
        s = rw_source(source)
        if not 1 <= int(min_coverage_bps) <= 100000:
            rw_fail("min_coverage_bps must be 1..100000 (10000 = reserves equal liabilities)")
        if not 0 <= int(max_age_days) <= 3660:
            rw_fail("max_age_days must be 0..3660")
        i = int(self.next_id)
        c = {"id": i, "source": s, "min_coverage_bps": int(min_coverage_bps), "max_age_days": int(max_age_days),
             "owner": gl.message.sender_address.as_hex, "state": "unchecked", "checks": 0}
        self.covenants[str(i)] = json.dumps(c, sort_keys=True)
        self.next_id = u256(i + 1)
        return i

    @gl.public.write
    def refresh(self, covenant_id: int) -> dict:
        """Read the newest agreed report and store the judgement. Anyone can call it."""
        key, c = self._get(covenant_id)
        fact = rw_latest(c["source"])
        if not fact:
            rw_fail(UNKNOWN)
        if not fact["found"]:
            rw_fail("the source published no report in its window; status unchanged")
        self._same_figures_check(c["source"], fact)
        c.update(_judge(fact, c["min_coverage_bps"], c["max_age_days"]))
        c["checks"] = c["checks"] + 1
        self.covenants[key] = json.dumps(c, sort_keys=True)
        return c

    def _same_figures_check(self, source: str, fact: dict) -> None:
        """F-R3: a quarterly page whose date moved on while every figure stayed the same is a
        half-updated page (new date and report link, old numbers), not a new report."""
        if fact.get("kind") != "quarterly":
            return
        now = {"report_date": fact["report_date"], "reserves": fact["reserves_micro"],
               "liabilities": fact["liabilities_micro"]}
        if source in self.figures:
            old = json.loads(self.figures[source])
            if (now["report_date"] > old["report_date"] and now["reserves"] == old["reserves"]
                    and now["liabilities"] == old["liabilities"]):
                rw_fail("the report date moved on but every figure is unchanged (half-updated page?); status unchanged")
            if now["report_date"] < old["report_date"]:
                return
        self.figures[source] = json.dumps(now, sort_keys=True)

    @gl.public.write
    def audit(self, covenant_id: int, report_date: str) -> dict:
        """Apply the covenant's rule to one dated report and store it (a dated report never changes,
        so it is read once). Age is measured from this transaction's date."""
        key, c = self._get(covenant_id)
        d = rw_day(report_date)
        akey = f"{key}|{d}"
        if akey in self.audits:
            return json.loads(self.audits[akey])
        fact = rw_report(c["source"], d)
        if not fact:
            rw_fail(UNKNOWN)
        if not fact["found"]:
            return {"found": False, "source": c["source"], "report_date": d}
        j = _judge(fact, c["min_coverage_bps"], c["max_age_days"])
        j["found"] = True
        self.audits[akey] = json.dumps(j, sort_keys=True)
        return j

    @gl.public.write
    def index_attestations(self, source: str) -> dict:
        """Store the issuer's own index of signed attestation reports (date, report name, attestor,
        PDF link). Tether only. The figures inside those PDFs are not read (see README)."""
        s = rw_source(source)
        r = rw_documents(s)
        if not r:
            rw_fail(UNKNOWN)
        if r["found"]:
            self.documents[s] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.view
    def attestation_index(self, source: str) -> dict:
        s = str(source or "").strip().lower()
        return json.loads(self.documents[s]) if s in self.documents else {}

    @gl.public.view
    def covenant(self, covenant_id: int) -> dict:
        key = str(int(covenant_id))
        return json.loads(self.covenants[key]) if key in self.covenants else {}

    @gl.public.view
    def status(self, covenant_id: int) -> str:
        """"ok", "stale", "under_collateralised", "unchecked" or "" (no such covenant)."""
        key = str(int(covenant_id))
        return json.loads(self.covenants[key])["state"] if key in self.covenants else ""

    @gl.public.view
    def is_healthy(self, covenant_id: int) -> bool:
        return self.status(covenant_id) == "ok"

    @gl.public.view
    def is_healthy_within(self, covenant_id: int, today: str, max_status_age_days: int) -> bool:
        """For consumers: healthy AND refreshed no more than max_status_age_days before `today`
        (a view has no clock, so the caller passes its own transaction date)."""
        key = str(int(covenant_id))
        if key not in self.covenants:
            return False
        c = json.loads(self.covenants[key])
        if c["state"] != "ok":
            return False
        t = date.fromisoformat(rw_day(today, "today"))
        return (t - date.fromisoformat(c["checked_at"][:10])).days <= int(max_status_age_days)

    @gl.public.view
    def audit_of(self, covenant_id: int, report_date: str) -> dict:
        akey = f"{int(covenant_id)}|{rw_day(report_date)}"
        return json.loads(self.audits[akey]) if akey in self.audits else {}

    @gl.public.view
    def covenant_count(self) -> int:
        return int(self.next_id)
