"""glfeeds tests: pure parsers on real API payloads (captured 2 Dec 2026) and the FeedOracle
example contract in genlayer-test direct mode (GenVM v0.2.16 SDK), with the APIs mocked."""
import json, math, re, types
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "feed_oracle.py")
NOW = "2026-12-02T20:00:00Z"

# real response shapes (values from 2 Dec 2026)
CB = {"data": {"amount": "59135.265", "base": "BTC", "currency": "USD"}}
KR = {"error": [], "result": {"XXBTZUSD": {"a": ["59138.40000", "2", "2.000"], "b": ["59138.30000", "1", "1.000"],
      "c": ["59139.10000", "0.00010000"], "v": ["468.1", "3924.2"], "p": ["59149.7", "59519.6"],
      "t": [8219, 127582], "l": ["58865.9", "58719.9"], "h": ["59300.0", "60682.3"], "o": "58865.90000"}}}
CG = {"bitcoin": {"usd": 59102}}
WX = {"latitude": 34.551846, "longitude": -118.146286, "daily_units": {"time": "iso8601"},
      "daily": {"time": ["2026-11-01"], "precipitation_sum": [7.30], "temperature_2m_max": [16.0],
                "temperature_2m_min": [4.1], "wind_speed_10m_max": [22.4]}}

U_CB = "https://api.coinbase.com/v2/prices/BTC-USD/spot"
U_KR = "https://api.kraken.com/0/public/Ticker?pair=XBTUSD"
U_CG = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd"
U_WX = ("https://archive-api.open-meteo.com/v1/archive?latitude=34.58&longitude=-118.12&start_date=2026-11-01"
        "&end_date=2026-11-01&daily=precipitation_sum,temperature_2m_max,temperature_2m_min,wind_speed_10m_max&timezone=UTC")


def _module():
    src = (ROOT / "contracts" / "feed_oracle.py").read_text()
    head = src.split("class FeedOracle(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("glf")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "glfeeds", "exec"), m.__dict__)
    return m


def mock(vm, url, body, status=200):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"application/json"},
        "body": (json.dumps(body) if not isinstance(body, (bytes, str)) else body).encode() if not isinstance(body, bytes) else body}})


def prices(vm, cb=CB, kr=KR, cg=CG, down=()):
    for u, b in ((U_CB, cb), (U_KR, kr), (U_CG, cg)):
        if u in down:
            mock(vm, u, "error", status=503)
        else:
            mock(vm, u, b)


def scaled(cb_amount=None, kr_last=None, cg_usd=None):
    cb = json.loads(json.dumps(CB)); kr = json.loads(json.dumps(KR)); cg = json.loads(json.dumps(CG))
    if cb_amount is not None: cb["data"]["amount"] = str(cb_amount)
    if kr_last is not None: kr["result"]["XXBTZUSD"]["c"][0] = str(kr_last)
    if cg_usd is not None: cg["bitcoin"]["usd"] = cg_usd
    return cb, kr, cg


