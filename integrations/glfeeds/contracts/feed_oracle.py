# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FeedOracle - example contract built on glfeeds
==============================================

A shared on-chain cache of consensus readings any other contract can read:

    update_price("BTC", "USD")            -> validators agree on a 3-source median (+-0.5%)
    price("BTC", "USD")                   -> {"micro": 59135265000, "at": "...", "sources": [...]}
    record_weather(34.58, -118.12, "2026-11-01")   -> settled daily weather, agreed exactly
    weather(34.58, -118.12, "2026-11-01") -> {"precip_mm_x10": 73, "tmax_c_x10": 160, ...}

Prices refresh at most every 10 minutes per pair; a weather day is recorded once (it is history).
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import math
import re
from datetime import datetime, timedelta, timezone

# ======================= glfeeds v1 (MIT) - begin =======================
# Consensus-safe external data for GenLayer Intelligent Contracts.
# Inline this block into a contract (build.py does it). Needs: json, math, re
# and `from genlayer import *` already imported by the contract.
#
#   price_micro(base, quote, tol_bps=50, min_sources=2) -> int     price x 1e6, agreed by validators
#   weather_day(lat, lon, day)                          -> dict    settled daily weather, agreed exactly
#
# Design rules
#   * Several independent public sources, median, outlier drop: one bad API cannot move the price.
#   * Validators re-read the sources themselves and accept the leader's number only if their own
#     reading is within tol_bps; the agreed value is the leader's, so state is deterministic.
#   * Weather comes from the ERA5 archive (settled history, not forecasts) and is rounded to fixed
#     precision, so honest validators agree EXACTLY.
#   * Every parser is pure, total and strict: anything unexpected -> None, never an exception.

GLF_PRICE_SOURCES = ("coinbase", "kraken", "coingecko")
GLF_COINGECKO_IDS = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana", "USDC": "usd-coin",
                     "LINK": "chainlink", "AVAX": "avalanche-2", "DOGE": "dogecoin"}
GLF_KRAKEN_ALIAS = {"BTC": "XBT", "DOGE": "XDG"}
GLF_OUTLIER_PCT = 5.0
GLF_MAX_BODY = 200_000


def glf_num(x):
    """Finite positive float, else None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def glf_sym(s) -> str:
    s = str(s or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,10}", s):
        raise gl.vm.UserError("[EXPECTED] symbol must be 2-10 letters/digits")
    return s


def glf_urls(base: str, quote: str) -> dict:
    kb = GLF_KRAKEN_ALIAS.get(base, base)
    kq = GLF_KRAKEN_ALIAS.get(quote, quote)
    u = {"coinbase": f"https://api.coinbase.com/v2/prices/{base}-{quote}/spot",
         "kraken": f"https://api.kraken.com/0/public/Ticker?pair={kb}{kq}"}
    if base in GLF_COINGECKO_IDS:
        u["coingecko"] = (f"https://api.coingecko.com/api/v3/simple/price?ids={GLF_COINGECKO_IDS[base]}"
                          f"&vs_currencies={quote.lower()}")
    return u


def glf_parse(source: str, data, base: str, quote: str):
    """Price from one source's JSON, or None."""
    try:
        if source == "coinbase":
            d = data["data"]
            if str(d.get("base", "")).upper() != base or str(d.get("currency", "")).upper() != quote:
                return None
            return glf_num(d["amount"])
        if source == "kraken":
            if data.get("error"):
                return None
            res = data["result"]
            if not isinstance(res, dict) or len(res) != 1:
                return None
            tick = next(iter(res.values()))
            return glf_num(tick["c"][0])          # last trade price
        if source == "coingecko":
            return glf_num(data[GLF_COINGECKO_IDS[base]][quote.lower()])
    except (KeyError, TypeError, IndexError, StopIteration, AttributeError):
        return None
    return None


def glf_median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def glf_combine(readings: dict, min_sources: int):
    """Median of readings after dropping values > GLF_OUTLIER_PCT from the first median.
    Returns (price or None, sources used)."""
    vals = {k: v for k, v in readings.items() if v is not None}
    if len(vals) < min_sources:
        return None, sorted(vals)
    m = glf_median(list(vals.values()))
    kept = {k: v for k, v in vals.items() if abs(v - m) / m * 100 <= GLF_OUTLIER_PCT}
    if len(kept) < min_sources:
        return None, sorted(kept)
    return glf_median(list(kept.values())), sorted(kept)


def glf_micro(p: float) -> int:
    return int(round(p * 1_000_000))


def glf_within_bps(a: int, b: int, bps: int) -> bool:
    return a > 0 and b > 0 and abs(a - b) * 10_000 <= bps * max(a, b)


def glf_get_json(url: str):
    """Non-deterministic: GET a JSON document, or None."""
    try:
        r = gl.nondet.web.get(url, headers={"Accept": "application/json", "User-Agent": "glfeeds/1"})
        if not (200 <= int(r.status) < 300):
            return None
        body = r.body or b""
        if len(body) > GLF_MAX_BODY:
            return None
        return json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return None


def glf_read_price(base: str, quote: str, min_sources: int) -> dict:
    """Non-deterministic: one validator's own reading."""
    readings = {}
    for src, url in glf_urls(base, quote).items():
        data = glf_get_json(url)
        readings[src] = glf_parse(src, data, base, quote) if data is not None else None
    p, used = glf_combine(readings, min_sources)
    return {"micro": glf_micro(p) if p else 0, "sources": used}


