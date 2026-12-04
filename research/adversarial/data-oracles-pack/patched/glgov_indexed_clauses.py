# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
IndexedClauses - example contract built on glgov
================================================

Two kinds of clause that settle on official statistics, with real GEN locked and paid out:

  Indexed payment (an inflation escalator, like a CPI-linked rent review or a COLA):
    create_indexed_payment(payee, "bls:CUUR0000SA0", "2024-09", "2025-09", base_amount, "first",
                           "2025-11-30", void_after)       payable: the payer locks a deposit (cap)
    settle(id) pays the payee base_amount x CPI(2025-09) / CPI(2024-09), integer arithmetic,
    capped at the deposit; the rest of the deposit goes back to the payer.

  Trigger (a macro clause: "if euro-area inflation for Oct 2022 was at least 10%, pay"):
    create_trigger(payee, "ecb:ICP/M.U2.N.000000.4.ANR", "2022-10", ">=", 10_000_000, "first",
                   "2026-11-30", void_after)                payable: the amount at stake
    settle(id): yes -> the amount to the payee; no -> back to the payer.

How a clause settles
  * Anyone can call settle(id) once its as_of day is at least 2 days before the transaction date.
    Validators fetch the agency's data themselves and must agree on the exact canonical reading.
  * basis "first": the first published figure. ECB and Statistics Canada prove it from their own
    publication records (see glgov). BLS and the World Bank keep no history, so for them "first"
    is the first reading agreed on chain: readings are stored once and every clause on the same
    (series, period, as_of) settles on that same number, even if the agency revises it later.
    basis "latest": ECB as published on as_of; the others as published when first read on chain.
  * A preliminary figure (BLS footnote "P") never settles; the call reverts until it is final.
  * void: the agency states there is no number (BLS "-", e.g. October 2025 CPI, never collected
    because of the 2025 lapse in appropriations) -> the whole deposit goes back to the payer.
  * unknown (not published yet, outage, refusal, disagreement, unprovable "first") -> the call
    reverts, nothing moves, try again later. After void_after, void(id) returns the deposit.
GEN moves with external transfer messages through a gl.evm.contract_interface (as in glsat).
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import date, timedelta

# ======================= glgov v1 (MIT) - begin =======================
# Consensus-safe official statistics for GenLayer Intelligent Contracts: US BLS, the ECB Data
# Portal (euro-area statistics, with their publication history), the World Bank indicators API and
# Statistics Canada. All key-free. Inline this block into a contract (build.py does it). Needs:
# json, re, `from datetime import date, timedelta` and `from genlayer import *` already imported.
#
#   stat(ref, period, as_of)   -> one published number for one period, from one series
#
#   ref     "bls:CUUR0000SA0"                  BLS series id (CPI-U, unemployment rate, payrolls...)
#           "ecb:ICP/M.U2.N.000000.4.ANR"      ECB dataflow / series key
#           "wb:USA/FP.CPI.TOTL.ZG"            World Bank ISO3 country (or aggregate) / indicator
#           "statcan:41690973"                 Statistics Canada vector number
#   period  "2025-09" (month), "2025-Q3" (quarter) or "2025" (year), as the source labels it
#   as_of   YYYY-MM-DD, at least GG_SETTLE_DAYS before the transaction's UTC date. For ECB series
#           the answer is the value as published on that day (the ECB serves every past version).
#           The other sources serve only their current figure; as_of is checked but not used.
#
# Returns {"found": True, ...}, {"found": False, "status": ...} for a definitive "no number" the
# source states itself, or {} (UNKNOWN: not published yet, outage, refusal, odd payload, or
# validators disagreeing). Never a guessed number, never a float.
#
# Design rules
#   * Fixed identifiers. A series is named by the statistical agency's own code (no search, no
#     labels), the period by its official label, and the library builds byte-for-byte the same
#     request on every validator (BLS: a POST for exactly that calendar year).
#   * Only settled periods: the period must have ended and `as_of` must be GG_SETTLE_DAYS before
#     the transaction's own UTC date, which is the same for every validator.
#   * "Not published yet" is UNKNOWN, never "no". A period the source does not list (yet) makes the
#     call revert, so a release that lands between the leader's and a validator's fetch can only
#     delay a settlement, not flip it. "found": False is reserved for what the agency states:
#     BLS "-" with a footnote (e.g. October 2025, lost to the 2025 lapse in appropriations), a BLS
#     "Series does not exist", the ECB's own "No Series was returned" 404, a World Bank "parameter value
#     is not valid" answer. (A World Bank null cell is UNKNOWN: a later update may fill it.)
#   * Revisions. Every result carries value_e6 (the number on the basis the source can prove) and,
#     where the source can prove it, first_e6: the first published value.
#       ECB      full publication history (includeHistory=true): first = earliest version, value =
#                latest version on or before as_of. Both are fixed history, so validators reading
#                at different times agree. first_e6 is given only if the earliest version the ECB
#                still holds is dated within GG_FIRST_DAYS of the period end (the ECB re-based its
#                labour statistics in Jan 2026 and dropped older versions: those are refused).
#       StatCan  each value carries its release time; first_e6 = value only if it was released
#                within GG_FIRST_DAYS of the period end (so it was never revised after that).
#       BLS, WB  current figure only (first_e6 is null). BLS marks preliminary numbers ("P").
#                A contract that needs "first release" stores the first agreed reading (the
#                example contract does) and checks `preliminary`.
#   * No floats. JSON numbers are kept as text and scaled to integers (x1e6) by hand.
#   * Three outcomes, never two: a refused, throttled or malformed answer is UNKNOWN, so an outage
#     can never vote "no". Validators redo the whole read and compare the canonical dict exactly.

