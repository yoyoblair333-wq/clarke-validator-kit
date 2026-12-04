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

# ======================= gledgar v1 (MIT) - begin =======================
# Consensus-safe facts from US SEC EDGAR filings for GenLayer Intelligent Contracts.
# Inline this block into a contract (build.py does it). Needs: json, re, `from datetime import
# date, timedelta` and `from genlayer import *` already imported by the contract.
#
#   edgar_filing(cik, accession)                         -> one filing, by accession number
#   edgar_first_filing(cik, form, from_day, to_day, item="")
#                                                        -> first filing of a form in a date window
#   xbrl_fact(cik, taxonomy, concept, unit, start, end, as_of)
#                                                        -> one reported XBRL number, as first
#                                                           reported and as last reported by as_of
#
# Every function returns {"found": True, ...}, {"found": False} or {} (UNKNOWN: outage, SEC
# refusal, odd payload, or validators disagreeing). Never a guessed number.
#
# Design rules
#   * Immutable identifiers only: the 10-digit CIK (not a ticker, tickers move) and the EDGAR
#     accession number. Mutable fields (company name, tickers, address, XBRL "frame") are never
#     part of an agreed result.
#   * Only settled history: every date window must close at least GE_SETTLE_DAYS days before the
#     transaction's own UTC date, and only filings with an EDGAR filing date inside the window
#     count. A filing accepted minutes ago may be visible to one validator and not another.
#   * Exact form match. "10-K" means the original annual report; a "10-K/A" amendment or an
#     "NT 10-K" late notice does not satisfy it. Ask for "10-K/A" explicitly if that is what counts.
#   * XBRL values: the same number for the same period is repeated in later filings, and amended
#     or restated in some. xbrl_fact returns BOTH the value as first reported (earliest filing)
#     and as last reported on or before `as_of` (amendments and later comparatives included).
#     The caller decides which one a contract settles on.
#   * No floats. JSON numbers are kept as text and scaled to integers (x1e6) by hand.
#   * Three outcomes, never two. Only the SEC's own clean 404 (an S3 NoSuchKey answer naming the
#     requested key) means "does not exist". A 403 "undeclared automated tool" or rate-limit page,
#     a 5xx, a redirect or an oversized body is UNKNOWN, so a refused validator can never vote "no".
#   * Validators redo the whole read and compare the canonical dict with strict equality.
#   * SEC fair-access policy: a declared User-Agent with a contact address (below), at most 10
#     requests a second. One call here makes 1 request, or up to 1 + GE_MAX_PAGES for very old
#     windows. SEC refuses User-Agents that contain a URL, so the project is named, not linked.

GE_UA = "gledgar/1 clarke-validator-kit info@foreignriches.com"
GE_MAX_BODY = 4_000_000
GE_MAX_PAGES = 3
GE_SETTLE_DAYS = 2
GE_DAY_RE = re.compile(r"(19|20)\d\d-\d\d-\d\d")
GE_ACCN_RE = re.compile(r"\d{10}-\d\d-\d{6}")
GE_TIME_RE = re.compile(r"((?:19|20)\d\d-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d{1,6})?Z")
GE_FORM_RE = re.compile(r"[A-Z0-9][A-Z0-9 -]{0,14}[A-Z0-9](/A)?|[A-Z0-9](/A)?")
GE_ITEM_RE = re.compile(r"\d{1,2}(\.\d\d)?")          # "2.02"; 8-Ks before Aug 2004 used "5", "7"
GE_CONCEPT_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,199}")
GE_UNIT_RE = re.compile(r"[A-Za-z0-9_-]{1,30}(/[A-Za-z0-9_-]{1,30})?")
GE_PAGE_RE = re.compile(r"CIK\d{10}-submissions-\d{3}\.json")
GE_DEC_RE = re.compile(r"(-?)(\d{1,30})(?:\.(\d{1,30}))?(?:[eE]([+-]?\d{1,2}))?")
GE_TAXONOMIES = ("us-gaap", "ifrs-full", "dei", "srt")
GE_PERIODIC = ("10-K", "10-Q", "10-KT", "10-QT", "20-F", "40-F")   # and their /A amendments
GE_OK, GE_MISSING, GE_UNKNOWN = "ok", "missing", "unknown"


