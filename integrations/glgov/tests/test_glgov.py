"""glgov tests: pure parsers on real BLS, ECB, World Bank and Statistics Canada answers (captured on
4 Dec 2026 through a studionet probe contract, see captured.json) and the IndexedClauses example
contract in genlayer-test direct mode (GenVM v0.2.16 SDK), with the agencies' endpoints mocked by
those same answers."""
import copy, json, re, types
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "indexed_clauses.py")
CAP = json.load(open(Path(__file__).resolve().parent / "captured.json"))
NOW = "2026-12-04T12:00:00Z"            # settle cut-off: 2026-12-02
AS_OF = "2026-12-01"
GEN = 10 ** 18
CPI, UNRATE, PAYROLLS = "bls:CUUR0000SA0", "bls:LNS14000000", "bls:CES0000000001"
HICP = "ecb:ICP/M.U2.N.000000.4.ANR"
EA_UNEMP = "ecb:LFSI/M.I9.S.UNEHRT.TOTAL0.15_74.T"
EA_GDP = "ecb:MNA/Q.Y.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.GY"
ZAF_UNEMP, US_INFL = "wb:ZAF/SL.UEM.TOTL.ZS", "wb:USA/FP.CPI.TOTL.ZG"
CA_CPI, CA_UNEMP = "statcan:41690973", "statcan:2062815"
PAYEE = "0x000000000000000000000000000000000000beef"