GG_UA = "glgov/1 clarke-validator-kit info@foreignriches.com"
GG_MAX_BODY = 2_000_000
GG_SETTLE_DAYS = 2
GG_FIRST_DAYS = 120
# F-G1/F-G3: a version is accepted as the FIRST release only if it is dated within the normal
# first-release lag for the period's frequency. A bulk re-issue or re-load can sit inside a flat
# 120-day window (the ECB's own HICP history holds June 2024 only in a version of 2024-09-18).
GG_FIRST_DAYS_BY = {"M": 45, "Q": 75, "A": GG_FIRST_DAYS}
GG_DAY_RE = re.compile(r"(19|20)\d\d-\d\d-\d\d")
GG_PERIOD_RE = re.compile(r"((?:19|20)\d\d)(?:-(0[1-9]|1[0-2])|-Q([1-4]))?")
GG_DEC_RE = re.compile(r"(-?)(\d{1,30})(?:\.(\d{1,30}))?(?:[eE]([+-]?\d{1,3}))?")
GG_BLS_RE = re.compile(r"[A-Z0-9]{5,24}")
GG_ECB_FLOW_RE = re.compile(r"[A-Z][A-Z0-9_]{0,19}")
GG_ECB_KEY_RE = re.compile(r"[A-Za-z0-9_]{1,30}(\.[A-Za-z0-9_]{1,30}){0,14}")
GG_WB_C_RE = re.compile(r"[A-Z][A-Z0-9]{2}")
GG_WB_I_RE = re.compile(r"[A-Z0-9]{1,12}(\.[A-Za-z0-9]{1,16}){1,6}")
GG_SC_RE = re.compile(r"[1-9]\d{0,11}")
GG_STAMP_RE = re.compile(r"((?:19|20)\d\d-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d{1,6})?\+00:00")
GG_SC_TIME_RE = re.compile(r"(?:19|20)\d\d-\d\d-\d\dT\d\d:\d\d")
GG_OK, GG_MISSING, GG_UNKNOWN = "ok", "missing", "unknown"
GG_SOURCES = ("bls", "ecb", "wb", "statcan")
GG_SC_FREQ = {"M": 6, "Q": 9, "A": 12}           # StatCan frequencyCode: monthly, quarterly, annual


def gg_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- numbers, JSON, dates

