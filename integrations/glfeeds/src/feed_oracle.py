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

# @@GLFEEDS@@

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