def ge_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- argument checks

def ge_cik(cik) -> str:
    """CIK as the 10-digit, zero-padded text EDGAR uses in URLs ("320193" -> "0000320193")."""
    s = str(cik).strip() if isinstance(cik, (str, int)) and not isinstance(cik, bool) else ""
    if not re.fullmatch(r"\d{1,10}", s) or int(s) == 0:
        ge_fail("cik must be the company's numeric SEC CIK (1-10 digits), not a ticker")
    return s.zfill(10)


def ge_day(s, what: str = "day") -> str:
    s = str(s or "").strip()
    if not GE_DAY_RE.fullmatch(s):
        ge_fail(what + " must be YYYY-MM-DD")
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        ge_fail(what + " is not a real calendar date")


def ge_form(form) -> str:
    f = " ".join(str(form or "").strip().upper().split())
    if not GE_FORM_RE.fullmatch(f) or len(f) > 20:
        ge_fail("form must be an EDGAR form type such as 10-K, 10-Q, 8-K or 10-K/A")
    return f


def ge_item(item) -> str:
    i = str(item or "").strip()
    if i and not GE_ITEM_RE.fullmatch(i):
        ge_fail("item must be empty or an 8-K item number such as 2.02 (or 5 for pre-2004 8-Ks)")
    return i


def ge_accession(accession) -> str:
    a = str(accession or "").strip()
    if re.fullmatch(r"\d{18}", a):
        a = a[:10] + "-" + a[10:12] + "-" + a[12:]
    if not GE_ACCN_RE.fullmatch(a):
        ge_fail("accession must look like 0000320193-26-000026")
    return a


def ge_tx_day() -> date:
    """UTC date of the transaction (the same for every validator)."""
    return date.fromisoformat(str(gl.message_raw["datetime"])[:10])


def ge_cutoff() -> str:
    """Latest day a window may close on: GE_SETTLE_DAYS before the transaction's UTC date."""
    return (ge_tx_day() - timedelta(days=GE_SETTLE_DAYS)).isoformat()


def ge_settled(day: str, what: str) -> None:
    if day > ge_cutoff():
        ge_fail(f"{what} must be at least {GE_SETTLE_DAYS} days before the transaction date "
                f"(on or before {ge_cutoff()}): only settled EDGAR history is consensus-safe")


# ---------------------------------------------------------------- numbers and JSON