def gg_dec(x, scale: int = 6):
    """Exact decimal text ("337.511", "2.94952520485207", "1.2E3") -> int(value * 10**scale),
    half away from zero. None for anything that is not plain decimal text (bool, float, "-")."""
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        return None
    m = GG_DEC_RE.fullmatch(str(x).strip())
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


def gg_json(text):
    """JSON with numbers kept as their original text (no float rounding). None if invalid."""
    try:
        return json.loads(text, parse_float=str, parse_int=str, parse_constant=lambda c: None)
    except Exception:
        return None


def gg_day(s, what: str = "day") -> str:
    s = str(s or "").strip()
    if not GG_DAY_RE.fullmatch(s):
        gg_fail(what + " must be YYYY-MM-DD")
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        gg_fail(what + " is not a real calendar date")


def gg_period(p) -> tuple:
    """"2025-09" / "2025-Q3" / "2025" -> (label, kind M|Q|A, year, n, first day, last day)."""
    s = str(p or "").strip().upper()
    m = GG_PERIOD_RE.fullmatch(s)
    if not m:
        gg_fail("period must be YYYY-MM (month), YYYY-Qn (quarter) or YYYY (year)")
    y = int(m.group(1))
    if m.group(2):
        k, n, m0, m1 = "M", int(m.group(2)), int(m.group(2)), int(m.group(2))
    elif m.group(3):
        k, n = "Q", int(m.group(3))
        m0, m1 = 3 * n - 2, 3 * n
    else:
        k, n, m0, m1 = "A", 0, 1, 12
    first = date(y, m0, 1)
    last = (date(y + 1, 1, 1) if m1 == 12 else date(y, m1 + 1, 1)) - timedelta(days=1)
    return s, k, y, n, first.isoformat(), last.isoformat()


def gg_tx_day() -> date:
    """UTC date of the transaction (the same for every validator)."""
    return date.fromisoformat(str(gl.message_raw["datetime"])[:10])


def gg_cutoff() -> str:
    """Latest day an as_of may be: GG_SETTLE_DAYS before the transaction's UTC date."""
    return (gg_tx_day() - timedelta(days=GG_SETTLE_DAYS)).isoformat()


def gg_days(a: str, b: str) -> int:
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


# ---------------------------------------------------------------- series references

def gg_ref(ref) -> tuple:
    """"bls:CUUR0000SA0" -> ("bls", ("CUUR0000SA0",), canonical ref). Raises on anything else."""
    s = str(ref or "").strip()
    src, _, rest = s.partition(":")
    src = src.lower()
    if src == "bls" and GG_BLS_RE.fullmatch(rest):
        return src, (rest,), "bls:" + rest
    if src == "ecb":
        flow, _, key = rest.partition("/")
        if GG_ECB_FLOW_RE.fullmatch(flow) and GG_ECB_KEY_RE.fullmatch(key):
            return src, (flow, key), f"ecb:{flow}/{key}"
    if src == "wb":
        c, _, ind = rest.partition("/")
        if GG_WB_C_RE.fullmatch(c) and GG_WB_I_RE.fullmatch(ind):
            return src, (c, ind), f"wb:{c}/{ind}"
    if src == "statcan" and GG_SC_RE.fullmatch(rest):
        return src, (rest,), "statcan:" + rest
    gg_fail("ref must be bls:<series id>, ecb:<dataflow>/<series key>, wb:<ISO3>/<indicator> "
            "or statcan:<vector number>, e.g. bls:CUUR0000SA0")


def gg_args(ref, period, as_of) -> tuple:
    """Validate everything before any request. Returns (source, ids, ref, period tuple, as_of)."""
    src, ids, r = gg_ref(ref)
    p = gg_period(period)
    if src == "wb" and p[1] != "A":
        gg_fail("World Bank indicators are annual: period must be YYYY")
    if src == "bls" and p[1] == "A":
        gg_fail("BLS periods must be YYYY-MM or YYYY-Qn (the keyless v1 API serves no annual averages)")
    a = gg_day(as_of, "as_of")
    if a <= p[5]:
        gg_fail("as_of must be after the end of the period")
    return src, ids, r, p, a