def price_micro(base, quote, tol_bps: int = 50, min_sources: int = 2) -> dict:
    """Consensus price. Returns {"micro": int, "sources": [...]}; micro == 0 means
    not enough sources agreed (caller decides what to do)."""
    b, q = glf_sym(base), glf_sym(quote)
    if not (1 <= int(tol_bps) <= 1000) or not (1 <= int(min_sources) <= 3):
        raise gl.vm.UserError("[EXPECTED] tol_bps must be 1-1000 and min_sources 1-3")

    def leader_fn():
        return glf_read_price(b, q, min_sources)

    def validator_fn(res) -> bool:
        if not isinstance(res, gl.vm.Return):
            return False
        d = res.calldata
        if not isinstance(d, dict) or not isinstance(d.get("micro"), int):
            return False
        mine = glf_read_price(b, q, min_sources)
        if d["micro"] == 0 or mine["micro"] == 0:
            return d["micro"] == mine["micro"]          # both must agree there is no price
        return glf_within_bps(d["micro"], mine["micro"], int(tol_bps))

    return gl.vm.run_nondet_unsafe(leader_fn, validator_fn)


def glf_weather_url(lat: float, lon: float, day: str) -> str:
    return ("https://archive-api.open-meteo.com/v1/archive?"
            f"latitude={lat:.2f}&longitude={lon:.2f}&start_date={day}&end_date={day}"
            "&daily=precipitation_sum,temperature_2m_max,temperature_2m_min,wind_speed_10m_max&timezone=UTC")


def glf_parse_weather(data, day: str):
    """Fixed-precision ints so validators agree exactly, or None."""
    try:
        d = data["daily"]
        if d["time"] != [day]:
            return None
        def i(key, scale):
            v = d[key][0]
            if v is None:
                raise ValueError("unsettled")
            f = float(v)
            if not math.isfinite(f):
                raise ValueError("nan")
            return int(round(f * scale))
        return {"precip_mm_x10": i("precipitation_sum", 10), "tmax_c_x10": i("temperature_2m_max", 10),
                "tmin_c_x10": i("temperature_2m_min", 10), "wind_kmh_x10": i("wind_speed_10m_max", 10)}
    except (KeyError, TypeError, IndexError, ValueError):
        return None


def glf_check_place(lat, lon, day) -> tuple:
    la, lo = float(lat), float(lon)
    if not (-90 <= la <= 90 and -180 <= lo <= 180):
        raise gl.vm.UserError("[EXPECTED] latitude/longitude out of range")
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", str(day)):
        raise gl.vm.UserError("[EXPECTED] day must be YYYY-MM-DD")
    return round(la, 2), round(lo, 2), str(day)


def weather_day(lat, lon, day) -> dict:
    """Consensus daily weather from the settled archive. {} if the day is not available yet.
    Callers should only ask for days at least ~5 days in the past (archive settles with a lag)."""
    la, lo, d = glf_check_place(lat, lon, day)
    url = glf_weather_url(la, lo, d)

    def read():
        data = glf_get_json(url)
        w = glf_parse_weather(data, d) if data is not None else None
        return w or {}

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()

    return gl.vm.run_nondet_unsafe(read, validator_fn)
# ======================= glfeeds v1 - end =======================

PRICE_GAP_MIN = 10
WEATHER_LAG_DAYS = 5


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _time(raw) -> datetime:
    s = str(raw)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class FeedOracle(gl.Contract):
    prices: TreeMap[str, str]          # "BTC/USD" -> json {"micro", "sources", "at"}
    weather_log: TreeMap[str, str]     # "lat,lon,day" -> json reading

    def __init__(self):
        pass

    def _now(self) -> datetime:
        return _time(gl.message_raw["datetime"])

    @gl.public.write
    def update_price(self, base: str, quote: str) -> dict:
        key = f"{glf_sym(base)}/{glf_sym(quote)}"
        now = self._now()
        if key in self.prices:
            last = _time(json.loads(self.prices[key])["at"])
            if now < last + timedelta(minutes=PRICE_GAP_MIN):
                raise gl.vm.UserError(f"[EXPECTED] {key} was updated less than {PRICE_GAP_MIN} minutes ago")
        r = price_micro(base, quote)
        if r["micro"] == 0:
            raise gl.vm.UserError("[EXPECTED] fewer than 2 price sources agreed; try again later")
        rec = {"micro": r["micro"], "sources": r["sources"], "at": _iso(now)}
        self.prices[key] = json.dumps(rec, sort_keys=True)
        return rec

    @gl.public.view
    def price(self, base: str, quote: str) -> dict:
        key = f"{glf_sym(base)}/{glf_sym(quote)}"
        return json.loads(self.prices[key]) if key in self.prices else {}

    @gl.public.write
    def record_weather(self, lat: str, lon: str, day: str) -> dict:
        la, lo, d = glf_check_place(lat, lon, day)
        if _time(d + "T00:00:00Z") > self._now() - timedelta(days=WEATHER_LAG_DAYS):
            raise gl.vm.UserError(f"[EXPECTED] weather can be recorded {WEATHER_LAG_DAYS} days after the day")
        key = f"{la:.2f},{lo:.2f},{d}"
        if key in self.weather_log:
            return json.loads(self.weather_log[key])
        w = weather_day(la, lo, d)
        if not w:
            raise gl.vm.UserError("[EXPECTED] the archive has no settled data for that day yet")
        self.weather_log[key] = json.dumps(w, sort_keys=True)
        return w

    @gl.public.view
    def weather(self, lat: str, lon: str, day: str) -> dict:
        la, lo, d = glf_check_place(lat, lon, day)
        key = f"{la:.2f},{lo:.2f},{d}"
        return json.loads(self.weather_log[key]) if key in self.weather_log else {}