def ge_dec(x, scale: int):
    """Exact decimal text ("8.98", "478834000000", "1.2E3") -> int(value * 10**scale), half away
    from zero. None for anything that is not plain decimal text (bool, float, NaN, "")."""
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        return None
    m = GE_DEC_RE.fullmatch(str(x).strip())
    if not m:
        return None
    neg, whole, frac, exp = m.group(1), m.group(2), m.group(3) or "", int(m.group(4) or 0)
    digits = int(whole + frac)
    shift = scale + exp - len(frac)
    if shift >= 0:
        v = digits * 10 ** shift
    else:
        d = 10 ** (-shift)
        v = (digits + d // 2) // d
    return -v if neg and v else v


def ge_json(text):
    """JSON with numbers kept as their original text (no float rounding). None if invalid."""
    try:
        return json.loads(text, parse_float=str, parse_int=str, parse_constant=lambda c: None)
    except Exception:
        return None


# ---------------------------------------------------------------- HTTP

def ge_classify(status: int, body: bytes, key: str) -> str:
    """ok / missing / unknown. "missing" only for the SEC's own S3 NoSuchKey 404 naming our key."""
    if status == 200:
        return GE_OK
    if status == 404 and len(body) < 2000:
        t = body.decode("utf-8", "replace")
        if "<Code>NoSuchKey</Code>" in t and f"<Key>{key}</Key>" in t:
            return GE_MISSING
    return GE_UNKNOWN


def ge_get(key: str) -> tuple:
    """GET https://data.sec.gov/<key> -> (kind, parsed JSON or None). Never raises."""
    try:
        r = gl.nondet.web.get("https://data.sec.gov/" + key,
                              headers={"User-Agent": GE_UA, "Accept": "application/json"})
        body = r.body or b""
        if len(body) > GE_MAX_BODY:
            return GE_UNKNOWN, None
        kind = ge_classify(int(r.status), body, key)
        if kind != GE_OK:
            return kind, None
        data = ge_json(body.decode("utf-8", "replace"))
        return (GE_OK, data) if data is not None else (GE_UNKNOWN, None)
    except Exception:
        return GE_UNKNOWN, None


def ge_same(read):
    """Validator rule: run the same read again and require the identical canonical dict."""
    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return validator_fn


# ---------------------------------------------------------------- submissions (filing index)

GE_COLS = ("accessionNumber", "filingDate", "reportDate", "acceptanceDateTime", "form", "items")


def ge_parse_rows(cols):
    """EDGAR columnar filing table -> list of canonical rows, or None if malformed.
    Only fields that do not change after acceptance are kept."""
    try:
        if not isinstance(cols, dict):
            return None
        arrs = [cols[c] for c in GE_COLS]
        if any(not isinstance(a, list) for a in arrs) or len({len(a) for a in arrs}) != 1:
            return None
        rows, seen = [], set()
        for accn, fdate, rdate, acc, form, items in zip(*arrs):
            if not (isinstance(accn, str) and GE_ACCN_RE.fullmatch(accn) and accn not in seen):
                return None
            if not (isinstance(fdate, str) and GE_DAY_RE.fullmatch(fdate)):
                return None
            if not (isinstance(rdate, str) and (rdate == "" or GE_DAY_RE.fullmatch(rdate))):
                return None
            m = GE_TIME_RE.fullmatch(acc) if isinstance(acc, str) else None
            if not m or not isinstance(form, str) or not form.strip() or len(form) > 20:
                return None
            if not isinstance(items, str) or any(i and not GE_ITEM_RE.fullmatch(i) for i in items.split(",")):
                return None
            seen.add(accn)
            rows.append({"accession": accn, "filing_date": fdate, "report_date": rdate,
                         "accepted": m.group(1) + "Z", "form": form, "items": items})
        return rows
    except (KeyError, TypeError):
        return None


def ge_parse_index(data, cik: str):
    """Submissions JSON -> (recent rows, older page list) or None. The CIK must be the one asked."""
    try:
        if not isinstance(data, dict) or str(data["cik"]).zfill(10) != cik:
            return None
        rows = ge_parse_rows(data["filings"]["recent"])
        files = data["filings"].get("files", [])
        if rows is None or not isinstance(files, list):
            return None
        pages = []
        for f in files:
            name, lo, hi = f["name"], f["filingFrom"], f["filingTo"]
            if not (isinstance(name, str) and GE_PAGE_RE.fullmatch(name) and name.startswith("CIK" + cik)):
                return None
            if not all(isinstance(x, str) and GE_DAY_RE.fullmatch(x) for x in (lo, hi)) or lo > hi:
                return None
            pages.append((name, lo, hi))
        return rows, pages
    except (KeyError, TypeError, AttributeError):
        return None


def ge_index(cik: str, need_page):
    """All filings needed for one question: the recent table, plus every older page for which
    need_page(lo, hi, oldest_recent_day) is true. Returns rows, [] when the CIK does not exist,
    or None when the answer is unknown."""
    kind, data = ge_get(f"submissions/CIK{cik}.json")
    if kind == GE_MISSING:
        return []
    parsed = ge_parse_index(data, cik) if kind == GE_OK else None
    if parsed is None:
        return None
    rows, pages = parsed
    oldest = min((r["filing_date"] for r in rows), default="9999-12-31")
    wanted = [p for p in pages if need_page(p[1], p[2], oldest)]
    if len(wanted) > GE_MAX_PAGES:
        return None
    for name, _, _ in wanted:
        kind, page = ge_get("submissions/" + name)
        more = ge_parse_rows(page) if kind == GE_OK else None
        if more is None:
            return None
        rows = rows + more
    if len({r["accession"] for r in rows}) != len(rows):
        return None
    return rows


def ge_read_first(cik: str, form: str, lo: str, hi: str, item: str) -> dict:
    rows = ge_index(cik, lambda plo, phi, oldest: lo <= oldest and plo <= hi and phi >= lo)
    if rows is None:
        return {}
    hits = sorted((r for r in rows if r["form"] == form and lo <= r["filing_date"] <= hi
                   and (not item or item in r["items"].split(","))),
                  key=lambda r: (r["filing_date"], r["accession"]))
    if not hits:
        return {"found": False}
    out = {"found": True, "cik": cik}
    out.update(hits[0])
    out["count"] = len(hits)
    return out


def ge_read_filing(cik: str, accn: str) -> dict:
    yy = int(accn[11:13])
    since = f"{1900 + yy if yy >= 93 else 2000 + yy}-01-01"     # a filing date is never before its accession year
    rows = ge_index(cik, lambda plo, phi, oldest: phi >= since)
    if rows is None:
        return {}
    hit = [r for r in rows if r["accession"] == accn]
    if not hit:
        return {"found": False}
    if hit[0]["filing_date"] > ge_cutoff():
        return {}                                                 # too fresh to agree on yet
    out = {"found": True, "cik": cik}
    out.update(hit[0])
    return out


def edgar_filing(cik, accession) -> dict:
    """One filing, by its accession number, in that company's EDGAR index.
    {"found": True, "cik", "accession", "form", "filing_date", "report_date", "accepted", "items"}
    {"found": False}: the company's index does not list it (or the CIK does not exist)
    {}: unknown, or the filing is newer than the settle window."""
    c, a = ge_cik(cik), ge_accession(accession)

    def read():
        return ge_read_filing(c, a)

    return gl.vm.run_nondet_unsafe(read, ge_same(read))


def edgar_first_filing(cik, form, from_day, to_day, item="") -> dict:
    """The earliest filing of exactly `form` whose EDGAR filing date is in [from_day, to_day]
    (ties: lowest accession number). With `item` (e.g. "2.02"), only filings listing that 8-K item.
    {"found": True, "cik", "accession", "form", "filing_date", "report_date", "accepted", "items", "count"}
    {"found": False}: no such filing in the window. {}: unknown.
    to_day must be at least GE_SETTLE_DAYS before the transaction's UTC date."""
    c, f, i = ge_cik(cik), ge_form(form), ge_item(item)
    lo, hi = ge_day(from_day, "from_day"), ge_day(to_day, "to_day")
    if lo > hi:
        ge_fail("from_day must not be after to_day")
    ge_settled(hi, "to_day")

    def read():
        return ge_read_first(c, f, lo, hi, i)

    return gl.vm.run_nondet_unsafe(read, ge_same(read))


# ---------------------------------------------------------------- XBRL company concept

def ge_parse_concept(data, cik: str, taxonomy: str, concept: str, unit: str, start: str, end: str, as_of: str):
    """companyconcept JSON -> canonical fact dict, {"found": False} when that unit and period was
    not reported in a periodic report filed on or before as_of, None when the payload is odd."""
    try:
        if not isinstance(data, dict) or str(data["cik"]).zfill(10) != cik:
            return None
        if data["taxonomy"] != taxonomy or data["tag"] != concept or not isinstance(data["units"], dict):
            return None
        entries = data["units"].get(unit)
        if entries is None:
            return {"found": False}
        if not isinstance(entries, list):
            return None
        by_accn = {}
        for e in entries:
            if not isinstance(e, dict):
                return None
            if e.get("start", "") != start or e.get("end") != end:
                continue
            accn, form, filed = e["accn"], e["form"], e["filed"]
            if not (isinstance(accn, str) and GE_ACCN_RE.fullmatch(accn) and isinstance(filed, str)
                    and GE_DAY_RE.fullmatch(filed) and isinstance(form, str)):
                return None
            if filed > as_of or form.removesuffix("/A") not in GE_PERIODIC:
                continue
            v = ge_dec(e["val"], 6)
            if v is None:
                return None
            got = {"value_micro": v, "accession": accn, "form": form, "filed": filed}
            if accn in by_accn and by_accn[accn] != got:
                return None                               # one filing, two different values
            by_accn[accn] = got
        if not by_accn:
            return {"found": False}
        order = sorted(by_accn.values(), key=lambda g: (g["filed"], g["accession"]))
        return {"found": True, "cik": cik, "taxonomy": taxonomy, "concept": concept, "unit": unit,
                "start": start, "end": end, "as_of": as_of, "filings": len(order),
                "first": order[0], "latest": order[-1]}
    except (KeyError, TypeError, AttributeError):
        return None


def ge_read_fact(cik, taxonomy, concept, unit, start, end, as_of) -> dict:
    kind, data = ge_get(f"api/xbrl/companyconcept/CIK{cik}/{taxonomy}/{concept}.json")
    if kind == GE_MISSING:
        return {"found": False}
    if kind != GE_OK:
        return {}
    return ge_parse_concept(data, cik, taxonomy, concept, unit, start, end, as_of) or {}


def ge_fact_args(cik, taxonomy, concept, unit, start, end, as_of) -> tuple:
    c = ge_cik(cik)
    t = str(taxonomy or "").strip().lower()
    if t not in GE_TAXONOMIES:
        ge_fail("taxonomy must be one of " + ", ".join(GE_TAXONOMIES))
    k = str(concept or "").strip()
    if not GE_CONCEPT_RE.fullmatch(k):
        ge_fail("concept must be an XBRL element name such as Revenues or EarningsPerShareDiluted")
    u = str(unit or "").strip()
    if not GE_UNIT_RE.fullmatch(u):
        ge_fail("unit must be an XBRL unit such as USD, USD/shares or shares")
    s = "" if str(start or "").strip() == "" else ge_day(start, "start")
    e, a = ge_day(end, "end"), ge_day(as_of, "as_of")
    if s and s >= e:
        ge_fail("start must be before end (leave start empty for a point-in-time value)")
    if a < e:
        ge_fail("as_of must not be before the period end")
    return c, t, k, u, s, e, a


def xbrl_fact(cik, taxonomy, concept, unit, start, end, as_of) -> dict:
    """One number the company reported in XBRL for one period, from SEC's companyconcept API.

    start/end   the period exactly as tagged (start "" for a point-in-time value such as Assets)
    as_of       only filings with an EDGAR filing date on or before this day count; it must be
                at least GE_SETTLE_DAYS before the transaction's UTC date
    Returns {"found": True, "cik", "taxonomy", "concept", "unit", "start", "end", "as_of",
             "filings", "first": {...}, "latest": {...}} where first/latest are
            {"value_micro", "accession", "form", "filed"}: the value in the earliest periodic
            report (10-K, 10-Q, 20-F, 40-F, 10-KT, 10-QT or an /A of one) and in the latest one
            filed on or before as_of. They differ when the figure was restated.
    {"found": False}: not reported for that unit and period by as_of. {}: unknown."""
    c, t, k, u, s, e, a = ge_fact_args(cik, taxonomy, concept, unit, start, end, as_of)
    ge_settled(a, "as_of")

    def read():
        return ge_read_fact(c, t, k, u, s, e, a)

    return gl.vm.run_nondet_unsafe(read, ge_same(read))
# ======================= gledgar v1 - end =======================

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
