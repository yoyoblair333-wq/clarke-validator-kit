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

# @@GLFX@@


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