def gg_settled(as_of: str) -> None:
    if as_of > gg_cutoff():
        gg_fail(f"as_of must be at least {GG_SETTLE_DAYS} days before the transaction date "
                f"(on or before {gg_cutoff()}): only settled history is consensus-safe")


# ---------------------------------------------------------------- HTTP

def gg_url(src: str, ids: tuple, p: tuple) -> tuple:
    """(method, url, body) for one question. Pure, so the tests can pin it byte for byte."""
    label, kind, y, n, first, _ = p
    if src == "bls":
        body = '{"seriesid":["%s"],"startyear":"%d","endyear":"%d"}' % (ids[0], y, y)
        return "POST", "https://api.bls.gov/publicAPI/v1/timeseries/data/", body
    if src == "ecb":
        return "GET", (f"https://data-api.ecb.europa.eu/service/data/{ids[0]}/{ids[1]}"
                       f"?startPeriod={label}&endPeriod={label}&includeHistory=true"), ""
    if src == "wb":
        return "GET", (f"https://api.worldbank.org/v2/country/{ids[0]}/indicator/{ids[1]}"
                       f"?format=json&date={y}&per_page=50"), ""
    return "GET", ("https://www150.statcan.gc.ca/t1/wds/rest/getDataFromVectorByReferencePeriodRange"
                   f"?vectorIds={ids[0]}&startRefPeriod={first}&endReferencePeriod={first}"), ""


def gg_fetch(method: str, url: str, body: str) -> tuple:
    """-> (status, body text) or (0, "") on any transport error or oversized answer. Never raises."""
    try:
        h = {"User-Agent": GG_UA, "Accept": "application/json"}
        if method == "POST":
            h["Content-Type"] = "application/json"
            r = gl.nondet.web.post(url, body=body, headers=h)
        else:
            r = gl.nondet.web.get(url, headers=h)
        b = r.body or b""
        if len(b) > GG_MAX_BODY:
            return 0, ""
        return int(r.status), b.decode("utf-8", "replace")
    except Exception:
        return 0, ""


# ---------------------------------------------------------------- parsers (pure, never raise)
# Each returns a canonical dict, {"found": False, "status": ...}, or None (= UNKNOWN).

