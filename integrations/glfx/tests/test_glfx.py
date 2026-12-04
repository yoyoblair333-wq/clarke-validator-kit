"""glfx tests: pure parsers on real payloads (captured 4 Dec 2026 through a studionet contract)
and the FxOracle example contract in genlayer-test direct mode (GenVM v0.2.16 SDK), APIs mocked."""
import json, re, types
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "fx_oracle.py")
NOW = "2026-12-04T02:00:00Z"

# ---- real response bodies (captured 4 Dec 2026)
ECB_RANGE = ("KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\n"
             "EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-11-25,0.8373\n"
             "EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-11-26,0.83755\n"
             "EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-11-27,0.83504\n"
             "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-25,1.0935\n"
             "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-26,1.0975\n"
             "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-27,1.0957\n")
MIRROR_RANGE = ('[{"date":"2026-11-25","base":"EUR","quote":"GBP","rate":0.8373},{"date":"2026-11-25","base":"EUR","quote":"USD","rate":1.0935},'
                '{"date":"2026-11-26","base":"EUR","quote":"GBP","rate":0.83755},{"date":"2026-11-26","base":"EUR","quote":"USD","rate":1.0975},'
                '{"date":"2026-11-27","base":"EUR","quote":"GBP","rate":0.83504},{"date":"2026-11-27","base":"EUR","quote":"USD","rate":1.0957}]')
MIRROR_WEEKEND = '[{"date":"2026-11-27","base":"EUR","quote":"USD","rate":1.0957}]'      # asked from=2026-11-28
MIRROR_BLENDED = '[{"date":"2026-11-27","base":"EUR","quote":"GBP","rate":0.83552},{"date":"2026-11-27","base":"EUR","quote":"USD","rate":1.0967}]'  # v2 without providers=ECB
WB_GDP = ('[{"page":1,"pages":1,"per_page":50,"total":1,"sourceid":"2","lastupdated":"2026-11-11"},[{"indicator":{"id":"NY.GDP.MKTP.CD","value":"GDP (current US$)"},'
          '"country":{"id":"US","value":"United States"},"countryiso3code":"USA","date":"2020","value":21375281000000,"unit":"","obs_status":"","decimal":0}]]')
WB_CPI = ('[{"page":1,"pages":1,"per_page":50,"total":1,"sourceid":"2","lastupdated":"2026-11-11"},[{"indicator":{"id":"FP.CPI.TOTL.ZG","value":"Inflation, consumer prices (annual %)"},'
          '"country":{"id":"DE","value":"Germany"},"countryiso3code":"DEU","date":"2023","value":5.94643667725823,"unit":"","obs_status":"","decimal":1}]]')
WB_EMPTY = '[{"page":0,"pages":0,"per_page":0,"total":0,"sourceid":null,"lastupdated":null},null]'
WB_ERROR = '[{"message":[{"id":"120","key":"Invalid value","value":"The provided parameter value is not valid"}]}]'


def _module():
    src = (ROOT / "contracts" / "fx_oracle.py").read_text()
    head = src.split("class FxOracle(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("glx")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                    message_raw={"datetime": NOW})})
    exec(compile(head, "glfx", "exec"), m.__dict__)
    return m


M = _module()


def mock(vm, url, body, status=200, ctype="application/json"):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": ctype.encode()},
        "body": body if isinstance(body, bytes) else body.encode()}})


def ecb_rows(rows):
    return "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\n" + "".join(
        f"EXR.D.{c}.EUR.SP00.A,D,{c},EUR,SP00,A,{d},{v}\n" for d, c, v in rows)


def mirror_rows(rows):
    return "[" + ",".join(f'{{"date":"{d}","base":"EUR","quote":"{c}","rate":{v}}}' for d, c, v in rows) + "]"


FRI = [("2026-11-27", "GBP", "0.83504"), ("2026-11-27", "USD", "1.0957")]