@pytest.fixture
def fo(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


# ------------------------------------------------------------------ pure helpers

class TestParsers:
    def test_real_payloads(self):
        m = _module()
        assert m.glf_parse("coinbase", CB, "BTC", "USD") == 59135.265
        assert m.glf_parse("kraken", KR, "BTC", "USD") == 59139.1
        assert m.glf_parse("coingecko", CG, "BTC", "USD") == 59102.0

    @pytest.mark.parametrize("src,data", [
        ("coinbase", {"data": {"amount": "1", "base": "ETH", "currency": "USD"}}),   # wrong asset
        ("coinbase", {"data": {"amount": "-5", "base": "BTC", "currency": "USD"}}),  # negative
        ("coinbase", {"data": {"amount": "NaN", "base": "BTC", "currency": "USD"}}),
        ("kraken", {"error": ["EQuery:Unknown asset pair"], "result": {}}),
        ("kraken", {"error": [], "result": {"A": {"c": ["1"]}, "B": {"c": ["2"]}}}),  # ambiguous
        ("coingecko", {"bitcoin": {}}), ("coingecko", []), ("kraken", None), ("coinbase", "x"),
    ])
    def test_bad_payloads_are_none_not_errors(self, src, data):
        assert _module().glf_parse(src, data, "BTC", "USD") is None

    def test_combine_median_and_outlier(self):
        m = _module()
        assert m.glf_combine({"a": 100.0, "b": 102.0, "c": 101.0}, 2) == (101.0, ["a", "b", "c"])
        assert m.glf_combine({"a": 100.0, "b": 101.0, "c": 150.0}, 2) == (100.5, ["a", "b"])  # outlier dropped
        assert m.glf_combine({"a": 100.0, "b": None, "c": None}, 2)[0] is None
        assert m.glf_combine({"a": 100.0, "b": 200.0}, 2)[0] is None                   # no majority

    def test_within_bps(self):
        m = _module()
        assert m.glf_within_bps(1_000_000, 1_004_900, 50) and not m.glf_within_bps(1_000_000, 1_006_000, 50)
        assert not m.glf_within_bps(0, 0, 50)

    def test_weather_parse(self):
        m = _module()
        assert m.glf_parse_weather(WX, "2026-11-01") == {"precip_mm_x10": 73, "tmax_c_x10": 160,
                                                         "tmin_c_x10": 41, "wind_kmh_x10": 224}
        unsettled = json.loads(json.dumps(WX)); unsettled["daily"]["precipitation_sum"] = [None]
        assert m.glf_parse_weather(unsettled, "2026-11-01") is None
        assert m.glf_parse_weather(WX, "2026-11-02") is None

    def test_urls(self):
        u = _module().glf_urls("BTC", "USD")
        assert u == {"coinbase": U_CB, "kraken": U_KR, "coingecko": U_CG}
        assert "coingecko" not in _module().glf_urls("XYZ", "USD")


# ------------------------------------------------------------------ contract: prices

class TestPrice:
    def test_three_sources_median(self, fo, direct_vm):
        prices(direct_vm)
        r = fo.update_price("btc", "usd")
        assert r["micro"] == 59_135_265_000 and r["sources"] == ["coinbase", "coingecko", "kraken"]
        assert fo.price("BTC", "USD")["micro"] == 59_135_265_000
        assert direct_vm.run_validator() is True

    def test_one_manipulated_source_is_ignored(self, fo, direct_vm):
        prices(direct_vm, *scaled(cg_usd=71000))            # +20% on one API
        r = fo.update_price("BTC", "USD")
        assert r["sources"] == ["coinbase", "kraken"] and r["micro"] == 59_137_182_500

    def test_one_source_down_still_works(self, fo, direct_vm):
        prices(direct_vm, down=(U_KR,))
        assert fo.update_price("BTC", "USD")["sources"] == ["coinbase", "coingecko"]

    def test_two_sources_down_refuses(self, fo, direct_vm):
        prices(direct_vm, down=(U_KR, U_CG))
        with direct_vm.expect_revert("fewer than 2 price sources"):
            fo.update_price("BTC", "USD")

    def test_validator_within_tolerance_accepts(self, fo, direct_vm):
        prices(direct_vm)
        fo.update_price("BTC", "USD")
        direct_vm.clear_mocks()
        prices(direct_vm, *scaled(59300, 59310, 59290))     # market moved ~0.28%
        assert direct_vm.run_validator() is True

    def test_validator_beyond_tolerance_rejects(self, fo, direct_vm):
        prices(direct_vm)
        fo.update_price("BTC", "USD")
        direct_vm.clear_mocks()
        prices(direct_vm, *scaled(60400, 60410, 60390))     # ~2.1% away: leader number rejected
        assert direct_vm.run_validator() is False

    def test_rate_limit(self, fo, direct_vm):
        prices(direct_vm)
        fo.update_price("BTC", "USD")
        set_tx_time(direct_vm, "2026-12-02T20:05:00Z")
        with direct_vm.expect_revert("less than 10 minutes"):
            fo.update_price("BTC", "USD")
        set_tx_time(direct_vm, "2026-12-02T20:11:00Z")
        assert fo.update_price("BTC", "USD")["at"] == "2026-12-02T20:11:00Z"

    @pytest.mark.parametrize("b", ["B", "BTC/USD", "<script>", ""])
    def test_bad_symbols(self, fo, direct_vm, b):
        with direct_vm.expect_revert("symbol must be"):
            fo.update_price(b, "USD")


# ------------------------------------------------------------------ contract: weather

class TestWeather:
    def test_settled_day_recorded_exactly(self, fo, direct_vm):
        mock(direct_vm, U_WX, WX)
        w = fo.record_weather("34.58", "-118.12", "2026-11-01")
        assert w["precip_mm_x10"] == 73 and fo.weather("34.58", "-118.12", "2026-11-01") == w
        assert direct_vm.run_validator() is True

    def test_validator_reading_different_data_rejects(self, fo, direct_vm):
        mock(direct_vm, U_WX, WX)
        fo.record_weather("34.58", "-118.12", "2026-11-01")
        direct_vm.clear_mocks()
        other = json.loads(json.dumps(WX)); other["daily"]["precipitation_sum"] = [0.0]
        mock(direct_vm, U_WX, other)
        assert direct_vm.run_validator() is False

    def test_too_recent_day_refused(self, fo, direct_vm):
        with direct_vm.expect_revert("5 days after the day"):
            fo.record_weather("34.58", "-118.12", "2026-11-30")

    def test_unsettled_archive_refused(self, fo, direct_vm):
        u = json.loads(json.dumps(WX)); u["daily"]["precipitation_sum"] = [None]
        mock(direct_vm, U_WX, u)
        with direct_vm.expect_revert("no settled data"):
            fo.record_weather("34.58", "-118.12", "2026-11-01")

    def test_recorded_day_is_cached(self, fo, direct_vm):
        mock(direct_vm, U_WX, WX)
        w = fo.record_weather("34.58", "-118.12", "2026-11-01")
        direct_vm.clear_mocks()                              # no web available: must come from storage
        assert fo.record_weather("34.58", "-118.12", "2026-11-01") == w

    @pytest.mark.parametrize("lat,lon,day,msg", [("91", "0", "2026-11-01", "out of range"),
                                                 ("0", "0", "11/01/2026", "YYYY-MM-DD")])
    def test_bad_inputs(self, fo, direct_vm, lat, lon, day, msg):
        with direct_vm.expect_revert(msg):
            fo.record_weather(lat, lon, day)
