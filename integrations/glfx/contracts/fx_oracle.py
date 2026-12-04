# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FxOracle - example contract built on glfx
=========================================

A shared on-chain record of settled exchange rates and macro figures that other contracts can read:

    record_rate("USD", "JPY", "2026-11-27", 0)   -> validators agree exactly on the ECB fixing
    rate("USD", "JPY", "2026-11-27")             -> {"rate_micro": 159541845, "fixing_day": "2026-11-27", ...}
    convert("USD", "JPY", "2026-11-27", 2500000) -> 398854613   (2.5 USD in micro-JPY, from the stored rate)
    record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
    indicator("DEU", "FP.CPI.TOTL.ZG", 2023)     -> {"value_micro": 5946437, "last_updated": "2026-11-11", ...}

A fixing is history, so it is recorded once and then served from storage. An indicator can be
revised by the World Bank; refresh_indicator() re-reads it and keeps the dataset date next to it.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import date, timedelta

# ======================= glfx v1 (MIT) - begin =======================
# Consensus-safe foreign-exchange and macro data for GenLayer Intelligent Contracts.
# Inline this block into a contract (build.py does it). Needs: json, re, `from datetime import
# date, timedelta` and `from genlayer import *` already imported by the contract.
#
#   fx_rate(base, quote, day, lookback_days=0) -> dict   ECB euro reference rate for a past day
#   wb_indicator(country, indicator, year)     -> dict   World Bank indicator value for a past year
#
# Design rules
#   * Only settled data: a fixing day or a year strictly before the transaction's own UTC date.
#     Today's fixing may not be published yet, so one validator could see it and another not.
#   * No floats anywhere. Decimal text from the source is turned into scaled integers by hand,
#     so every validator computes the same number bit for bit.
#   * FX is read from the ECB Data API and from the Frankfurter mirror of the same ECB series.
#     One answering source is enough; two answering sources must match exactly; a source that
#     definitely has no fixing vetoes one that claims a value. Which source answered is NOT part
#     of the result, so validators that reached different sources still agree.
#   * Validators redo the whole read and compare the canonical dict with strict equality.
#   * Outage, malformed payload or disagreement -> {} (no data). Never a guessed or stale number.

GLX_MAX_BODY = 200_000
GLX_MAX_LOOKBACK = 7
GLX_UA = "glfx/1"
GLX_DEC_RE = re.compile(r"(-?)(\d{1,30})(?:\.(\d{1,30}))?(?:[eE]([+-]?\d{1,2}))?")
GLX_DAY_RE = re.compile(r"(19|20)\d\d-\d\d-\d\d")


def glx_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def glx_dec(x, scale: int):
    """Exact decimal text ("1.0957", "2.1E13", "-0.5") -> int(value * 10**scale), half away
    from zero. None for anything that is not plain decimal text (bool, float, NaN, "")."""
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        return None
    m = GLX_DEC_RE.fullmatch(str(x).strip())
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


