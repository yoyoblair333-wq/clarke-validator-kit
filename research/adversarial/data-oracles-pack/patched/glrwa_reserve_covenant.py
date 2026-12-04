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

# ======================= glrwa v1 (MIT) - begin =======================
# Consensus-safe reserve and attestation facts for stablecoins and tokenised funds, for GenLayer
# Intelligent Contracts. Inline this block into a contract (build.py does it). Needs: json, re,
# `from datetime import date, timedelta` and `from genlayer import *` imported by the contract.
#
#   rw_latest(source)              -> the newest report the source publishes that is old enough to
#                                     agree on (or, for a live attestation feed, the live snapshot)
#   rw_report(source, report_date) -> one dated, finalised past report
#   rw_documents(source)           -> the issuer's index of signed attestation reports (date, report
#                                     name, attestor, document URL); the figures inside are PDF-only
#   rw_holdings(source)            -> reserve composition from a fund's published holdings file
#
# Each returns {"found": True, ...}, {"found": False} or {} (UNKNOWN). Never a guessed number.
#
# Design rules
#   * Fixed sources. A contract names a source id from RW_SOURCES; it never passes a URL. Each id
#     maps to one issuer's own key-free JSON endpoint, so validators read the same document and a
#     caller cannot point the contract at a page it controls.
#   * One typed fact, the same shape for every issuer: report_date, reserves, liabilities (what
#     the tokens or shares are owed, as published), supply (tokens or shares outstanding),
#     coverage_bps = reserves / liabilities in basis points (half up), composition [[category, amount], ...],
#     attestor, unit. Amounts are integers x1e6 in the ISSUER'S OWN UNIT ("_micro"), exactly as
#     published: no conversion, no price feed, no rounding beyond the 6th decimal.
#   * Internal-consistency gate. A reserve page that is half-updated is worse than an outage:
#     before a fact is agreed, glrwa checks the issuer's own arithmetic (Tether: top-level
#     categories sum to total assets and assets - liabilities = equity, to the dollar; Superstate:
#     AUM = shares x NAV within one cent per million shares; Hashnote: balance and supply x price
#     within 0.1%). A page that fails its own arithmetic is UNKNOWN, not a breach.
#   * Only settled history for dated reports. A daily report must be at least RW_SETTLE_DAYS old
#     (relative to the transaction's UTC date): Superstate prints today's row early and rewrites
#     it, so "today" is not yet a fact. Quarterly reports are fixed once published.
#   * Rolling windows are not "not found". Hashnote serves only its latest ~45 daily rounds; a
#     date older than the oldest round served is UNKNOWN (aged out), never {"found": False}.
#   * Live feeds keep only what is stable. The TrueUSD real-time attestation rewrites its
#     `updatedAt` every couple of minutes with the same totals; the agreed fact keeps the totals,
#     the ripcord flag and the UTC day of `updatedAt`, not the second.
#   * Three outcomes, never two. Only a well-formed payload that lacks the asked date is
#     {"found": False}. A 4xx/5xx, a bot wall, a redirect, invalid JSON, an oversized body or a
#     failed consistency check is UNKNOWN ({}), so a refused validator can never vote "no".
#   * No floats. JSON numbers are kept as text and scaled to integers by hand.
#   * Validators redo the read and compare the canonical dict with strict equality. No LLM.
#   * PDFs: GenVM fetches them fine, but text extraction depends on font encodings and layout,
#     so no figure is read from a PDF. rw_documents gives the document URL and attestor from the
#     issuer's own index instead (see README, "PDF decision").

RW_UA = "glrwa/1 clarke-validator-kit info@foreignriches.com"
RW_MAX_BODY = 2_000_000
RW_SETTLE_DAYS = 2
RW_DAY_RE = re.compile(r"(19|20)\d\d-\d\d-\d\d")
RW_DEC_RE = re.compile(r"(-?)(\d{1,30})(?:\.(\d{1,30}))?(?:[eE]([+-]?\d{1,2}))?")
RW_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December")

