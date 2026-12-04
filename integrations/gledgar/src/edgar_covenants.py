# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
EdgarCovenants - example contract built on gledgar
==================================================

Covenants and milestones that settle on SEC EDGAR facts, for escrow, lending and grant contracts:

    add_filing_covenant("320193", "10-K", "2026-09-27", "2026-11-25", "", beneficiary)   -> 0
        "the company files its annual report (an original 10-K, not an amendment) by 25 Nov"
    add_metric_covenant("320193", "us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax",
                        "USD", "2025-09-28", "2026-09-26", "2026-11-30", ">=", 450_000_000_000_000_000,
                        "first", beneficiary)                                             -> 1
        "fiscal 2026 revenue, as first reported by 30 Nov, is at least 450 billion USD"
    settle(0)  -> {"status": "met", "outcome": "release", "evidence": {"accession": "0000320193-26-000026", ...}}
    verify_filing("320193", "0000320193-26-000026") -> {"found": True, "form": "10-K", "filing_date": "2026-11-03", ...}

How a covenant settles
  * Anyone can call settle(id) once the deadline (or as_of day) is at least 2 days before the
    transaction date. Validators read EDGAR themselves and must agree exactly.
  * met      -> outcome "release": the filing exists in the window / the reported number passes.
  * breached -> outcome "refund":  no such filing in the window / the number fails or was not
                reported by as_of.
  * unknown (EDGAR unreachable, SEC refused the request, validators disagree) -> the call reverts
    and the covenant stays open, so it can be settled later. A breach is never inferred from an
    outage.
  * A settled covenant is final and keeps its evidence (accession number, filing date, value).
This example records the outcome; it does not move tokens. A payment contract reads covenant(id)
and pays the beneficiary on "release" or refunds the creator on "refund".
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import date, timedelta

# @@GLEDGAR@@

UNKNOWN = "EDGAR gave validators no agreed answer (outage, SEC refusal or disagreement); nothing settled, try again later"


def _addr(a) -> str:
    s = str(a or "").strip()
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", s):
        ge_fail("beneficiary must be a 0x address")
    return s


class EdgarCovenants(gl.Contract):
    covenants: TreeMap[str, str]       # "<id>" -> json covenant
    filings: TreeMap[str, str]         # "<cik>|<accession>" -> json filing fact
    next_id: u256

    def __init__(self):
        self.next_id = u256(0)

    def _add(self, c: dict) -> int:
        i = int(self.next_id)
        c.update({"id": i, "status": "open", "creator": gl.message.sender_address.as_hex})
        self.covenants[str(i)] = json.dumps(c, sort_keys=True)
        self.next_id = u256(i + 1)
        return i

    @gl.public.write
    def add_filing_covenant(self, cik: str, form: str, window_start: str, deadline: str, item: str,
                            beneficiary: str) -> int:
        lo, hi = ge_day(window_start, "window_start"), ge_day(deadline, "deadline")
        if lo > hi:
            ge_fail("window_start must not be after deadline")
        return self._add({"kind": "filing", "cik": ge_cik(cik), "form": ge_form(form), "window_start": lo,
                          "deadline": hi, "item": ge_item(item), "beneficiary": _addr(beneficiary)})

    @gl.public.write
    def add_metric_covenant(self, cik: str, taxonomy: str, concept: str, unit: str, start: str, end: str,
                            as_of: str, op: str, threshold_micro: int, basis: str, beneficiary: str) -> int:
        c, t, k, u, s, e, a = ge_fact_args(cik, taxonomy, concept, unit, start, end, as_of)
        if op not in (">=", "<="):
            ge_fail("op must be >= or <=")
        if basis not in ("first", "latest"):
            ge_fail("basis must be first (as originally reported) or latest (as last reported by as_of)")
        return self._add({"kind": "metric", "cik": c, "taxonomy": t, "concept": k, "unit": u, "start": s,
                          "end": e, "as_of": a, "op": op, "threshold_micro": int(threshold_micro),
                          "basis": basis, "beneficiary": _addr(beneficiary)})

    @gl.public.write
    def settle(self, covenant_id: int) -> dict:
        key = str(int(covenant_id))
        if key not in self.covenants:
            ge_fail("no such covenant")
        c = json.loads(self.covenants[key])
        if c["status"] != "open":
            return c
        due = c["deadline"] if c["kind"] == "filing" else c["as_of"]
        if due > ge_cutoff():
            ge_fail(f"too early: this covenant can be settled from "
                    f"{(date.fromisoformat(due) + timedelta(days=GE_SETTLE_DAYS)).isoformat()} (UTC)")
        if c["kind"] == "filing":
            r = edgar_first_filing(c["cik"], c["form"], c["window_start"], c["deadline"], c["item"])
            if not r:
                ge_fail(UNKNOWN)
            met = r["found"]
            evidence = {k: r[k] for k in ("accession", "filing_date", "accepted", "form", "items", "count")} if met else {}
        else:
            r = xbrl_fact(c["cik"], c["taxonomy"], c["concept"], c["unit"], c["start"], c["end"], c["as_of"])
            if not r:
                ge_fail(UNKNOWN)
            if r["found"]:
                pick = r[c["basis"]]
                v = pick["value_micro"]
                met = v >= c["threshold_micro"] if c["op"] == ">=" else v <= c["threshold_micro"]
                evidence = {"value_micro": v, "accession": pick["accession"], "form": pick["form"],
                            "filed": pick["filed"], "first_value_micro": r["first"]["value_micro"],
                            "latest_value_micro": r["latest"]["value_micro"], "filings": r["filings"]}
            else:
                met, evidence = False, {"reported": False}
        c.update({"status": "met" if met else "breached", "outcome": "release" if met else "refund",
                  "evidence": evidence, "settled_at": str(gl.message_raw["datetime"])[:19] + "Z"})
        self.covenants[key] = json.dumps(c, sort_keys=True)
        return c

    @gl.public.write
    def verify_filing(self, cik: str, accession: str) -> dict:
        """Look up one accession number. A filing that exists is stored once; "not found" is
        returned but not stored, because an accepted filing can appear in the index later."""
        key = f"{ge_cik(cik)}|{ge_accession(accession)}"
        if key in self.filings:
            return json.loads(self.filings[key])
        r = edgar_filing(cik, accession)
        if not r:
            ge_fail(UNKNOWN)
        if r["found"]:
            self.filings[key] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.view
    def covenant(self, covenant_id: int) -> dict:
        key = str(int(covenant_id))
        return json.loads(self.covenants[key]) if key in self.covenants else {}

    @gl.public.view
    def covenant_count(self) -> int:
        return int(self.next_id)

    @gl.public.view
    def filing(self, cik: str, accession: str) -> dict:
        key = f"{ge_cik(cik)}|{ge_accession(accession)}"
        return json.loads(self.filings[key]) if key in self.filings else {}