def glx_ccy(s) -> str:
    s = str(s or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", s):
        glx_fail("currency must be a 3-letter ISO code")
    return s


def glx_day(s) -> date:
    s = str(s or "").strip()
    if not GLX_DAY_RE.fullmatch(s):
        glx_fail("day must be YYYY-MM-DD")
    try:
        return date.fromisoformat(s)
    except ValueError:
        glx_fail("day is not a real calendar date")


def glx_tx_day() -> date:
    """UTC date of the transaction (the same for every validator)."""
    return date.fromisoformat(str(gl.message_raw["datetime"])[:10])


def glx_get(url: str):
    """Non-deterministic GET -> (status, text), or None on any transport problem."""
    try:
        r = gl.nondet.web.get(url, headers={"Accept": "application/json, text/csv", "User-Agent": GLX_UA})
        body = r.body or b""
        if len(body) > GLX_MAX_BODY:
            return None
        return int(r.status), body.decode("utf-8", "replace")
    except Exception:
        return None


def glx_json(text: str):
    """JSON with numbers kept as their original text (no float rounding). None if invalid."""
    try:
        return json.loads(text, parse_float=str, parse_int=str, parse_constant=lambda c: None)
    except Exception:
        return None


# ---------------------------------------------------------------- FX: ECB reference rates

def glx_ecb_url(ccys: list, start: str, end: str) -> str:
    return ("https://data-api.ecb.europa.eu/service/data/EXR/D." + "+".join(ccys) + ".EUR.SP00.A"
            f"?startPeriod={start}&endPeriod={end}&format=csvdata&detail=dataonly")


def glx_mirror_url(ccys: list, start: str, end: str) -> str:
    return (f"https://api.frankfurter.dev/v2/rates?from={start}&to={end}&base=EUR"
            "&quotes=" + ",".join(ccys) + "&providers=ECB")


def glx_parse_ecb(text, ccys: list, start: str, end: str):
    """ECB csvdata -> {day: {ccy: units of ccy per 1 EUR, x1e8}} for days inside [start, end].
    Empty document -> {} (the ECB has no fixing in the window). Malformed -> None."""
    if not isinstance(text, str):
        return None
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n") if ln.strip()]
    if not lines:
        return {}
    head = lines[0].split(",")
    need = ("FREQ", "CURRENCY", "CURRENCY_DENOM", "EXR_TYPE", "EXR_SUFFIX", "TIME_PERIOD", "OBS_VALUE")
    if any(head.count(c) != 1 for c in need):
        return None
    ix = {c: head.index(c) for c in need}
    out = {}
    for ln in lines[1:]:
        f = ln.split(",")
        if len(f) != len(head):
            return None
        if (f[ix["FREQ"]], f[ix["CURRENCY_DENOM"]], f[ix["EXR_TYPE"]], f[ix["EXR_SUFFIX"]]) != ("D", "EUR", "SP00", "A"):
            return None
        day, ccy, v = f[ix["TIME_PERIOD"]], f[ix["CURRENCY"]], glx_dec(f[ix["OBS_VALUE"]], 8)
        if not GLX_DAY_RE.fullmatch(day) or ccy not in ccys or v is None or v <= 0:
            return None
        if not (start <= day <= end):
            continue
        if ccy in out.setdefault(day, {}):
            return None                                   # the same observation twice
        out[day][ccy] = v
    return out


def glx_parse_mirror(data, ccys: list, start: str, end: str):
    """Frankfurter v2 rows -> same shape as glx_parse_ecb. The mirror answers a window that
    starts on a non-fixing day with the previous fixing, so rows outside the window are skipped."""
    if not isinstance(data, list):
        return None
    out = {}
    for row in data:
        if not isinstance(row, dict) or row.get("base") != "EUR":
            return None
        day, ccy, v = row.get("date"), row.get("quote"), glx_dec(row.get("rate"), 8)
        if not isinstance(day, str) or not GLX_DAY_RE.fullmatch(day) or ccy not in ccys or v is None or v <= 0:
            return None
        if not (start <= day <= end):
            continue
        if ccy in out.setdefault(day, {}):
            return None
        out[day][ccy] = v
    return out


def glx_pick(table, ccys: list):
    """Latest day in the table that has every needed currency -> (day, {ccy: e8}) or None."""
    for day in sorted(table, reverse=True):
        if all(c in table[day] for c in ccys):
            return day, {c: table[day][c] for c in ccys}
    return None


def glx_combine(readings: list):
    """readings: one entry per source: (day, rates) = a fixing, "none" = the source answered and
    has no fixing in the window, "down" = no usable answer. Returns the fixing or None."""
    found = [r for r in readings if isinstance(r, tuple)]
    if not found or "none" in readings:
        return None                                       # nothing, or a source contradicts
    if any(r != found[0] for r in found):
        return None                                       # two sources, two different answers
    return found[0]


def glx_cross(eur: dict, base: str, quote: str, scale: int) -> int:
    """quote units per 1 base unit, x10**scale, from units-per-EUR x1e8. Integer maths only."""
    b = 10 ** 8 if base == "EUR" else eur[base]
    q = 10 ** 8 if quote == "EUR" else eur[quote]
    return (q * 10 ** scale + b // 2) // b


def glx_read_fx(base: str, quote: str, start: str, end: str) -> dict:
    """Non-deterministic: one validator's own reading, already canonical."""
    ccys = sorted({base, quote} - {"EUR"})
    readings = []
    for url, parse in ((glx_ecb_url(ccys, start, end), lambda t: glx_parse_ecb(t, ccys, start, end)),
                       (glx_mirror_url(ccys, start, end), lambda t: glx_parse_mirror(glx_json(t), ccys, start, end))):
        got = glx_get(url)
        table = parse(got[1]) if got is not None and got[0] == 200 else None
        if table is None:
            readings.append("down")
        else:
            readings.append(glx_pick(table, ccys) or "none")
    fix = glx_combine(readings)
    if fix is None:
        return {}
    return {"base": base, "quote": quote, "day": end, "fixing_day": fix[0],
            "rate_micro": glx_cross(fix[1], base, quote, 6), "rate_e9": glx_cross(fix[1], base, quote, 9)}


def fx_rate(base, quote, day, lookback_days: int = 0) -> dict:
    """Consensus ECB reference rate: how many `quote` units one `base` unit bought at the fixing.

    day            YYYY-MM-DD, strictly before the transaction's UTC date
    lookback_days  0 = `day` itself must be a fixing day; N (max 7) = use the latest fixing in
                   [day - N, day], e.g. Friday's rate for a Sunday
    Returns {"base", "quote", "day", "fixing_day", "rate_micro", "rate_e9"}, or {} when there
    is no fixing in the window, the sources are unreachable, or they disagree."""
    b, q, d = glx_ccy(base), glx_ccy(quote), glx_day(day)
    if b == q:
        glx_fail("base and quote must differ")
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or not (0 <= lookback_days <= GLX_MAX_LOOKBACK):
        glx_fail(f"lookback_days must be 0-{GLX_MAX_LOOKBACK}")
    if d < date(1999, 1, 4):
        glx_fail("ECB reference rates start on 1999-01-04")
    if d >= glx_tx_day():
        glx_fail("day must be before today (UTC): only published fixings are consensus-safe")
    start, end = (d - timedelta(days=lookback_days)).isoformat(), d.isoformat()

    def read():
        return glx_read_fx(b, q, start, end)

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()

    return gl.vm.run_nondet_unsafe(read, validator_fn)


# ---------------------------------------------------------------- World Bank indicators

def glx_wb_url(country: str, indicator: str, year: int) -> str:
    return f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}?date={year}&format=json"


def glx_parse_wb(data, country: str, indicator: str, year: int):
    """World Bank v2 JSON (numbers as text) -> canonical dict, {} when the Bank answers "no value
    for that year", None when the payload is not what we asked for."""
    try:
        if not isinstance(data, list) or len(data) != 2 or not isinstance(data[0], dict):
            return None
        meta, rows = data
        if "message" in meta:
            return None
        if rows is None:
            return {} if str(meta.get("total")) == "0" else None
        if not isinstance(rows, list) or len(rows) != 1 or str(meta.get("total")) != "1":
            return None
        row = rows[0]
        if (row["countryiso3code"] != country or row["indicator"]["id"] != indicator
                or str(row["date"]) != str(year)):
            return None
        if row["value"] is None:
            return {}
        v = glx_dec(row["value"], 6)
        upd = meta.get("lastupdated")
        if v is None or not isinstance(upd, str) or not GLX_DAY_RE.fullmatch(upd):
            return None
        return {"country": country, "indicator": indicator, "year": year, "value_micro": v, "last_updated": upd}
    except (KeyError, TypeError, IndexError, AttributeError):
        return None


def glx_wb_args(country, indicator, year) -> tuple:
    c = str(country or "").strip().upper()
    i = str(indicator or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", c):
        glx_fail("country must be a 3-letter ISO code such as USA")
    if not re.fullmatch(r"[A-Z0-9]{1,12}(\.[A-Z0-9]{1,12}){1,7}", i):
        glx_fail("indicator must be a World Bank code such as NY.GDP.MKTP.CD")
    if isinstance(year, bool) or not isinstance(year, int) or not (1960 <= year <= 2100):
        glx_fail("year must be a number from 1960")
    return c, i, year


def wb_indicator(country, indicator, year) -> dict:
    """Consensus World Bank indicator value for one country and one past year.
    Returns {"country", "indicator", "year", "value_micro", "last_updated"} or {} (no value
    published, API unreachable, or unexpected payload). `last_updated` is the Bank's own
    dataset date: it is part of the agreed result, so a later revision is visible as such."""
    c, i, y = glx_wb_args(country, indicator, year)
    if y >= glx_tx_day().year:
        glx_fail("year must be before the current year")
    url = glx_wb_url(c, i, y)

    def read():
        got = glx_get(url)
        data = glx_json(got[1]) if got is not None and got[0] == 200 else None
        return glx_parse_wb(data, c, i, y) or {}

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()

    return gl.vm.run_nondet_unsafe(read, validator_fn)
# ======================= glfx v1 - end =======================


class FxOracle(gl.Contract):
    rates: TreeMap[str, str]           # "USD/JPY@2026-11-27" -> json reading
    indicators: TreeMap[str, str]      # "DEU|FP.CPI.TOTL.ZG|2023" -> json reading

    def __init__(self):
        pass

    @gl.public.write
    def record_rate(self, base: str, quote: str, day: str, lookback_days: int) -> dict:
        key = f"{glx_ccy(base)}/{glx_ccy(quote)}@{glx_day(day).isoformat()}"
        if key in self.rates:
            return json.loads(self.rates[key])
        r = fx_rate(base, quote, day, int(lookback_days))
        if not r:
            glx_fail("no agreed ECB fixing for that day (weekend or holiday, unknown currency, or sources unavailable)")
        self.rates[key] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.view
    def rate(self, base: str, quote: str, day: str) -> dict:
        key = f"{glx_ccy(base)}/{glx_ccy(quote)}@{glx_day(day).isoformat()}"
        return json.loads(self.rates[key]) if key in self.rates else {}

    @gl.public.view
    def convert(self, base: str, quote: str, day: str, amount_micro: int) -> int:
        """amount_micro of `base` in micro-units of `quote`, at the stored fixing (rounded half up)."""
        r = self.rate(base, quote, day)
        if not r:
            glx_fail("that rate has not been recorded; call record_rate first")
        if amount_micro < 0:
            glx_fail("amount must not be negative")
        return (int(amount_micro) * r["rate_e9"] + 500_000_000) // 1_000_000_000

    def _indicator(self, country, indicator, year, refresh: bool) -> dict:
        c, i, y = glx_wb_args(country, indicator, int(year))
        key = f"{c}|{i}|{y}"
        if key in self.indicators and not refresh:
            return json.loads(self.indicators[key])
        r = wb_indicator(c, i, y)
        if not r:
            glx_fail("the World Bank has no agreed value for that country, indicator and year")
        self.indicators[key] = json.dumps(r, sort_keys=True)
        return r

    @gl.public.write
    def record_indicator(self, country: str, indicator: str, year: int) -> dict:
        return self._indicator(country, indicator, year, False)

    @gl.public.write
    def refresh_indicator(self, country: str, indicator: str, year: int) -> dict:
        return self._indicator(country, indicator, year, True)

    @gl.public.view
    def indicator(self, country: str, indicator: str, year: int) -> dict:
        c, i, y = glx_wb_args(country, indicator, int(year))
        key = f"{c}|{i}|{y}"
        return json.loads(self.indicators[key]) if key in self.indicators else {}