def fx(vm, base, quote, day, lookback=0, ecb=FRI, mirror=FRI):
    """Mock both sources for one request. A source given as an int answers with that HTTP status."""
    ccys = sorted({base, quote} - {"EUR"})
    start = (date.fromisoformat(day) - timedelta(days=lookback)).isoformat()
    keep = lambda rows: [r for r in rows if r[1] in ccys]
    for url, val, render, ctype in ((M.glx_ecb_url(ccys, start, day), ecb, ecb_rows, "text/csv"),
                                    (M.glx_mirror_url(ccys, start, day), mirror, mirror_rows, "application/json")):
        if isinstance(val, int):
            mock(vm, url, "error", status=val)
        elif isinstance(val, str):
            mock(vm, url, val, ctype=ctype)
        else:
            mock(vm, url, render(keep(val)), ctype=ctype)


@pytest.fixture
def fo(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


# ------------------------------------------------------------------ pure helpers

class TestDecimal:
    @pytest.mark.parametrize("text,scale,want", [
        ("1.0957", 8, 109_570_000), ("174.81", 8, 17_481_000_000), ("0.83504", 8, 83_504_000),
        ("21375281000000", 6, 21_375_281_000_000_000_000), ("5.94643667725823", 6, 5_946_437),
        ("2.1E13", 6, 21_000_000_000_000_000_000), ("1e-3", 6, 1_000), ("-0.0000005", 6, -1),
        ("-0.0000004", 6, 0), ("0.0000005", 6, 1), ("0.00000049", 6, 0), ("7", 0, 7), (12, 2, 1200),
    ])
    def test_exact_scaling(self, text, scale, want):
        assert M.glx_dec(text, scale) == want

    @pytest.mark.parametrize("bad", ["", "NaN", "Infinity", "1,5", "1.", ".5", "0x10", "1e999", " ", None, True, 1.5, [], "1.2.3", "--1"])
    def test_non_decimal_text_is_none(self, bad):
        assert M.glx_dec(bad, 6) is None

    def test_json_numbers_are_never_floats(self):
        d = M.glx_json('{"a": 0.1, "b": 3, "c": 1e2, "d": NaN}')
        assert d == {"a": "0.1", "b": "3", "c": "1e2", "d": None}
        assert M.glx_json("not json") is None


class TestFxParsers:
    def test_real_ecb_csv(self):
        t = M.glx_parse_ecb(ECB_RANGE, ["GBP", "USD"], "2026-11-25", "2026-11-28")
        assert sorted(t) == ["2026-11-25", "2026-11-26", "2026-11-27"]
        assert t["2026-11-27"] == {"GBP": 83_504_000, "USD": 109_570_000}
        assert M.glx_pick(t, ["GBP", "USD"]) == ("2026-11-27", {"GBP": 83_504_000, "USD": 109_570_000})

    def test_real_mirror_json_matches_ecb_exactly(self):
        a = M.glx_parse_ecb(ECB_RANGE, ["GBP", "USD"], "2026-11-25", "2026-11-28")
        b = M.glx_parse_mirror(M.glx_json(MIRROR_RANGE), ["GBP", "USD"], "2026-11-25", "2026-11-28")
        assert a == b

    def test_empty_ecb_document_means_no_fixing(self):
        assert M.glx_parse_ecb("", ["USD"], "2026-11-28", "2026-11-28") == {}

    def test_mirror_carry_back_is_outside_the_window(self):
        # asked for Sat 28 Nov only; the mirror answers with Fri 27 Nov. That is not a Saturday fixing.
        assert M.glx_parse_mirror(M.glx_json(MIRROR_WEEKEND), ["USD"], "2026-11-28", "2026-11-28") == {}

    def test_window_filter_on_ecb(self):
        t = M.glx_parse_ecb(ECB_RANGE, ["GBP", "USD"], "2026-11-26", "2026-11-26")
        assert list(t) == ["2026-11-26"]

    @pytest.mark.parametrize("text", [
        "<html>502 Bad Gateway</html>",
        "KEY,FREQ,CURRENCY,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,D,USD,2026-11-27,1.0957\n",       # columns missing
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-27\n",          # short row
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.M.USD.EUR.SP00.A,M,USD,EUR,SP00,A,2026-11-27,1.0957\n",   # monthly, not daily
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.GBP.SP00.A,D,USD,GBP,SP00,A,2026-11-27,1.0957\n",   # not against EUR
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.D.CHF.EUR.SP00.A,D,CHF,EUR,SP00,A,2026-11-27,0.93\n",     # currency not asked for
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-27,NaN\n",
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-27,-1.1\n",
        "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nEXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-11-27,0\n",
        ecb_rows([("2026-11-27", "USD", "1.0957"), ("2026-11-27", "USD", "1.2")]),                       # same day twice
        None,
    ])
    def test_malformed_ecb_is_none(self, text):
        assert M.glx_parse_ecb(text, ["USD"], "2026-11-27", "2026-11-27") is None

    @pytest.mark.parametrize("data", [
        {"message": "not found"}, None, "x", [1],
        [{"date": "2026-11-27", "base": "USD", "quote": "USD", "rate": "1.0957"}],     # wrong base
        [{"date": "2026-11-27", "base": "EUR", "quote": "CHF", "rate": "0.93"}],       # currency not asked for
        [{"date": "27/11/2026", "base": "EUR", "quote": "USD", "rate": "1.0957"}],
        [{"date": "2026-11-27", "base": "EUR", "quote": "USD", "rate": None}],
        [{"date": "2026-11-27", "base": "EUR", "quote": "USD", "rate": 1.0957}],       # a float means numbers were not kept as text
        [{"date": "2026-11-27", "base": "EUR", "quote": "USD", "rate": "1.0957"}] * 2,
    ])
    def test_malformed_mirror_is_none(self, data):
        assert M.glx_parse_mirror(data, ["USD"], "2026-11-27", "2026-11-27") is None

    def test_pick_needs_every_currency_on_the_same_day(self):
        t = {"2026-11-27": {"USD": 1}, "2026-11-26": {"USD": 2, "GBP": 3}}
        assert M.glx_pick(t, ["GBP", "USD"]) == ("2026-11-26", {"GBP": 3, "USD": 2})
        assert M.glx_pick({"2026-11-27": {"USD": 1}}, ["GBP", "USD"]) is None

    def test_combine_rules(self):
        a, b = ("2026-11-27", {"USD": 109_570_000}), ("2026-11-27", {"USD": 109_670_000})
        assert M.glx_combine([a, a]) == a                  # two sources, same fixing
        assert M.glx_combine([a, "down"]) == a and M.glx_combine(["down", a]) == a
        assert M.glx_combine([a, b]) is None               # they disagree
        assert M.glx_combine([a, "none"]) is None          # one says there is no fixing
        assert M.glx_combine(["none", "none"]) is None and M.glx_combine(["down", "down"]) is None

    def test_cross_rate_integer_maths(self):
        eur = {"GBP": 83_504_000, "USD": 109_570_000}
        assert M.glx_cross(eur, "EUR", "USD", 6) == 1_095_700
        assert M.glx_cross(eur, "USD", "EUR", 9) == 912_658_574          # 1 / 1.0957
        assert M.glx_cross(eur, "GBP", "USD", 6) == 1_312_153            # 1.0957 / 0.83504
        assert M.glx_cross(eur, "USD", "GBP", 9) == 762_106_416

    def test_urls(self):
        assert M.glx_ecb_url(["GBP", "USD"], "2026-11-25", "2026-11-28") == (
            "https://data-api.ecb.europa.eu/service/data/EXR/D.GBP+USD.EUR.SP00.A"
            "?startPeriod=2026-11-25&endPeriod=2026-11-28&format=csvdata&detail=dataonly")
        assert M.glx_mirror_url(["GBP", "USD"], "2026-11-25", "2026-11-28") == (
            "https://api.frankfurter.dev/v2/rates?from=2026-11-25&to=2026-11-28&base=EUR&quotes=GBP,USD&providers=ECB")


class TestWorldBankParser:
    def test_real_payloads(self):
        assert M.glx_parse_wb(M.glx_json(WB_GDP), "USA", "NY.GDP.MKTP.CD", 2020) == {
            "country": "USA", "indicator": "NY.GDP.MKTP.CD", "year": 2020,
            "value_micro": 21_375_281_000_000_000_000, "last_updated": "2026-11-11"}
        assert M.glx_parse_wb(M.glx_json(WB_CPI), "DEU", "FP.CPI.TOTL.ZG", 2023)["value_micro"] == 5_946_437

    def test_no_value_is_empty_not_zero(self):
        assert M.glx_parse_wb(M.glx_json(WB_EMPTY), "USA", "FP.CPI.TOTL.ZG", 2025) == {}
        null = json.loads(WB_CPI, parse_float=str, parse_int=str); null[1][0]["value"] = None
        assert M.glx_parse_wb(null, "DEU", "FP.CPI.TOTL.ZG", 2023) == {}

    def test_error_and_mismatch_are_none(self):
        g = lambda: json.loads(WB_GDP, parse_float=str, parse_int=str)
        assert M.glx_parse_wb(M.glx_json(WB_ERROR), "XXQ", "NY.GDP.MKTP.CD", 2020) is None
        assert M.glx_parse_wb(g(), "CAN", "NY.GDP.MKTP.CD", 2020) is None         # another country's row
        assert M.glx_parse_wb(g(), "USA", "NY.GDP.PCAP.CD", 2020) is None         # another indicator
        assert M.glx_parse_wb(g(), "USA", "NY.GDP.MKTP.CD", 2019) is None         # another year
        two = g(); two[1].append(two[1][0])
        assert M.glx_parse_wb(two, "USA", "NY.GDP.MKTP.CD", 2020) is None
        nodate = g(); nodate[0]["lastupdated"] = None
        assert M.glx_parse_wb(nodate, "USA", "NY.GDP.MKTP.CD", 2020) is None
        for junk in (None, [], {}, "x", [1, 2], [{}, "rows"]):
            assert M.glx_parse_wb(junk, "USA", "NY.GDP.MKTP.CD", 2020) is None


# ------------------------------------------------------------------ contract: FX

class TestRate:
    def test_both_sources_agree(self, fo, direct_vm):
        fx(direct_vm, "USD", "GBP", "2026-11-27")
        r = fo.record_rate("usd", "gbp", "2026-11-27", 0)
        assert r == {"base": "USD", "quote": "GBP", "day": "2026-11-27", "fixing_day": "2026-11-27",
                     "rate_micro": 762_106, "rate_e9": 762_106_416}
        assert fo.rate("USD", "GBP", "2026-11-27") == r
        assert direct_vm.run_validator() is True

    def test_eur_leg_needs_one_currency(self, fo, direct_vm):
        fx(direct_vm, "EUR", "USD", "2026-11-27")
        assert fo.record_rate("EUR", "USD", "2026-11-27", 0)["rate_micro"] == 1_095_700

    @pytest.mark.parametrize("ecb,mirror", [(503, FRI), (FRI, 503), (FRI, 429), ("<html>oops</html>", FRI), (FRI, "{}")])
    def test_one_source_down_still_gives_the_same_rate(self, fo, direct_vm, ecb, mirror):
        fx(direct_vm, "USD", "GBP", "2026-11-27", ecb=ecb, mirror=mirror)
        assert fo.record_rate("USD", "GBP", "2026-11-27", 0)["rate_e9"] == 762_106_416

    def test_validator_on_the_other_source_agrees(self, fo, direct_vm):
        fx(direct_vm, "USD", "GBP", "2026-11-27", mirror=503)       # leader reached only the ECB
        fo.record_rate("USD", "GBP", "2026-11-27", 0)
        direct_vm.clear_mocks()
        fx(direct_vm, "USD", "GBP", "2026-11-27", ecb=503)          # validator reached only the mirror
        assert direct_vm.run_validator() is True

    def test_both_sources_down_refuses(self, fo, direct_vm):
        fx(direct_vm, "USD", "GBP", "2026-11-27", ecb=503, mirror=503)
        with direct_vm.expect_revert("no agreed ECB fixing"):
            fo.record_rate("USD", "GBP", "2026-11-27", 0)
        assert fo.rate("USD", "GBP", "2026-11-27") == {}

    def test_sources_disagree_refuses(self, fo, direct_vm):
        fx(direct_vm, "USD", "GBP", "2026-11-27", mirror=MIRROR_BLENDED)   # real blended (non-ECB) numbers
        with direct_vm.expect_revert("no agreed ECB fixing"):
            fo.record_rate("USD", "GBP", "2026-11-27", 0)

    def test_weekend_has_no_fixing(self, fo, direct_vm):
        fx(direct_vm, "EUR", "USD", "2026-11-28", ecb="", mirror=MIRROR_WEEKEND)   # real Saturday answers
        with direct_vm.expect_revert("no agreed ECB fixing"):
            fo.record_rate("EUR", "USD", "2026-11-28", 0)

    def test_stale_mirror_cannot_override_ecb_no_fixing(self, fo, direct_vm):
        fx(direct_vm, "EUR", "USD", "2026-11-28", ecb="", mirror=[("2026-11-28", "USD", "1.0957")])
        with direct_vm.expect_revert("no agreed ECB fixing"):
            fo.record_rate("EUR", "USD", "2026-11-28", 0)

    def test_lookback_uses_last_fixing(self, fo, direct_vm):
        rows = [("2026-11-26", "USD", "1.0975"), ("2026-11-27", "USD", "1.0957")]
        fx(direct_vm, "EUR", "USD", "2026-11-29", lookback=3, ecb=rows, mirror=rows)
        r = fo.record_rate("EUR", "USD", "2026-11-29", 3)
        assert (r["day"], r["fixing_day"], r["rate_micro"]) == ("2026-11-29", "2026-11-27", 1_095_700)
        assert direct_vm.run_validator() is True

    def test_validator_seeing_another_number_rejects(self, fo, direct_vm):
        fx(direct_vm, "EUR", "USD", "2026-11-27")
        fo.record_rate("EUR", "USD", "2026-11-27", 0)
        direct_vm.clear_mocks()
        other = [("2026-11-27", "USD", "1.0958")]
        fx(direct_vm, "EUR", "USD", "2026-11-27", ecb=other, mirror=other)
        assert direct_vm.run_validator() is False

    def test_validator_with_no_data_rejects(self, fo, direct_vm):
        fx(direct_vm, "EUR", "USD", "2026-11-27")
        fo.record_rate("EUR", "USD", "2026-11-27", 0)
        direct_vm.clear_mocks()
        fx(direct_vm, "EUR", "USD", "2026-11-27", ecb=503, mirror=503)
        assert direct_vm.run_validator() is False

    def test_recorded_rate_is_served_from_storage(self, fo, direct_vm):
        fx(direct_vm, "USD", "GBP", "2026-11-27")
        r = fo.record_rate("USD", "GBP", "2026-11-27", 0)
        direct_vm.clear_mocks()                              # no web available
        assert fo.record_rate("USD", "GBP", "2026-11-27", 0) == r

    def test_convert(self, fo, direct_vm):
        fx(direct_vm, "USD", "GBP", "2026-11-27")
        fo.record_rate("USD", "GBP", "2026-11-27", 0)
        assert fo.convert("USD", "GBP", "2026-11-27", 2_500_000) == 1_905_266      # 2.5 USD -> 1.905266 GBP
        with direct_vm.expect_revert("has not been recorded"):
            fo.convert("GBP", "USD", "2026-11-27", 1)

    @pytest.mark.parametrize("day,msg", [("2026-12-04", "before today"), ("2026-12-25", "before today"),
                                         ("1998-12-31", "start on 1999-01-04"), ("2026-02-30", "real calendar date"),
                                         ("27/11/2026", "YYYY-MM-DD")])
    def test_day_rules(self, fo, direct_vm, day, msg):
        with direct_vm.expect_revert(msg):
            fo.record_rate("EUR", "USD", day, 0)

    @pytest.mark.parametrize("b,q,lb,msg", [("US", "EUR", 0, "3-letter"), ("USD", "U$D", 0, "3-letter"), ("USD", "usd", 0, "must differ"),
                                            ("USD", "EUR", 8, "lookback_days"), ("USD", "EUR", -1, "lookback_days")])
    def test_bad_inputs(self, fo, direct_vm, b, q, lb, msg):
        with direct_vm.expect_revert(msg):
            fo.record_rate(b, q, "2026-11-27", lb)


# ------------------------------------------------------------------ contract: World Bank

U_GDP = "https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD?date=2020&format=json"
U_CPI = "https://api.worldbank.org/v2/country/DEU/indicator/FP.CPI.TOTL.ZG?date=2023&format=json"


class TestIndicator:
    def test_recorded_exactly(self, fo, direct_vm):
        mock(direct_vm, U_CPI, WB_CPI)
        r = fo.record_indicator("deu", "fp.cpi.totl.zg", 2023)
        assert r == {"country": "DEU", "indicator": "FP.CPI.TOTL.ZG", "year": 2023,
                     "value_micro": 5_946_437, "last_updated": "2026-11-11"}
        assert fo.indicator("DEU", "FP.CPI.TOTL.ZG", 2023) == r
        assert direct_vm.run_validator() is True

    def test_large_value_keeps_every_digit(self, fo, direct_vm):
        mock(direct_vm, U_GDP, WB_GDP)
        assert fo.record_indicator("USA", "NY.GDP.MKTP.CD", 2020)["value_micro"] == 21_375_281_000_000_000_000

    def test_validator_seeing_a_revision_rejects(self, fo, direct_vm):
        mock(direct_vm, U_CPI, WB_CPI)
        fo.record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
        direct_vm.clear_mocks()
        mock(direct_vm, U_CPI, WB_CPI.replace("2026-11-11", "2026-12-03").replace("5.94643667725823", "5.9"))
        assert direct_vm.run_validator() is False

    def test_validator_seeing_only_a_new_dataset_date_rejects(self, fo, direct_vm):
        mock(direct_vm, U_CPI, WB_CPI)
        fo.record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
        direct_vm.clear_mocks()
        mock(direct_vm, U_CPI, WB_CPI.replace("2026-11-11", "2026-12-03"))
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("body,status", [(WB_EMPTY, 200), (WB_ERROR, 200), ("upstream error", 502), ("<html>", 200)])
    def test_no_value_or_outage_refuses(self, fo, direct_vm, body, status):
        mock(direct_vm, U_CPI, body, status=status)
        with direct_vm.expect_revert("no agreed value"):
            fo.record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
        assert fo.indicator("DEU", "FP.CPI.TOTL.ZG", 2023) == {}

    def test_cached_then_refreshed(self, fo, direct_vm):
        mock(direct_vm, U_CPI, WB_CPI)
        r = fo.record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
        direct_vm.clear_mocks()
        assert fo.record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023) == r             # storage, no web
        mock(direct_vm, U_CPI, WB_CPI.replace("2026-11-11", "2027-01-15").replace("5.94643667725823", "5.9"))
        new = fo.refresh_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
        assert (new["value_micro"], new["last_updated"]) == (5_900_000, "2027-01-15")

    @pytest.mark.parametrize("c,i,y,msg", [("US", "NY.GDP.MKTP.CD", 2020, "3-letter"), ("USA", "GDP", 2020, "World Bank code"),
                                           ("USA", "NY.GDP/../x", 2020, "World Bank code"), ("USA", "NY.GDP.MKTP.CD", 1959, "from 1960"),
                                           ("USA", "NY.GDP.MKTP.CD", 2026, "before the current year")])
    def test_bad_inputs(self, fo, direct_vm, c, i, y, msg):
        with direct_vm.expect_revert(msg):
            fo.record_indicator(c, i, y)