# source id -> fixed facts about the source (not fetched: written here and reviewed in the README)
RW_SOURCES = {
    "tether-usdt": {"issuer": "Tether International", "asset": "USDT", "unit": "USD", "kind": "quarterly",
                    "url": "https://tether.to/page-data/en/transparency/page-data.json"},
    "superstate-ustb": {"issuer": "Superstate (USTB fund)", "asset": "USTB", "unit": "USD", "kind": "fund-nav",
                        "fund": 1, "url": "https://api.superstate.com/v1/funds/1/nav-daily",
                        "holdings": "https://api.superstate.com/v2/funds/1/holdings"},
    "superstate-uscc": {"issuer": "Superstate (USCC fund)", "asset": "USCC", "unit": "USD", "kind": "fund-nav",
                        "fund": 2, "url": "https://api.superstate.com/v1/funds/2/nav-daily",
                        "holdings": "https://api.superstate.com/v2/funds/2/holdings"},
    "hashnote-usyc": {"issuer": "Hashnote (USYC)", "asset": "USYC", "unit": "USD", "kind": "fund-round",
                      "url": "https://usyc.hashnote.com/api/price-reports"},
    "trueusd-tusd": {"issuer": "TrueUSD", "asset": "TUSD", "unit": "USD", "kind": "live",
                     "url": "https://api.real-time-reserves.verinumus.io/v1/chainlink/proof-of-reserves/TrueUSD"},
}
RW_OK, RW_UNKNOWN = "ok", "unknown"


def rw_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- arguments and time

def rw_source(source) -> str:
    s = str(source or "").strip().lower()
    if s not in RW_SOURCES:
        rw_fail("source must be one of " + ", ".join(sorted(RW_SOURCES)))
    return s


def rw_day(s, what: str = "report_date") -> str:
    s = str(s or "").strip()
    if not RW_DAY_RE.fullmatch(s):
        rw_fail(what + " must be YYYY-MM-DD")
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        rw_fail(what + " is not a real calendar date")


def rw_tx_day() -> date:
    """UTC date of the transaction (the same for every validator)."""
    return date.fromisoformat(str(gl.message_raw["datetime"])[:10])


def rw_cutoff() -> str:
    return (rw_tx_day() - timedelta(days=RW_SETTLE_DAYS)).isoformat()


def rw_age_days(day: str) -> int:
    return (rw_tx_day() - date.fromisoformat(day)).days


# ---------------------------------------------------------------- numbers and JSON

def rw_dec(x, scale: int = 6):
    """Exact decimal text -> int(value * 10**scale), half away from zero. Accepts "$1,234.50",
    "-$17,906,100.00", "1.2E3". None for anything else (bool, float, NaN, "", null)."""
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        return None
    m0 = re.fullmatch(r"(-?)\$?([0-9][0-9.,eE+-]*)", str(x).strip())
    if not m0:
        return None
    t = m0.group(2)
    if "," in t:
        if not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", t):
            return None
        t = t.replace(",", "")
    m = RW_DEC_RE.fullmatch(m0.group(1) + t)
    if not m:
        return None
    sign, whole, frac, exp = m.group(1), m.group(2), m.group(3) or "", int(m.group(4) or 0)
    digits = int(whole + frac)
    shift = scale + exp - len(frac)
    if shift >= 0:
        v = digits * 10 ** shift
    else:
        d = 10 ** (-shift)
        v = (digits + d // 2) // d
    return -v if sign and v else v


def rw_json(text):
    """JSON with numbers kept as their original text (no float rounding). None if invalid."""
    try:
        return json.loads(text, parse_float=str, parse_int=str, parse_constant=lambda c: None)
    except Exception:
        return None


def rw_mdy(s):
    """"11/30/2026" -> "2026-11-30" (Superstate dates); None if malformed."""
    m = re.fullmatch(r"(\d\d)/(\d\d)/((?:19|20)\d\d)", str(s or ""))
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError:
        return None


def rw_long_date(s):
    """"September 30, 2026" or "30 September 2026" -> "2026-09-30"; None if malformed."""
    t = " ".join(str(s or "").replace(",", " ").split())
    m = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}) ((?:19|20)\d\d)", t) or None
    if m:
        mon, d, y = m.group(1), m.group(2), m.group(3)
    else:
        m = re.fullmatch(r"(\d{1,2}) ([A-Z][a-z]+) ((?:19|20)\d\d)", t)
        if not m:
            return None
        d, mon, y = m.group(1), m.group(2), m.group(3)
    if mon not in RW_MONTHS:
        return None
    try:
        return date(int(y), RW_MONTHS.index(mon) + 1, int(d)).isoformat()
    except ValueError:
        return None