def gg_parse_bls(status: int, text: str, series: str, p: tuple):
    """BLS public API v1 answer for one series and one calendar year."""
    try:
        if status != 200:
            return None
        d = gg_json(text)
        if not isinstance(d, dict) or d.get("status") != "REQUEST_SUCCEEDED":
            return None                                   # incl. REQUEST_NOT_PROCESSED (daily limit)
        msgs = d.get("message")
        ser = d["Results"]["series"]
        if not isinstance(msgs, list) or not isinstance(ser, list) or len(ser) != 1:
            return None
        s = ser[0]
        if s.get("seriesID") != series or not isinstance(s.get("data"), list):
            return None
        if not s["data"]:
            if msgs == [f"Series does not exist for Series {series}"]:
                return {"found": False, "status": "no_series"}
            return None                                   # e.g. "No Data Available ... Year": not yet
        label, kind, y, n, _, _ = p
        codes = {"M": ["M%02d" % n], "Q": ["Q%02d" % n]}.get(kind, [])
        rows = [r for r in s["data"] if isinstance(r, dict) and r.get("year") == str(y)
                and r.get("period") in codes]
        if len(rows) > 1:
            return None
        if not rows:
            return None                                   # not published (yet)
        r = rows[0]
        notes = []
        for f in r.get("footnotes") or []:
            if not isinstance(f, dict):
                return None
            if f.get("code"):
                notes.append(str(f["code"]))
        note = ",".join(sorted(notes))
        if r.get("value") == "-":
            if not notes:
                return None                               # F-G6: "-" without a footnote says nothing
            return {"found": False, "status": "unavailable", "footnotes": note}
        v = gg_dec(r.get("value"))
        if v is None:
            return None
        return {"found": True, "value_e6": v, "first_e6": None, "preliminary": "P" in notes,
                "footnotes": note, "vintage": "", "vintages": 0}
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def gg_parse_ecb(status: int, text: str, flow: str, key: str, p: tuple, as_of: str):
    """ECB Data Portal SDMX-JSON with includeHistory=true for one series and one period."""
    try:
        if status == 404 and len(text) < 4000:
            if "No Series was returned" in text and f'dataflowId=\\"{flow}\\"' in text:
                return {"found": False, "status": "no_series"}
            return None
        if status != 200:
            return None
        d = gg_json(text)
        if not isinstance(d, dict) or not isinstance(d.get("dataSets"), list):
            return None                                   # incl. the empty 200 for unpublished periods
        st = d["structure"]
        dims = st["dimensions"]["series"]
        parts = key.split(".")
        if len(dims) != len(parts):
            return None
        for dim, part in zip(dims, parts):
            if [v.get("id") for v in dim["values"]] != [part]:
                return None                               # one series, exactly the key asked
        obs_dim = st["dimensions"]["observation"]
        if len(obs_dim) != 1 or [v.get("id") for v in obs_dim[0]["values"]] != [p[0]]:
            return None
        versions = {}
        for ds in d["dataSets"]:
            if ds.get("action") != "Replace":
                return None
            m = GG_STAMP_RE.fullmatch(str(ds.get("validFrom")))
            sers = ds.get("series")
            if not m or not isinstance(sers, dict) or len(sers) != 1:
                return None
            k0 = list(sers)[0]
            if k0 != ":".join(["0"] * len(parts)):
                return None
            obs = sers[k0]["observations"]
            if not isinstance(obs, dict) or list(obs) != ["0"] or not isinstance(obs["0"], list) or not obs["0"]:
                return None
            v = gg_dec(obs["0"][0])
            if v is None:
                return None
            t = m.group(1) + "Z"
            if t in versions and versions[t] != v:
                return None
            versions[t] = v
        if not versions:
            return None
        order = sorted(versions)
        if order[0][:10] > as_of:
            return None              # nothing held on as_of: maybe unpublished, maybe history dropped
        upto = [t for t in order if t[:10] <= as_of]
        first_ok = gg_days(p[5], order[0]) <= GG_FIRST_DAYS_BY[p[1]]          # F-G1
        return {"found": True, "value_e6": versions[upto[-1]],
                "first_e6": versions[order[0]] if first_ok else None,
                "first_published": order[0], "preliminary": False, "footnotes": "",
                "vintage": upto[-1], "vintages": len(upto)}
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        return None


def gg_parse_wb(status: int, text: str, country: str, indicator: str, p: tuple):
    """World Bank indicators API v2 (JSON) for one country, one indicator, one year."""
    try:
        if status != 200:
            return None
        d = gg_json(text)
        if not isinstance(d, list):
            return None
        if len(d) == 1 and isinstance(d[0], dict) and isinstance(d[0].get("message"), list):
            ms = d[0]["message"]
            if len(ms) == 1 and ms[0].get("id") == "120" and ms[0].get("key") == "Invalid value":
                return {"found": False, "status": "no_series"}
            return None
        if len(d) != 2 or not isinstance(d[0], dict) or not isinstance(d[1], list):
            return None
        h = d[0]
        lu = h.get("lastupdated")
        if str(h.get("total")) != "1" or str(h.get("pages")) != "1" or not GG_DAY_RE.fullmatch(str(lu)):
            return None
        if len(d[1]) != 1:
            return None
        r = d[1][0]
        if (r["indicator"]["id"] != indicator or r.get("countryiso3code") != country
                or r.get("date") != str(p[2])):
            return None
        if r.get("value") is None:
            return None              # an empty cell may be filled by a later update: not definitive
        v = gg_dec(r["value"])
        if v is None:
            return None
        return {"found": True, "value_e6": v, "first_e6": None, "preliminary": False,
                "footnotes": str(r.get("obs_status") or ""), "vintage": lu, "vintages": 0}
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def gg_parse_statcan(status: int, text: str, vector: str, p: tuple):
    """Statistics Canada WDS answer for one vector and one reference period."""
    try:
        if status != 200:
            return None
        d = gg_json(text)
        if not isinstance(d, list) or len(d) != 1 or d[0].get("status") != "SUCCESS":
            return None                                   # [] for an unknown vector: not definitive
        o = d[0]["object"]
        if str(o.get("vectorId")) != vector or str(o.get("responseStatusCode")) != "0":
            return None
        pts = [x for x in o["vectorDataPoint"] if x.get("refPer") == p[4]]
        if len(pts) != 1 or len(o["vectorDataPoint"]) != 1:
            return None
        x = pts[0]
        if str(x.get("frequencyCode")) != str(GG_SC_FREQ[p[1]]) or x.get("refPer2") not in ("", None):
            return None
        rt = str(x.get("releaseTime"))
        if not GG_SC_TIME_RE.fullmatch(rt):
            return None
        v = gg_dec(x.get("value"))
        if v is None or str(x.get("scalarFactorCode")) != "0":
            return None
        early = gg_days(p[5], rt) <= GG_FIRST_DAYS_BY[p[1]]                     # F-G3
        return {"found": True, "value_e6": v, "first_e6": v if early else None, "preliminary": False,
                "footnotes": "status%s,symbol%s" % (x.get("statusCode"), x.get("symbolCode")),
                "vintage": rt, "vintages": 0}
    except (KeyError, TypeError, AttributeError, ValueError):
        return None