def _module():
    src = (ROOT / "glgov.py").read_text()
    m = types.ModuleType("glgov")
    m.__dict__.update({"json": json, "re": re, "date": date, "timedelta": timedelta,
                       "gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                   message_raw={"datetime": NOW})})
    exec(compile(src, "glgov", "exec"), m.__dict__)
    return m


M = _module()

# (ref, period) -> captured answer fetched with exactly the request glgov builds
LIB = {
    (CPI, "2024"): "bls_CUUR0000SA0_2024", (CPI, "2025"): "bls_CUUR0000SA0_2025",
    (UNRATE, "2025"): "bls_LNS14000000_2025", (PAYROLLS, "2026"): "bls_CES0000000001_2026",
    (CPI, "2027"): "bls_CUUR0000SA0_2027", ("bls:CUUR0000ZZZZ9", "2025"): "bls_CUUR0000ZZZZ9_2025",
    (HICP, "2022-10"): "ecb_ICP_ANR_2022-10", (HICP, "2025-06"): "ecb_ICP_ANR_2025-06",
    (HICP, "2026-10"): "ecb_ICP_ANR_2026-10", (EA_UNEMP, "2024-01"): "ecb_LFSI_2024-01",
    ("ecb:ICP/M.U2.N.ZZZZZZ.4.ANR", "2024-01"): "ecb_ICP_bogus_2024-01", (EA_GDP, "2024-Q1"): "ecb_GDP_2024-Q1",
    (ZAF_UNEMP, "2024"): "wb_ZAF_SL.UEM.TOTL.ZS_2024", (US_INFL, "2025"): "wb_USA_FP.CPI.TOTL.ZG_2025",
    (US_INFL, "2022"): "wb_USA_FP.CPI.TOTL.ZG_2022", ("wb:QQQ/FP.CPI.TOTL.ZG", "2022"): "wb_QQQ_FP.CPI.TOTL.ZG_2022",
    (CA_CPI, "2024-06"): "statcan_41690973_2024-06", (CA_CPI, "2025-06"): "statcan_41690973_2025-06",
    (CA_UNEMP, "2024-01"): "statcan_2062815_2024-01", ("statcan:999999999999", "2024-01"): "statcan_999999999999_2024-01",
}


def req(ref, period):
    src, ids, _ = M.gg_ref(ref)
    return M.gg_url(src, ids, M.gg_period(period))


def parse(ref, period, name=None, as_of=AS_OF, body=None, status=None):
    src, ids, _ = M.gg_ref(ref)
    p = M.gg_period(period)
    if name is None:
        year_key = (ref, str(p[2])) if src == "bls" else (ref, p[0])
        name = LIB[year_key]
    cap = CAP[name]
    return M.gg_parse(src, ids, p, as_of, cap["status"] if status is None else status,
                      cap["body"] if body is None else body)


def edit(name, fn):
    d = json.loads(CAP[name]["body"])
    fn(d)
    return json.dumps(d)


# ------------------------------------------------------------------ captures are what they claim

class TestCaptures:
    @pytest.mark.parametrize("key,name", sorted(LIB.items()))
    def test_capture_used_exactly_the_library_request(self, key, name):
        method, url, body = req(key[0], key[1] if not key[0].startswith("bls") else key[1] + "-01")
        want = f"POST {url} {body}" if method == "POST" else url
        assert CAP[name]["url"] == want

    @pytest.mark.parametrize("name", sorted(set(LIB.values())))
    def test_capture_is_complete(self, name):
        import hashlib
        cap = CAP[name]
        assert len(cap["body"].encode()) == cap["len"]
        assert hashlib.sha256(cap["body"].encode()).hexdigest() == cap["sha256"]
        assert cap["tx_datetime"].startswith("2026-12-04")

    def test_census_needs_a_key(self):
        # 200 with an HTML "Missing Key" page: dropped, and a reminder that 200 is not "ok"
        assert CAP["census_eits"]["status"] == 200 and "Missing Key" in CAP["census_eits"]["body"]

    def test_bls_flat_files_refused(self):
        assert CAP["bls_flat_cu_series"]["status"] == 406

    def test_bls_v1_get_ignores_years(self):
        # GET serves only the latest ~3 years whatever you ask: glgov POSTs the exact year instead
        a, b = (CAP[k]["body"] for k in ("bls_v1_cpi", "bls_v1_cpi_years"))
        assert CAP["bls_v1_cpi"]["len"] == CAP["bls_v1_cpi_years"]["len"]
        assert a.split('"Results"')[1][:2900] == b.split('"Results"')[1][:2900] and '"year":"2015"' not in b
        assert '"year":"2015"' in CAP["bls_cpi_2015_2024"]["body"]


# ------------------------------------------------------------------ pure helpers

class TestBasics:
    @pytest.mark.parametrize("text,want", [
        ("337.511", 337_511_000), ("4.4", 4_400_000), ("2.94952520485207", 2_949_525), ("8.00279982052121", 8_002_800),
        ("0.7035844779048395", 703_584), ("-0.0000005", -1), ("0.00000049", 0), ("1.2E3", 1_200_000_000),
        ("159215", 159_215_000_000), ("7", 7_000_000),
    ])
    def test_exact_scaling(self, text, want):
        assert M.gg_dec(text) == want

    @pytest.mark.parametrize("bad", ["", "-", "NaN", "1,5", "1.", ".5", None, True, 1.5, [], "--1"])
    def test_non_decimal_is_none(self, bad):
        assert M.gg_dec(bad) is None

    def test_json_keeps_numbers_as_text(self):
        assert M.gg_json('{"v": 2.94952520485207, "n": 7}') == {"v": "2.94952520485207", "n": "7"}
        assert M.gg_json("") is None and M.gg_json("<html>") is None

    @pytest.mark.parametrize("p,want", [
        ("2025-09", ("2025-09", "M", 2025, 9, "2025-09-01", "2025-09-30")),
        ("2024-02", ("2024-02", "M", 2024, 2, "2024-02-01", "2024-02-29")),
        ("2024-q1", ("2024-Q1", "Q", 2024, 1, "2024-01-01", "2024-03-31")),
        ("2025-Q4", ("2025-Q4", "Q", 2025, 4, "2025-10-01", "2025-12-31")),
        ("2024", ("2024", "A", 2024, 0, "2024-01-01", "2024-12-31")),
    ])
    def test_period(self, p, want):
        assert M.gg_period(p) == want

    @pytest.mark.parametrize("bad", ["2025-13", "2025-00", "2025-Q5", "25-01", "2025/01", "1899", "", None, "2025-1"])
    def test_bad_period(self, bad):
        with pytest.raises(ValueError, match="period must be"):
            M.gg_period(bad)

    @pytest.mark.parametrize("ref,want", [
        ("bls:CUUR0000SA0", ("bls", ("CUUR0000SA0",), "bls:CUUR0000SA0")),
        (" BLS:LNS14000000 ", ("bls", ("LNS14000000",), "bls:LNS14000000")),
        (HICP, ("ecb", ("ICP", "M.U2.N.000000.4.ANR"), HICP)),
        (EA_GDP, ("ecb", ("MNA", "Q.Y.I9.W2.S1.S1.B.B1GQ._Z._Z._Z.EUR.LR.GY"), EA_GDP)),
        ("wb:ZAF/SL.UEM.TOTL.ZS", ("wb", ("ZAF", "SL.UEM.TOTL.ZS"), "wb:ZAF/SL.UEM.TOTL.ZS")),
        ("statcan:41690973", ("statcan", ("41690973",), "statcan:41690973")),
    ])
    def test_ref(self, ref, want):
        assert M.gg_ref(ref) == want

    @pytest.mark.parametrize("bad", [
        "CUUR0000SA0", "bls:cuur0000sa0", "bls:CPI-U", "bls:", "fred:CPIAUCSL", "ecb:ICP", "ecb:ICP/M..U2",
        "ecb:icp/M.U2", "ecb:ICP/M.U2?x=1", "wb:US/FP.CPI.TOTL.ZG", "wb:USA/FP CPI", "wb:USA/../x",
        "statcan:0", "statcan:v41690973", "statcan:1234567890123", "", None, "bls:CUUR0000SA0/../x",
    ])
    def test_bad_ref(self, bad):
        with pytest.raises(ValueError, match="ref must be"):
            M.gg_ref(bad)

    def test_args(self):
        assert M.gg_args(CPI, "2025-09", "2025-10-01")[3][0] == "2025-09"
        with pytest.raises(ValueError, match="after the end of the period"):
            M.gg_args(CPI, "2025-09", "2025-09-30")
        with pytest.raises(ValueError, match="annual"):
            M.gg_args(US_INFL, "2024-06", AS_OF)
        with pytest.raises(ValueError, match="real calendar date"):
            M.gg_args(CPI, "2025-09", "2025-02-30")

    def test_settled(self):
        M.gg_settled("2026-12-02")
        with pytest.raises(ValueError, match="on or before 2026-12-02"):
            M.gg_settled("2026-12-03")

    def test_user_agent_declared_without_url(self):
        assert "glgov" in M.GG_UA and "info@foreignriches.com" in M.GG_UA and "http" not in M.GG_UA

    def test_requests_are_fixed(self):
        assert req(CPI, "2025-09") == ("POST", "https://api.bls.gov/publicAPI/v1/timeseries/data/",
                                       '{"seriesid":["CUUR0000SA0"],"startyear":"2025","endyear":"2025"}')
        assert req(HICP, "2022-10")[1] == ("https://data-api.ecb.europa.eu/service/data/ICP/M.U2.N.000000.4.ANR"
                                           "?startPeriod=2022-10&endPeriod=2022-10&includeHistory=true")
        assert req(CA_CPI, "2025-Q2")[1].endswith("startRefPeriod=2025-04-01&endReferencePeriod=2025-04-01")


# ------------------------------------------------------------------ BLS

class TestBLS:
    def test_cpi_values(self):
        assert parse(CPI, "2024-09") == {"found": True, "value_e6": 315_301_000, "first_e6": None, "preliminary": False,
                                         "footnotes": "", "vintage": "", "vintages": 0}
        assert parse(CPI, "2025-09")["value_e6"] == 324_800_000
        assert parse(CPI, "2025-12")["value_e6"] == 324_054_000
        with pytest.raises(ValueError, match="BLS"):
            M.gg_args(CPI, "2024", AS_OF)                              # v1 POST carries no annual averages

    def test_october_2025_was_never_published(self):
        """The 2025 lapse in appropriations: BLS states there is no October 2025 CPI. Definitive."""
        assert parse(CPI, "2025-10") == {"found": False, "status": "unavailable", "footnotes": "X"}
        assert parse(UNRATE, "2025-10") == {"found": False, "status": "unavailable", "footnotes": "9"}

    def test_unemployment(self):
        assert parse(UNRATE, "2025-09")["value_e6"] == 4_400_000

    def test_payrolls_preliminary(self):
        r = parse(PAYROLLS, "2026-10")
        assert r["preliminary"] is True and r["footnotes"] == "P" and r["value_e6"] == 159_215_000_000
        assert parse(PAYROLLS, "2026-09")["preliminary"] is False

    def test_unpublished_month_is_unknown(self):
        assert parse(PAYROLLS, "2026-12") is None
        assert parse(CPI, "2027-01") is None                         # REQUEST_FAILED_INVALID_PARAMETERS

    def test_no_such_series(self):
        assert parse("bls:CUUR0000ZZZZ9", "2025-01") == {"found": False, "status": "no_series"}

    def test_wrong_year_or_series_in_answer_is_unknown(self):
        assert parse(CPI, "2025-09", name="bls_CUUR0000SA0_2024") is None
        assert parse(UNRATE, "2025-09", name="bls_CUUR0000SA0_2025") is None

    @pytest.mark.parametrize("change", [
        lambda d: d.update(status="REQUEST_NOT_PROCESSED"),
        lambda d: d["Results"]["series"].append(d["Results"]["series"][0]),
        lambda d: d["Results"]["series"][0]["data"].append(d["Results"]["series"][0]["data"][3]),
        lambda d: d["Results"]["series"][0]["data"][3].update(value="324.8a"),
        lambda d: d["Results"]["series"][0]["data"][3].update(value=None),
        lambda d: d["Results"]["series"][0]["data"][3].update(footnotes=["x"]),
        lambda d: d.update(message=["Series does not exist for Series CUUR0000ZZZZ9"]) or d["Results"]["series"][0].update(data=[]),
        lambda d: d["Results"].pop("series"),
    ])
    def test_malformed_is_unknown(self, change):
        assert parse(CPI, "2025-09", body=edit("bls_CUUR0000SA0_2025", change)) is None

    @pytest.mark.parametrize("status", [0, 403, 429, 500, 503])
    def test_http_failure_is_unknown(self, status):
        assert parse(CPI, "2025-09", status=status) is None


# ------------------------------------------------------------------ ECB

class TestECB:
    def test_euro_area_inflation_peak(self):
        assert parse(HICP, "2022-10") == {"found": True, "value_e6": 10_600_000, "first_e6": 10_600_000,
                                          "first_published": "2022-11-17T10:13:03Z", "preliminary": False,
                                          "footnotes": "", "vintage": "2022-11-17T10:13:03Z", "vintages": 1}

    def test_as_of_before_publication_is_unknown(self):
        assert parse(HICP, "2022-10", as_of="2022-11-16") is None     # not public yet on that day
        assert parse(HICP, "2022-10", as_of="2022-11-17")["value_e6"] == 10_600_000

    def test_dropped_history_refuses_first(self):
        """The ECB holds Jan 2024 euro-area unemployment only from its Jan 2026 re-load: the first
        release is not provable, so first_e6 is null and a 2024 as_of is unknown, never "no"."""
        r = parse(EA_UNEMP, "2024-01")
        assert r["value_e6"] == 6_600_000 and r["first_e6"] is None and r["first_published"] == "2026-01-23T18:39:29Z"
        assert parse(EA_UNEMP, "2024-01", as_of="2024-06-30") is None
        g = parse(EA_GDP, "2024-Q1")
        assert g["value_e6"] == 703_584 and g["first_e6"] is None

    def test_revisions_pick_the_version_valid_on_as_of(self):
        def two_versions(d):
            v2 = copy.deepcopy(d["dataSets"][0])
            v2["validFrom"] = "2023-03-01T10:00:00.000+00:00"
            list(v2["series"].values())[0]["observations"]["0"][0] = "10.7"
            d["dataSets"].append(v2)
        body = edit("ecb_ICP_ANR_2022-10", two_versions)
        r = parse(HICP, "2022-10", body=body, as_of="2023-02-28")
        assert (r["value_e6"], r["first_e6"], r["vintages"]) == (10_600_000, 10_600_000, 1)
        r = parse(HICP, "2022-10", body=body, as_of="2023-03-01")
        assert (r["value_e6"], r["first_e6"], r["vintages"], r["vintage"]) == (10_700_000, 10_600_000, 2, "2023-03-01T10:00:00Z")

    def test_unpublished_period_is_unknown(self):
        assert CAP["ecb_ICP_ANR_2026-10"]["len"] == 0
        assert parse(HICP, "2026-10") is None

    def test_no_such_series(self):
        assert parse("ecb:ICP/M.U2.N.ZZZZZZ.4.ANR", "2024-01") == {"found": False, "status": "no_series"}
        # the same 404 for another dataflow is not taken as an answer about ours
        assert parse("ecb:LFSI/M.U2.N.ZZZZZZ.4.ANR", "2024-01", name="ecb_ICP_bogus_2024-01") is None

    @pytest.mark.parametrize("change", [
        lambda d: d["dataSets"][0].update(action="Delete"),
        lambda d: d["dataSets"][0].update(validFrom="2022-11-17T10:13:03.000+01:00"),
        lambda d: list(d["dataSets"][0]["series"].values())[0]["observations"]["0"].__setitem__(0, None),
        lambda d: list(d["dataSets"][0]["series"].values())[0]["observations"].update({"1": ["1.0"]}),
        lambda d: d["dataSets"][0]["series"].update({"0:0:0:0:0:1": {}}),
        lambda d: d["structure"]["dimensions"]["series"][1]["values"][0].update(id="I9"),
        lambda d: d["structure"]["dimensions"]["observation"][0]["values"][0].update(id="2022-11"),
        lambda d: d["dataSets"].append(dict(d["dataSets"][0], series={"0:0:0:0:0:0": {"observations": {"0": ["9.9"]}}})),
        lambda d: d.update(dataSets=[]),
    ])
    def test_malformed_is_unknown(self, change):
        assert parse(HICP, "2022-10", body=edit("ecb_ICP_ANR_2022-10", change)) is None

    def test_wrong_period_is_unknown(self):
        assert parse(HICP, "2025-06", name="ecb_ICP_ANR_2022-10") is None


# ------------------------------------------------------------------ World Bank

class TestWorldBank:
    def test_values(self):
        assert parse(ZAF_UNEMP, "2024") == {"found": True, "value_e6": 32_279_000, "first_e6": None, "preliminary": False,
                                            "footnotes": "", "vintage": "2026-11-11", "vintages": 0}
        assert parse(US_INFL, "2022")["value_e6"] == 8_002_800        # 8.00279982052121, never a float

    def test_null_cell_is_unknown_not_no(self):
        assert '"value":null' in CAP["wb_USA_FP.CPI.TOTL.ZG_2025"]["body"]
        assert parse(US_INFL, "2025") is None

    def test_invalid_country_or_indicator(self):
        assert parse("wb:QQQ/FP.CPI.TOTL.ZG", "2022") == {"found": False, "status": "no_series"}
        assert CAP["wb_bogus_indicator"]["body"] == CAP["wb_QQQ_FP.CPI.TOTL.ZG_2022"]["body"]

    @pytest.mark.parametrize("change", [
        lambda d: d[0].update(total=2), lambda d: d[0].update(lastupdated="soon"), lambda d: d[1].append(d[1][0]),
        lambda d: d[1][0].update(date="2023"), lambda d: d[1][0].update(countryiso3code="USA"),
        lambda d: d[1][0]["indicator"].update(id="SL.UEM.TOTL.NE.ZS"), lambda d: d[1][0].update(value="x"),
        lambda d: d.pop(),
    ])
    def test_malformed_is_unknown(self, change):
        assert parse(ZAF_UNEMP, "2024", body=edit("wb_ZAF_SL.UEM.TOTL.ZS_2024", change)) is None


# ------------------------------------------------------------------ Statistics Canada

class TestStatCan:
    def test_cpi_released_once(self):
        r = parse(CA_CPI, "2025-06")
        assert (r["value_e6"], r["first_e6"], r["vintage"]) == (164_400_000, 164_400_000, "2025-07-15T08:30")
        assert parse(CA_CPI, "2024-06")["value_e6"] == 161_400_000

    def test_revised_value_cannot_prove_first(self):
        r = parse(CA_UNEMP, "2024-01")          # Labour Force Survey revision released 26 Jan 2026
        assert (r["value_e6"], r["first_e6"], r["vintage"]) == (5_700_000, None, "2026-01-26T08:30")

    def test_unknown_vector_is_not_definitive(self):
        assert CAP["statcan_999999999999_2024-01"]["body"] == "[]"
        assert parse("statcan:999999999999", "2024-01") is None

    @pytest.mark.parametrize("change", [
        lambda d: d[0].update(status="FAILED"), lambda d: d[0]["object"].update(vectorId=1),
        lambda d: d[0]["object"]["vectorDataPoint"][0].update(refPer="2025-05-01"),
        lambda d: d[0]["object"]["vectorDataPoint"][0].update(frequencyCode=12),
        lambda d: d[0]["object"]["vectorDataPoint"][0].update(scalarFactorCode=3),
        lambda d: d[0]["object"]["vectorDataPoint"][0].update(value=None),
        lambda d: d[0]["object"]["vectorDataPoint"][0].update(releaseTime=""),
        lambda d: d[0]["object"]["vectorDataPoint"].append(d[0]["object"]["vectorDataPoint"][0]),
    ])
    def test_malformed_is_unknown(self, change):
        assert parse(CA_CPI, "2025-06", body=edit("statcan_41690973_2025-06", change)) is None


# ------------------------------------------------------------------ trigger rule

class TestOutcome:
    @pytest.mark.parametrize("ref,period,basis,op,thr,want", [
        (HICP, "2022-10", "first", ">=", 10_000_000, "yes"),
        (HICP, "2025-06", "first", ">=", 2_500_000, "no"),
        (HICP, "2025-06", "latest", "<=", 2_000_000, "yes"),
        (EA_UNEMP, "2024-01", "first", ">=", 6_000_000, "unknown"),
        (EA_UNEMP, "2024-01", "latest", ">=", 6_000_000, "yes"),
        (CA_UNEMP, "2024-01", "first", ">=", 5_000_000, "unknown"),
        (UNRATE, "2025-09", "latest", ">=", 4_300_000, "yes"),
        (UNRATE, "2025-10", "latest", ">=", 4_300_000, "void"),
        (PAYROLLS, "2026-10", "latest", ">=", 1, "unknown"),
        ("bls:CUUR0000ZZZZ9", "2025-01", "latest", ">=", 1, "void"),
        (ZAF_UNEMP, "2024", "latest", ">=", 30_000_000, "yes"),
    ])
    def test_real(self, ref, period, basis, op, thr, want):
        assert M.stat_outcome(parse(ref, period), basis, op, thr) == want

    def test_edges(self):
        r = {"found": True, "value_e6": 5, "first_e6": 5, "preliminary": False}
        assert M.stat_outcome(r, "latest", ">=", 5) == "yes" and M.stat_outcome(r, "latest", "<=", 4) == "no"
        assert M.stat_outcome(r, "latest", "==", 5) == "unknown"
        assert M.stat_outcome({}, "latest", ">=", 0) == "unknown"
        assert M.stat_outcome(None, "latest", ">=", 0) == "unknown"
        assert M.stat_outcome({"found": True, "value_e6": True}, "latest", ">=", 0) == "unknown"


# ------------------------------------------------------------------ contract (direct mode)

def mock(vm, ref, period, name=None, status=None, body=None):
    method, url, rbody = req(ref, period)
    if method == "POST":
        url = url + " " + rbody
    cap = CAP[name or LIB[(ref, str(M.gg_period(period)[2])) if ref.startswith("bls") else (ref, M.gg_period(period)[0])]]
    vm.mock_web("^" + re.escape(url) + "$", {"method": method, "response": {
        "status": cap["status"] if status is None else status,
        "headers": {"content-type": cap.get("content_type", "application/json").encode()},
        "body": (cap["body"] if body is None else body).encode()}})


@pytest.fixture
def ic(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


@pytest.fixture
def sent(direct_vm):
    out = []

    def hook(vm, request):
        if "EthSend" in request:
            out.append((request["EthSend"]["address"].as_hex.lower(), request["EthSend"]["value"]))
            return {"ok": None}
        return None
    direct_vm._gl_call_hook = hook
    return out


def addr(a):
    if isinstance(a, (bytes, bytearray)):
        return "0x" + bytes(a).hex()
    return a.as_hex.lower() if hasattr(a, "as_hex") else str(a).lower()


def paid(vm, fn, *args, value):
    vm.value = value
    try:
        return fn(*args)
    finally:
        vm.value = 0


def indexed(vm, c, ref, base, target, amount=GEN, deposit=GEN * 11 // 10, basis="first", as_of=AS_OF, void_after="2027-06-30"):
    return paid(vm, c.create_indexed_payment, PAYEE, ref, base, target, amount, basis, as_of, void_after, value=deposit)


def trigger(vm, c, ref, period, op, thr, basis="first", stake=GEN, as_of=AS_OF, void_after="2027-06-30"):
    return paid(vm, c.create_trigger, PAYEE, ref, period, op, thr, basis, as_of, void_after, value=stake)


class TestReadings:
    def test_record_exact(self, ic, direct_vm):
        mock(direct_vm, HICP, "2022-10")
        r = ic.record(HICP, "2022-10", AS_OF)
        assert r == {"ref": HICP, "period": "2022-10", "as_of": AS_OF, "found": True, "value_e6": 10_600_000,
                     "first_e6": 10_600_000, "first_published": "2022-11-17T10:13:03Z", "preliminary": False,
                     "footnotes": "", "vintage": "2022-11-17T10:13:03Z", "vintages": 1}
        assert ic.reading(HICP, "2022-10", AS_OF) == r
        assert direct_vm.run_validator() is True

    def test_bls_post(self, ic, direct_vm):
        mock(direct_vm, CPI, "2025-09")
        assert ic.record(CPI, "2025-09", AS_OF)["value_e6"] == 324_800_000
        assert direct_vm.run_validator() is True

    def test_validator_seeing_another_number_rejects(self, ic, direct_vm):
        mock(direct_vm, CPI, "2025-09")
        ic.record(CPI, "2025-09", AS_OF)
        direct_vm.clear_mocks()
        mock(direct_vm, CPI, "2025-09", body=CAP["bls_CUUR0000SA0_2025"]["body"].replace("324.800", "324.801"))
        assert direct_vm.run_validator() is False

    def test_validator_seeing_a_new_ecb_version_after_as_of_still_agrees(self, ic, direct_vm):
        """Fixed history: a revision published after as_of does not change the agreed answer."""
        mock(direct_vm, HICP, "2022-10")
        ic.record(HICP, "2022-10", "2023-01-31")
        direct_vm.clear_mocks()

        def later(d):
            v2 = copy.deepcopy(d["dataSets"][0])
            v2["validFrom"] = "2026-12-03T10:00:00.000+00:00"
            list(v2["series"].values())[0]["observations"]["0"][0] = "10.5"
            d["dataSets"].append(v2)
        mock(direct_vm, HICP, "2022-10", body=edit("ecb_ICP_ANR_2022-10", later))
        assert direct_vm.run_validator() is True

    @pytest.mark.parametrize("which", [0, 403, 429, 503])
    def test_validator_with_source_down_rejects(self, ic, direct_vm, which):
        mock(direct_vm, HICP, "2025-06")
        ic.record(HICP, "2025-06", AS_OF)
        direct_vm.clear_mocks()
        mock(direct_vm, HICP, "2025-06", status=which, body="")
        assert direct_vm.run_validator() is False

    def test_leader_unknown_is_rejected_by_a_validator_that_can_read(self, ic, direct_vm):
        mock(direct_vm, CA_CPI, "2025-06", status=503, body="busy")
        with direct_vm.expect_revert("no agreed, final figure"):
            ic.record(CA_CPI, "2025-06", AS_OF)
        direct_vm.clear_mocks()
        mock(direct_vm, CA_CPI, "2025-06")
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("ref,period", [(HICP, "2026-10"), (US_INFL, "2025"), ("statcan:999999999999", "2024-01")])
    def test_unpublished_stores_nothing(self, ic, direct_vm, ref, period):
        mock(direct_vm, ref, period)
        with direct_vm.expect_revert("no agreed, final figure"):
            ic.record(ref, period, AS_OF)
        assert ic.reading(ref, period, AS_OF) == {}

    def test_recent_as_of_refused_before_any_request(self, ic, direct_vm):
        with direct_vm.expect_revert("on or before 2026-12-02"):
            ic.record(CPI, "2025-09", "2026-12-03")

    def test_stored_reading_needs_no_web(self, ic, direct_vm):
        mock(direct_vm, ZAF_UNEMP, "2024")
        r = ic.record(ZAF_UNEMP, "2024", AS_OF)
        direct_vm.clear_mocks()
        assert ic.record(ZAF_UNEMP, "2024", AS_OF) == r


class TestIndexedPayment:
    def test_cpi_escalation_pays_exactly(self, ic, direct_vm, sent):
        mock(direct_vm, CPI, "2024-09")
        mock(direct_vm, CPI, "2025-09")
        i = indexed(direct_vm, ic, CPI, "2024-09", "2025-09")
        c = ic.settle(i)
        owed = GEN * 324_800_000 // 315_301_000
        assert c["status"] == "paid" and c["paid_to_payee"] == owed == 1_030_126_767_755_256_088
        assert sent == [(PAYEE, owed), (addr(direct_vm.sender), GEN * 11 // 10 - owed)]
        assert c["evidence"]["base_e6"] == 315_301_000 and c["evidence"]["target_e6"] == 324_800_000

    def test_capped_at_deposit(self, ic, direct_vm, sent):
        mock(direct_vm, CPI, "2024-09")
        mock(direct_vm, CPI, "2025-09")
        i = indexed(direct_vm, ic, CPI, "2024-09", "2025-09", deposit=GEN)
        assert ic.settle(i)["paid_to_payee"] == GEN and sent == [(PAYEE, GEN)]

    def test_october_2025_voids(self, ic, direct_vm, sent):
        mock(direct_vm, CPI, "2024-10")
        mock(direct_vm, CPI, "2025-10")
        i = indexed(direct_vm, ic, CPI, "2024-10", "2025-10")
        c = ic.settle(i)
        assert c["status"] == "void" and c["paid_to_payee"] == 0
        assert sent == [(addr(direct_vm.sender), GEN * 11 // 10)]

    def test_statcan_first_release(self, ic, direct_vm, sent):
        mock(direct_vm, CA_CPI, "2024-06")
        mock(direct_vm, CA_CPI, "2025-06")
        i = indexed(direct_vm, ic, CA_CPI, "2024-06", "2025-06")
        assert ic.settle(i)["paid_to_payee"] == GEN * 164_400_000 // 161_400_000

    def test_shared_base_reading(self, ic, direct_vm, sent):
        mock(direct_vm, CPI, "2024-09")
        mock(direct_vm, CPI, "2025-09")
        a = indexed(direct_vm, ic, CPI, "2024-09", "2025-09")
        b = indexed(direct_vm, ic, CPI, "2024-09", "2025-09", amount=2 * GEN, deposit=3 * GEN)
        ic.settle(a)
        direct_vm.clear_mocks()                   # both readings stored: no web needed, same numbers
        assert ic.settle(b)["paid_to_payee"] == 2 * GEN * 324_800_000 // 315_301_000

    def test_outage_reverts_then_settles(self, ic, direct_vm, sent):
        mock(direct_vm, CPI, "2024-09", status=503, body="")
        i = indexed(direct_vm, ic, CPI, "2024-09", "2025-09")
        with direct_vm.expect_revert("no agreed, final figure"):
            ic.settle(i)
        assert ic.clause(i)["status"] == "open" and sent == []
        direct_vm.clear_mocks()
        mock(direct_vm, CPI, "2024-09")
        mock(direct_vm, CPI, "2025-09")
        assert ic.settle(i)["status"] == "paid"

    @pytest.mark.parametrize("kw,msg", [
        (dict(base="2025-09", target="2024-09"), "base before target"),
        (dict(base="2024-Q3", target="2025-09"), "same kind"),
        (dict(void_after="2026-11-30"), "void_after must be after as_of"),
        (dict(basis="median"), "basis must be"),
        (dict(amount=0), "base_amount"),
        (dict(deposit=0), "send the GEN"),
        (dict(as_of="2025-09-30"), "after the end of the period"),
    ])
    def test_create_rules(self, ic, direct_vm, kw, msg):
        a = dict(base="2024-09", target="2025-09")
        a.update(kw)
        base, target = a.pop("base"), a.pop("target")
        with direct_vm.expect_revert(msg):
            indexed(direct_vm, ic, CPI, base, target, **a)


class TestTrigger:
    def test_yes_pays_payee(self, ic, direct_vm, sent):
        mock(direct_vm, HICP, "2022-10")
        i = trigger(direct_vm, ic, HICP, "2022-10", ">=", 10_000_000)
        c = ic.settle(i)
        assert c["status"] == "yes" and sent == [(PAYEE, GEN)] and c["evidence"]["value_e6"] == 10_600_000

    def test_no_returns_stake(self, ic, direct_vm, sent):
        mock(direct_vm, HICP, "2025-06")
        i = trigger(direct_vm, ic, HICP, "2025-06", ">=", 2_500_000)
        assert ic.settle(i)["status"] == "no" and sent == [(addr(direct_vm.sender), GEN)]

    def test_unprovable_first_reverts_latest_settles(self, ic, direct_vm, sent):
        mock(direct_vm, EA_UNEMP, "2024-01")
        a = trigger(direct_vm, ic, EA_UNEMP, "2024-01", ">=", 6_000_000, basis="first")
        with direct_vm.expect_revert("no agreed, final figure"):
            ic.settle(a)
        b = trigger(direct_vm, ic, EA_UNEMP, "2024-01", ">=", 6_000_000, basis="latest")
        assert ic.settle(b)["status"] == "yes" and sent == [(PAYEE, GEN)]

    def test_preliminary_never_settles(self, ic, direct_vm, sent):
        mock(direct_vm, PAYROLLS, "2026-10")
        i = trigger(direct_vm, ic, PAYROLLS, "2026-10", ">=", 159_000_000_000, basis="latest")
        with direct_vm.expect_revert("no agreed, final figure"):
            ic.settle(i)
        assert sent == []

    def test_preliminary_reading_is_stored_but_not_used(self, ic, direct_vm):
        """A stored preliminary reading would pin a number BLS revises: the contract stores it (it is the
        agreed fact) but _value refuses it, so it can never settle a clause."""
        mock(direct_vm, PAYROLLS, "2026-10")
        assert ic.record(PAYROLLS, "2026-10", AS_OF)["preliminary"] is True

    def test_unavailable_voids(self, ic, direct_vm, sent):
        mock(direct_vm, UNRATE, "2025-10")
        i = trigger(direct_vm, ic, UNRATE, "2025-10", ">=", 4_000_000, basis="latest")
        assert ic.settle(i)["status"] == "void" and sent == [(addr(direct_vm.sender), GEN)]

    def test_world_bank(self, ic, direct_vm, sent):
        mock(direct_vm, ZAF_UNEMP, "2024")
        i = trigger(direct_vm, ic, ZAF_UNEMP, "2024", ">=", 30_000_000, basis="latest")
        assert ic.settle(i)["status"] == "yes"

    def test_too_early(self, ic, direct_vm):
        i = trigger(direct_vm, ic, HICP, "2025-06", ">=", 1, as_of="2026-12-03")
        with direct_vm.expect_revert("settled from 2026-12-05"):
            ic.settle(i)

    def test_settle_twice_refused(self, ic, direct_vm, sent):
        mock(direct_vm, HICP, "2022-10")
        i = trigger(direct_vm, ic, HICP, "2022-10", ">=", 10_000_000)
        ic.settle(i)
        with direct_vm.expect_revert("already yes"):
            ic.settle(i)
        assert len(sent) == 1

    def test_void_after_deadline(self, ic, direct_vm, sent):
        i = trigger(direct_vm, ic, EA_UNEMP, "2024-01", ">=", 1, void_after="2026-12-04")
        with direct_vm.expect_revert("only after 2026-12-04"):
            ic.void(i)
        set_tx_time(direct_vm, "2026-12-05T00:00:01Z")
        c = ic.void(i)
        assert c["status"] == "voided" and sent == [(addr(direct_vm.sender), GEN)]

    @pytest.mark.parametrize("kw,msg", [
        (dict(op=">"), "op must be"), (dict(ref="fred:CPIAUCSL"), "ref must be"),
        (dict(period="2025-13"), "period must be"), (dict(ref=US_INFL, period="2024-06"), "annual"),
    ])
    def test_create_rules(self, ic, direct_vm, kw, msg):
        a = dict(ref=HICP, period="2022-10", op=">=")
        a.update(kw)
        with direct_vm.expect_revert(msg):
            trigger(direct_vm, ic, a["ref"], a["period"], a["op"], 1)

    def test_bad_payee(self, ic, direct_vm):
        with direct_vm.expect_revert("payee must be"):
            paid(direct_vm, ic.create_trigger, "bob", HICP, "2022-10", ">=", 1, "first", AS_OF, "2027-01-01", value=GEN)

    def test_views(self, ic, direct_vm):
        assert ic.clause_count() == 0 and ic.clause(5) == {}
        trigger(direct_vm, ic, HICP, "2022-10", ">=", 1)
        c = ic.clause(0)
        assert c["status"] == "open" and c["deposit"] == GEN and c["ref"] == HICP and ic.clause_count() == 1