def rw_epoch_day(ts):
    """Unix seconds (text) -> UTC calendar day, without the host's time zone."""
    if not isinstance(ts, str) or not re.fullmatch(r"\d{9,11}", ts):
        return None
    return (date(1970, 1, 1) + timedelta(days=int(ts) // 86400)).isoformat()


def rw_coverage_bps(reserves: int, liabilities: int):
    """reserves / liabilities in basis points, rounded half up (so a fund whose AUM is a few
    micro-dollars below shares x NAV reads 10000, not 9999); None when liabilities is not positive."""
    if liabilities <= 0:
        return None
    return (2 * reserves * 10000 + liabilities) // (2 * liabilities)


# ---------------------------------------------------------------- HTTP

def rw_get(url: str) -> tuple:
    """GET a fixed source URL -> (ok|unknown, parsed JSON or None). Never raises. Only a 200 with
    valid JSON is usable; every other answer is UNKNOWN (no source here has a trustworthy 404)."""
    try:
        r = gl.nondet.web.get(url, headers={"User-Agent": RW_UA, "Accept": "application/json"})
        body = r.body or b""
        if int(r.status) != 200 or len(body) > RW_MAX_BODY:
            return RW_UNKNOWN, None
        data = rw_json(body.decode("utf-8", "replace"))
        return (RW_OK, data) if data is not None else (RW_UNKNOWN, None)
    except Exception:
        return RW_UNKNOWN, None


def rw_same(read):
    """Validator rule: run the same read again and require the identical canonical dict."""
    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return validator_fn


def rw_fact(source: str, report_date: str, reserves: int, liabilities: int, supply: int,
            composition: list, attestor: str, document: str, extra: dict) -> dict:
    meta = RW_SOURCES[source]
    out = {"found": True, "source": source, "issuer": meta["issuer"], "asset": meta["asset"],
           "unit": meta["unit"], "kind": meta["kind"], "report_date": report_date,
           "reserves_micro": reserves, "liabilities_micro": liabilities, "supply_micro": supply,
           "coverage_bps": rw_coverage_bps(reserves, liabilities), "composition": composition,
           "attestor": attestor, "document": document}
    out.update(extra)
    return out


# ---------------------------------------------------------------- Tether (quarterly, Gatsby page-data)

def rw_rich_text(node) -> str:
    """Contentful rich text JSON (as text) -> its plain text, paragraphs joined by a space."""
    doc = json.loads(node["content"]["raw"])
    parts = []
    for p in doc["content"]:
        parts.append("".join(x.get("value", "") for x in p.get("content", []) if x.get("nodeType") == "text"))
    return " ".join(parts).strip()


def rw_attestor_from_logo(url) -> str:
    """Tether marks each report with the attestor's logo file ("BDO_Deutsche_Warentreuhand_Logo.svg.png").
    The name is taken from that file name only when it has the "<Name>_Logo" form; otherwise ""."""
    name = str(url or "").rsplit("/", 1)[-1]
    m = re.fullmatch(r"([A-Za-z][A-Za-z_]{1,60}?)_(?:Logo|logo)\.[a-z]{3,4}(?:\.[a-z]{3,4})?", name)
    return m.group(1).replace("_", " ") if m else ""


def rw_tether_reports(data):
    """page-data -> list of report index entries (newest first as published), or None."""
    nodes = data["result"]["data"]["reports"]["nodes"]
    out, seen = [], set()
    for n in nodes:
        d = rw_long_date(n["reportDate"])
        url = n["reportFile"]["file"]["url"]
        if d is None or d in seen or not isinstance(url, str) or not url.startswith("//") or not url.endswith(".pdf"):
            return None
        seen.add(d)
        author = (n.get("reportAuthor") or {}).get("file", {}).get("url", "")
        out.append({"report_date": d, "report_name": " ".join(str(n["reportName"]).split()),
                    "attestor": rw_attestor_from_logo(author), "document": "https:" + url})
    return out


def rw_parse_tether(data):
    """Tether transparency page-data -> canonical latest quarterly fact, or None (unknown)."""
    try:
        d = data["result"]["data"]
        text = {n["name"]: rw_rich_text(n) for n in d["pageText"]["nodes"]}
        rdate = rw_long_date(text["ReportDate"])
        assets, liab, equity = (rw_dec(text[k], 6) for k in ("ReportAssets", "ReportLiabilities", "ReportEquity"))
        if rdate is None or None in (assets, liab, equity) or min(assets, liab) <= 0:
            return None
        if assets - liab != equity:
            return None                                       # the page's own balance sheet must close
        top, sub = {}, {}
        for n in d["enBreakdown"]["nodes"]:
            title = " ".join(str(n["title"]).split())
            v = rw_dec(n["value"], 6)
            if not title or v is None or v < 0:
                return None
            parent = n.get("contentfulparent")
            bucket = sub if parent else top
            key = (" ".join(str(parent["title"]).split()) + " / " + title) if parent else title
            if key in bucket:
                return None
            bucket[key] = v
        if sum(top.values()) != assets:
            return None                                       # categories must add up to total assets
        for k in sub:
            if k.split(" / ")[0] not in top:
                return None
        reports = rw_tether_reports(data)
        if reports is None:
            return None
        this = [r for r in reports if r["report_date"] == rdate]
        if len(this) != 1:
            return None                                       # figures and report list out of step
        comp = sorted([k, v] for k, v in list(top.items()) + list(sub.items()))
        return rw_fact("tether-usdt", rdate, assets, liab, 0, comp, this[0]["attestor"], this[0]["document"],
                       {"equity_micro": equity, "report_name": this[0]["report_name"]})
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        return None


# ---------------------------------------------------------------- Superstate (daily NAV)

def rw_parse_nav_rows(data, fund: int):
    """nav-daily JSON -> {day: row} or None. Rows must be for this fund, unique per day."""
    if not isinstance(data, list):
        return None
    rows = {}
    for e in data:
        if not isinstance(e, dict) or str(e.get("fund_id")) != str(fund):
            return None
        day = rw_mdy(e.get("net_asset_value_date"))
        nav, aum, shares = (rw_dec(e.get(k), 6) for k in ("net_asset_value", "assets_under_management", "outstanding_shares"))
        if day is None or None in (nav, aum, shares) or nav <= 0 or aum < 0 or shares < 0:
            return None
        if day in rows:
            return None
        rows[day] = {"nav_micro": nav, "aum_micro": aum, "shares_micro": shares}
    return rows


def rw_nav_fact(source: str, day: str, row: dict):
    nav, aum, shares = row["nav_micro"], row["aum_micro"], row["shares_micro"]
    value = (shares * nav + 500_000) // 1_000_000                  # shares x NAV, in micro-USD
    tolerance = max(10_000, shares // 10 ** 8)                      # one cent per million shares, min 1 cent
    extra = {"nav_micro": nav}
    if abs(aum - value) > tolerance:
        extra["consistent"] = False                                # F-R1: agreed, flagged, never "ok"
    return rw_fact(source, day, aum, value, shares, [], "", RW_SOURCES[source]["url"], extra)


def rw_read_superstate(source: str, day: str, latest: bool) -> dict:
    meta = RW_SOURCES[source]
    lo = (date.fromisoformat(day) - timedelta(days=10)).isoformat() if latest else day
    kind, data = rw_get(f"{meta['url']}?start_date={lo}&end_date={day}")
    rows = rw_parse_nav_rows(data, meta["fund"]) if kind == RW_OK else None
    if rows is None:
        return {}
    rows = {d: r for d, r in rows.items() if lo <= d <= day}
    if not rows:
        return {"found": False}
    pick = max(rows) if latest else day
    if pick not in rows:
        return {"found": False}
    return rw_nav_fact(source, pick, rows[pick]) or {}


# ---------------------------------------------------------------- Hashnote USYC (daily rounds)

def rw_parse_rounds(data):
    """price-reports JSON -> list of rounds {round, day, balance, supply, price} or None."""
    if not isinstance(data, dict) or data.get("entity") != "usyc_price_report" or not isinstance(data.get("data"), list):
        return None
    out, seen = [], set()
    for e in data["data"]:
        if not isinstance(e, dict):
            return None
        rid, day = e.get("roundId"), rw_epoch_day(e.get("timestamp"))
        bal, sup, price = rw_dec(e.get("balance"), 6), rw_dec(e.get("totalSupply"), 6), rw_dec(e.get("price"), 18)
        tx = e.get("txhash")
        if not (isinstance(rid, str) and rid.isdigit()) or day is None or None in (bal, sup, price):
            return None
        if not (isinstance(tx, str) and re.fullmatch(r"0x[0-9a-f]{64}", tx)) or rid in seen or price <= 0:
            return None
        seen.add(rid)
        out.append({"round": int(rid), "day": day, "balance_micro": bal, "supply_micro": sup,
                    "price_e18": price, "txhash": tx})
    return out


def rw_round_fact(r: dict):
    value = (r["supply_micro"] * r["price_e18"] + 5 * 10 ** 17) // 10 ** 18     # supply x price, micro-USD
    if value <= 0:
        return None
    extra = {"round": r["round"], "price_e18": r["price_e18"], "onchain_tx": r["txhash"]}
    if abs(r["balance_micro"] - value) * 1000 > value:
        extra["consistent"] = False                                            # F-R1: off by more than 0.1%
    return rw_fact("hashnote-usyc", r["day"], r["balance_micro"], value, r["supply_micro"], [], "",
                   RW_SOURCES["hashnote-usyc"]["url"], extra)


def rw_read_hashnote(day: str, latest: bool) -> dict:
    kind, data = rw_get(RW_SOURCES["hashnote-usyc"]["url"])
    rounds = rw_parse_rounds(data) if kind == RW_OK else None
    if not rounds:
        return {}
    if not latest and day < min(r["day"] for r in rounds):
        return {}                                   # aged out of the rolling window: unknown, not "no"
    pool = [r for r in rounds if (r["day"] <= day if latest else r["day"] == day)]
    if not pool:
        return {"found": False}
    return rw_round_fact(max(pool, key=lambda r: r["round"])) or {}


# ---------------------------------------------------------------- TrueUSD (live attestation feed)

def rw_parse_trueusd(data):
    try:
        if not isinstance(data, dict) or data["accountName"] != "TrueUSD":
            return None
        trust, token = rw_dec(data["totalTrust"], 6), rw_dec(data["totalToken"], 6)
        upd = str(data["updatedAt"])
        if None in (trust, token) or token <= 0 or not re.fullmatch(r"(19|20)\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,6})?Z", upd):
            return None
        ripcord = data["ripcord"]
        if not isinstance(ripcord, bool) or not isinstance(data.get("ripcordDetails", []), list):
            return None
        chains = []
        for t in data["token"]:
            v = rw_dec(t["totalTokenByChain"], 6)
            if v is None:
                return None
            chains.append([" ".join(str(t["tokenName"]).split()), v])
        if abs(sum(v for _, v in chains) - token) > 1000:     # per-chain supply must add up (to 0.1 cent)
            return None
        return rw_fact("trueusd-tusd", upd[:10], trust, token, token, sorted(chains), "",
                       RW_SOURCES["trueusd-tusd"]["url"],
                       {"ripcord": ripcord, "ripcord_details": sorted(str(x) for x in data.get("ripcordDetails", []))})
    except (KeyError, TypeError, AttributeError):
        return None


# ---------------------------------------------------------------- readers

def rw_read(source: str, day: str, latest: bool) -> dict:
    kind = RW_SOURCES[source]["kind"]
    if kind == "fund-nav":
        return rw_read_superstate(source, day, latest)
    if kind == "fund-round":
        return rw_read_hashnote(day, latest)
    st, data = rw_get(RW_SOURCES[source]["url"])
    if st != RW_OK:
        return {}
    fact = rw_parse_tether(data) if kind == "quarterly" else rw_parse_trueusd(data)
    if fact is None:
        return {}
    if not latest and fact["report_date"] != day:
        return {"found": False} if kind == "quarterly" and day > fact["report_date"] else {}
    return fact


def rw_latest(source) -> dict:
    """The newest report this source publishes that validators can agree on.
    Daily sources: the newest row dated at least RW_SETTLE_DAYS before the transaction day.
    Quarterly (Tether): the current quarterly figures. Live (TrueUSD): the live snapshot, dated by
    the UTC day of its updatedAt. {} = unknown."""
    s = rw_source(source)

    def read():
        return rw_read(s, rw_cutoff(), True)

    return gl.vm.run_nondet_unsafe(read, rw_same(read))


def rw_report(source, report_date) -> dict:
    """One dated report. Daily sources: that day's row (must be >= RW_SETTLE_DAYS old).
    Tether: only the quarter currently on the page carries figures; an earlier quarter is {} here
    (its figures are PDF-only, see rw_documents) and a later one is {"found": False}.
    TrueUSD: live only, so a past day is {} (not recorded by the source)."""
    s, d = rw_source(source), rw_day(report_date)
    if RW_SOURCES[s]["kind"] in ("fund-nav", "fund-round") and d > rw_cutoff():
        rw_fail(f"report_date must be at least {RW_SETTLE_DAYS} days before the transaction date "
                f"(on or before {rw_cutoff()}): the newest daily rows are still being written")

    def read():
        return rw_read(s, d, False)

    return gl.vm.run_nondet_unsafe(read, rw_same(read))


def rw_documents(source) -> dict:
    """Tether's index of attestation reports: {"found": True, "source", "reports": [{report_date,
    report_name, attestor, document}, ...] oldest first}. Other sources publish none: {"found": False}."""
    s = rw_source(source)
    if RW_SOURCES[s]["kind"] != "quarterly":
        return {"found": False}

    def read():
        st, data = rw_get(RW_SOURCES[s]["url"])
        try:
            reps = rw_tether_reports(data) if st == RW_OK else None
        except (KeyError, TypeError, AttributeError):
            reps = None
        if not reps:
            return {}
        return {"found": True, "source": s, "reports": sorted(reps, key=lambda r: r["report_date"])}

    return gl.vm.run_nondet_unsafe(read, rw_same(read))


def rw_parse_holdings(data):
    """Superstate holdings JSON -> {"as_of", "composition": [[category, amount_micro], ...]} or None.
    Category = the security / asset name with a trailing MM/DD/YYYY maturity removed, so 36 T-bill
    lines become one "U.S. Treasury Bill" line. Rows without an amount (a "Portfolio" summary) are skipped."""
    try:
        as_of = rw_mdy(data["as_of_date"])
        if as_of is None or not isinstance(data["holdings"], list):
            return None
        comp = {}
        for h in data["holdings"]:
            name = h.get("Security Name", h.get("Asset"))
            raw = h.get("Base Value/Cost", h.get("Notional Value"))
            if not isinstance(name, str) or not name.strip():
                return None
            if raw is None:
                continue
            v = rw_dec(raw, 6)
            if v is None:
                return None
            cat = re.sub(r"\s+\d\d/\d\d/(19|20)\d\d$", "", " ".join(name.split()))
            comp[cat] = comp.get(cat, 0) + v
        if not comp:
            return None
        return {"as_of": as_of, "composition": sorted([k, v] for k, v in comp.items())}
    except (KeyError, TypeError, AttributeError):
        return None


def rw_holdings(source) -> dict:
    """Reserve composition from a Superstate fund's latest holdings file:
    {"found": True, "source", "unit", "as_of", "composition", "total_micro"}. {"found": False} for
    sources without a holdings file (Tether's composition comes with rw_latest). {} = unknown."""
    s = rw_source(source)
    if "holdings" not in RW_SOURCES[s]:
        return {"found": False}

    def read():
        st, data = rw_get(RW_SOURCES[s]["holdings"])
        h = rw_parse_holdings(data) if st == RW_OK else None
        if h is None:
            return {}
        return {"found": True, "source": s, "unit": RW_SOURCES[s]["unit"], "as_of": h["as_of"],
                "composition": h["composition"], "total_micro": sum(v for _, v in h["composition"])}

    return gl.vm.run_nondet_unsafe(read, rw_same(read))
# ======================= glrwa v1 (MIT) - end =========================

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