def gg_parse(src: str, ids: tuple, p: tuple, as_of: str, status: int, text: str):
    if src == "bls":
        return gg_parse_bls(status, text, ids[0], p)
    if src == "ecb":
        return gg_parse_ecb(status, text, ids[0], ids[1], p, as_of)
    if src == "wb":
        return gg_parse_wb(status, text, ids[0], ids[1], p)
    return gg_parse_statcan(status, text, ids[0], p)


def gg_read(src: str, ids: tuple, ref: str, p: tuple, as_of: str) -> dict:
    method, url, body = gg_url(src, ids, p)
    status, text = gg_fetch(method, url, body)
    r = gg_parse(src, ids, p, as_of, status, text)
    if r is None:
        return {}
    out = {"ref": ref, "period": p[0], "as_of": as_of}
    out.update(r)
    return out


def gg_same(read):
    """Validator rule: run the same read again and require the identical canonical dict."""
    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return validator_fn


def stat(ref, period, as_of) -> dict:
    """One official number for one period.
    {"found": True, "ref", "period", "as_of", "value_e6", "first_e6", "preliminary", "footnotes",
     "vintage", "vintages" (+ "first_published" for ECB)}
        value_e6   the value x1e6: ECB as published on as_of, others as published now
        first_e6   the first published value x1e6 where the source proves it (ECB, StatCan), else null
        vintage    ECB: time of the version used; StatCan: release time; WB: database update day
    {"found": False, "status": "unavailable" | "no_series", ...}: stated by the agency
    {}: unknown (not published yet, outage, refusal, odd payload, disagreement)."""
    src, ids, r, p, a = gg_args(ref, period, as_of)
    gg_settled(a)

    def read():
        return gg_read(src, ids, r, p, a)

    return gl.vm.run_nondet_unsafe(read, gg_same(read))


def stat_outcome(reading: dict, basis: str, op: str, threshold_e6: int) -> str:
    """Pure trigger rule: "yes" | "no" | "void" | "unknown".
    basis "latest" uses value_e6; "first" uses first_e6 and is unknown when the source cannot
    prove the first release (a contract may instead pass its own stored first reading as latest).
    A preliminary number never settles. "void": the agency states there is no number."""
    if not isinstance(reading, dict) or not reading:
        return "unknown"
    if reading.get("found") is False:
        return "void" if reading.get("status") in ("unavailable", "no_series") else "unknown"
    if reading.get("preliminary"):
        return "unknown"
    v = reading.get("first_e6") if basis == "first" else reading.get("value_e6")
    if isinstance(v, bool) or not isinstance(v, int):
        return "unknown"
    if op == ">=":
        return "yes" if v >= threshold_e6 else "no"
    if op == "<=":
        return "yes" if v <= threshold_e6 else "no"
    return "unknown"
# ======================= glgov v1 - end =======================

UNKNOWN = "no agreed, final figure yet (not published, preliminary, outage or validators disagree); nothing moved, try again later"


def _addr(a, name: str) -> str:
    s = str(a or "").strip()
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", s):
        gg_fail(name + " must be a 0x address")
    return s


def _int(v, name: str, lo: int, hi: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not (lo <= v <= hi):
        gg_fail(f"{name} must be an integer from {lo} to {hi}")
    return v


def _basis(b) -> str:
    if b not in ("first", "latest"):
        gg_fail("basis must be first (as first published) or latest (as published on as_of)")
    return b


@gl.evm.contract_interface
class _Account:
    """An account on the GenLayer chain. Sending GEN to it is an external message."""
    class View:
        pass

    class Write:
        pass


class IndexedClauses(gl.Contract):
    clauses: TreeMap[str, str]       # "<id>" -> json clause
    readings: TreeMap[str, str]      # "<ref>|<period>|<as_of>" -> json reading (stored once)
    next_id: u256

    def __init__(self):
        self.next_id = u256(0)

    # ------------------------------------------------------------ helpers

    def _pay(self, to: str, amount: int) -> None:
        if amount > 0:
            _Account(Address(to)).emit_transfer(value=u256(amount))

    def _new(self, c: dict) -> int:
        i = int(self.next_id)
        c.update({"id": i, "status": "open", "payer": gl.message.sender_address.as_hex,
                  "deposit": int(gl.message.value)})
        if c["deposit"] <= 0:
            gg_fail("send the GEN to lock with the call (the deposit)")
        self.clauses[str(i)] = json.dumps(c, sort_keys=True)
        self.next_id = u256(i + 1)
        return i

    def _load(self, clause_id: int) -> dict:
        k = str(int(clause_id))
        if k not in self.clauses:
            gg_fail("no such clause")
        return json.loads(self.clauses[k])

    def _save(self, c: dict) -> None:
        self.clauses[str(c["id"])] = json.dumps(c, sort_keys=True)

    def _reading(self, ref: str, period: str, as_of: str) -> dict:
        """Agreed reading, stored once. Unknown is never stored."""
        key = f"{ref}|{period}|{as_of}"
        if key in self.readings:
            return json.loads(self.readings[key])
        r = stat(ref, period, as_of)
        if not r:
            gg_fail(UNKNOWN)
        if r.get("preliminary"):
            return r              # F-G4: never store a preliminary figure (it would freeze the clause)
        self.readings[key] = json.dumps(r, sort_keys=True)
        return r

    def _value(self, r: dict, basis: str):
        """The number a clause settles on, or "void", or None (unknown)."""
        if r.get("found") is False:
            return "void"
        if r.get("preliminary"):
            return None
        if basis == "first" and r["ref"].split(":")[0] in ("ecb", "statcan"):
            return r.get("first_e6")              # proven by the agency's own records, else unknown
        return r.get("value_e6")                  # bls/wb "first": this stored, first agreed reading

    def _check_due(self, as_of: str) -> None:
        if as_of > gg_cutoff():
            gg_fail("too early: this clause can be settled from "
                    f"{(date.fromisoformat(as_of) + timedelta(days=GG_SETTLE_DAYS)).isoformat()} (UTC)")

    def _close(self, c: dict, status: str, to_payee: int, evidence: dict) -> dict:
        self._pay(c["payee"], to_payee)
        self._pay(c["payer"], c["deposit"] - to_payee)
        c.update({"status": status, "paid_to_payee": to_payee, "returned_to_payer": c["deposit"] - to_payee,
                  "evidence": evidence, "settled_at": str(gl.message_raw["datetime"])[:19] + "Z"})
        self._save(c)
        return c

    # ------------------------------------------------------------ clauses

    @gl.public.write.payable
    def create_indexed_payment(self, payee: str, ref: str, base_period: str, target_period: str,
                               base_amount: int, basis: str, as_of: str, void_after: str) -> int:
        _, _, r, pb, a = gg_args(ref, base_period, as_of)
        _, _, _, pt, _ = gg_args(ref, target_period, as_of)
        if pb[1] != pt[1] or pb[0] >= pt[0]:
            gg_fail("base_period and target_period must be the same kind and base before target")
        v = gg_day(void_after, "void_after")
        if v <= a:
            gg_fail("void_after must be after as_of")
        return self._new({"kind": "indexed", "payee": _addr(payee, "payee"), "ref": r,
                          "base_period": pb[0], "target_period": pt[0],
                          "base_amount": _int(base_amount, "base_amount", 1, 2 ** 200),
                          "basis": _basis(basis), "as_of": a, "void_after": v})

    @gl.public.write.payable
    def create_trigger(self, payee: str, ref: str, period: str, op: str, threshold_e6: int,
                       basis: str, as_of: str, void_after: str) -> int:
        _, _, r, p, a = gg_args(ref, period, as_of)
        if op not in (">=", "<="):
            gg_fail("op must be >= or <=")
        v = gg_day(void_after, "void_after")
        if v <= a:
            gg_fail("void_after must be after as_of")
        return self._new({"kind": "trigger", "payee": _addr(payee, "payee"), "ref": r, "period": p[0],
                          "op": op, "threshold_e6": _int(threshold_e6, "threshold_e6", -10 ** 30, 10 ** 30),
                          "basis": _basis(basis), "as_of": a, "void_after": v})

    @gl.public.write
    def settle(self, clause_id: int) -> dict:
        c = self._load(clause_id)
        if c["status"] != "open":
            gg_fail("clause already " + c["status"])
        self._check_due(c["as_of"])
        if c["kind"] == "indexed":
            rb = self._reading(c["ref"], c["base_period"], c["as_of"])
            rt = self._reading(c["ref"], c["target_period"], c["as_of"])
            vb, vt = self._value(rb, c["basis"]), self._value(rt, c["basis"])
            ev = {"base": rb, "target": rt}
            if "void" in (vb, vt):
                return self._close(c, "void", 0, ev)
            if not isinstance(vb, int) or not isinstance(vt, int) or vb <= 0 or vt < 0:
                gg_fail(UNKNOWN)
            owed = c["base_amount"] * vt // vb
            ev.update({"base_e6": vb, "target_e6": vt, "owed": owed})
            return self._close(c, "paid", min(owed, c["deposit"]), ev)
        r = self._reading(c["ref"], c["period"], c["as_of"])
        v = self._value(r, c["basis"])
        if v == "void":
            return self._close(c, "void", 0, {"reading": r})
        if not isinstance(v, int):
            gg_fail(UNKNOWN)
        hit = v >= c["threshold_e6"] if c["op"] == ">=" else v <= c["threshold_e6"]
        return self._close(c, "yes" if hit else "no", c["deposit"] if hit else 0,
                           {"reading": r, "value_e6": v})

    @gl.public.write
    def void(self, clause_id: int) -> dict:
        """After void_after, an open clause that never settled returns the deposit to the payer."""
        c = self._load(clause_id)
        if c["status"] != "open":
            gg_fail("clause already " + c["status"])
        if gg_tx_day().isoformat() <= c["void_after"]:
            gg_fail("void is possible only after " + c["void_after"])
        return self._close(c, "voided", 0, {})

    @gl.public.write
    def record(self, ref: str, period: str, as_of: str) -> dict:
        """Read and store one official figure (stored once; unknown reverts)."""
        _, _, r, p, a = gg_args(ref, period, as_of)
        return self._reading(r, p[0], a)

    # ------------------------------------------------------------ views

    @gl.public.view
    def clause(self, clause_id: int) -> dict:
        k = str(int(clause_id))
        return json.loads(self.clauses[k]) if k in self.clauses else {}

    @gl.public.view
    def clause_count(self) -> int:
        return int(self.next_id)

    @gl.public.view
    def reading(self, ref: str, period: str, as_of: str) -> dict:
        _, _, r, p, a = gg_args(ref, period, as_of)
        key = f"{r}|{p[0]}|{a}"
        return json.loads(self.readings[key]) if key in self.readings else {}
