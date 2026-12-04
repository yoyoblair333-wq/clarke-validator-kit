"""glsat tests: pure parsers and trigger rules on real API answers (captured on 4 Dec 2026 through a
studionet probe contract, see captured.json), and the ParametricCropInsurance example contract in
genlayer-test direct mode (GenVM v0.2.16 SDK) with the web mocked by those captured answers."""
import gzip, json, re, types
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "crop_insurance.py")
NOW = "2026-12-04T05:00:00Z"
CAP = json.loads((Path(__file__).parent / "captured.json").read_text())
D = date.fromisoformat
GEN = 10 ** 18

# The demo policies: point (degrees x1e4), window, peril, threshold (mm x100)
SITES = {
    "il": (397000, -893000, "06-01", "07-31", "drought", 11000),   # Christian/Sangamon County farmland, Illinois
    "zm": (-168000, 269500, "01-15", "03-15", "drought", 18500),   # near Choma, Southern Province, Zambia
    "ke": (23300, 379900, "10-01", "12-31", "drought", 8500),      # Marsabit, northern Kenya
    "pk": (267300, 677800, "08-01", "08-31", "flood", 24500),      # Dadu, Sindh, Pakistan
}


def _module():
    src = (ROOT / "contracts" / "crop_insurance.py").read_text()
    head = src.split("class ParametricCropInsurance(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("gs")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                   message_raw={"datetime": NOW},
                                                   evm=types.SimpleNamespace(contract_interface=lambda cls: cls))})
    exec(compile(head, "glsat", "exec"), m.__dict__)
    return m


M = _module()


def body(name):
    e = CAP[name]
    if "body_file" in e:
        return gzip.decompress((Path(__file__).parent / e["body_file"]).read_bytes()).decode()
    return e["body"]


def js(name):
    return M.gs_json(body(name))


def window(site, year):
    la, lo, a, b, _, _ = SITES[site]
    return la, lo, D(f"{year}-{a}"), D(f"{year}-{b}")


def mock(vm, url, text, status=200):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"application/json"},
        "body": text if isinstance(text, bytes) else text.encode()}})


def rain(vm, site, year, power=None, era5=None):
    """Mock both sources for one demo window with the real captured answers.
    power/era5: None = captured answer, int = that HTTP status, str = that body."""
    la, lo, s, e = window(site, year)
    for url, val, name in ((M.gs_power_url(la, lo, s, e), power, f"power_{site}_{year}"),
                           (M.gs_era5_url(la, lo, s, e), era5, f"era5_{site}_{year}")):
        assert val is not None or CAP[name]["url"] == url          # the library asks exactly what was captured
        if isinstance(val, int):
            mock(vm, url, "error", status=val)
        else:
            mock(vm, url, body(name) if val is None else val)


def edit(name, fn):
    d = json.loads(body(name))
    fn(d)
    return json.dumps(d)


def read_rain(site, year, power=None, era5=None):
    """The pure read, with the given (possibly edited) payloads."""
    la, lo, s, e = window(site, year)
    p = M.gs_parse_power(M.gs_json(power or body(f"power_{site}_{year}")), s, e)
    r = M.gs_parse_era5(M.gs_json(era5 or body(f"era5_{site}_{year}")), s, e)
    if p is None or r is None:
        return {}
    return {"lat_e4": la, "lon_e4": lo, "start": s.isoformat(), "end": e.isoformat(), "days": p[2],
            "power_mm_x100": p[0], "power_max_day_mm_x100": p[1], "era5_mm_x100": r[0],
            "era5_max_day_mm_x100": r[1], "era5_cell_e4": r[3], "index_mm_x100": (p[0] + r[0]) // 2,
            "spread_bps": M.gs_spread_bps(p[0], r[0])}


# ------------------------------------------------------------------ exact numbers

class TestNumbers:
    @pytest.mark.parametrize("x,scale,want", [("11.96", 2, 1196), ("0.0", 2, 0), ("0.20", 2, 20), ("44.9", 2, 4490),
                                              ("853", 2, 85300), ("0.005", 2, 1), ("0.004", 2, 0), ("2.1E1", 2, 2100),
                                              ("-999.0", 2, -99900), ("-0.004", 2, 0), ("39.75", 4, 397500),
                                              ("-89.25", 4, -892500), ("26.725006", 4, 267250), ("1761", 0, 1761),
                                              ("-3000", 0, -3000), (7, 2, 700)])
    def test_dec(self, x, scale, want):
        assert M.gs_dec(x, scale) == want

    @pytest.mark.parametrize("x", [None, True, 1.5, "", "abc", "1.2.3", "NaN", "1e999", " - 1"])
    def test_dec_rejects(self, x):
        assert M.gs_dec(x, 2) is None

    def test_json_keeps_numbers_as_text(self):
        assert M.gs_json('{"a": 0.1, "b": [1, 2.50], "c": NaN}') == {"a": "0.1", "b": ["1", "2.50"], "c": None}
        assert M.gs_json("<html>") is None and M.gs_json("") is None

    @pytest.mark.parametrize("v,want", [(397000, "39.7000"), (-893000, "-89.3000"), (0, "0.0000"), (-5, "-0.0005"),
                                        (900000, "90.0000"), (-1800000, "-180.0000"), (23300, "2.3300")])
    def test_fmt_e4(self, v, want):
        assert M.gs_fmt_e4(v) == want

    def test_spread(self):
        assert M.gs_spread_bps(0, 0) == 0 and M.gs_spread_bps(100, 100) == 0
        assert M.gs_spread_bps(21891, 4760) == 7825 and M.gs_spread_bps(4760, 21891) == 7825
        assert M.gs_spread_bps(0, 1) == 10_000

    def test_modis_day(self):
        assert M.gs_modis_day(D("2012-07-01")) == "A2012183" and M.gs_modis_day(D("2024-12-31")) == "A2024366"


class TestArguments:
    def test_window_rules(self):
        s, e = M.gs_window("2012-06-01", "2012-07-31")
        assert (s, e) == (D("2012-06-01"), D("2012-07-31"))
        assert M.gs_settles_on(D("2026-08-06")) == D("2026-12-04")
        assert M.gs_window("2026-07-01", "2026-08-06")[1] == D("2026-08-06")     # final exactly today

    @pytest.mark.parametrize("start,end,msg", [("2012-07-31", "2012-06-01", "end must not be before start"),
                                               ("2012-01-01", "2013-01-01", "at most 366 days"),
                                               ("1980-12-31", "1981-01-31", "on or after 1981-01-01"),
                                               ("2026-07-01", "2026-08-07", "final from 2026-12-05"),
                                               ("2012-6-1", "2012-07-31", "start must be YYYY-MM-DD"),
                                               ("2012-02-30", "2012-03-31", "not a real calendar date")])
    def test_window_refusals(self, start, end, msg):
        with pytest.raises(ValueError, match=re.escape(msg)):
            M.gs_window(start, end)

    def test_future_windows_allowed_for_policies(self):
        assert M.gs_window("2027-06-01", "2027-07-31", settled=False)[0] == D("2027-06-01")

    @pytest.mark.parametrize("lat,lon", [(900001, 0), (0, -1800001), (39.7, 0), (True, 0), ("397000", 0), (None, 0)])
    def test_bad_coordinates(self, lat, lon):
        with pytest.raises(ValueError, match=r"^\[EXPECTED\] (lat|lon)_e4 must be"):
            M.gs_latlon(lat, lon)


# ------------------------------------------------------------------ NASA POWER

class TestPower:
    @pytest.mark.parametrize("site,year,total,top", [("il", 2012, 4113, 1417), ("il", 2014, 21269, 2859),
                                                     ("zm", 2024, 17788, 3376), ("zm", 2023, 37503, 3318),
                                                     ("ke", 2022, 8183, 1088), ("ke", 2021, 21891, 4024),
                                                     ("ke", 2019, 32699, 5286), ("pk", 2022, 85341, 18371),
                                                     ("pk", 2021, 201, 171)])
    def test_real_seasons(self, site, year, total, top):
        _, _, s, e = window(site, year)
        assert M.gs_parse_power(js(f"power_{site}_{year}"), s, e) == (total, top, (e - s).days + 1)

    def test_url_matches_capture(self):
        la, lo, s, e = window("il", 2012)
        assert M.gs_power_url(la, lo, s, e) == CAP["power_il_2012"]["url"]

    def test_near_real_time_source_is_refused(self):
        """Real answer for Nov 2026: POWER fills recent days from GEOS-IT, which MERRA-2 replaces later."""
        d = js("power_recent")
        assert d["header"]["sources"] == ["GEOSIT"]
        assert M.gs_parse_power(d, D("2026-11-01"), D("2026-11-30")) is None

    def test_merra2_month_parses(self):
        assert M.gs_parse_power(js("power_recent_old"), D("2026-07-01"), D("2026-07-31"))[2] == 31

    def test_window_slice_equals_climatology(self):
        """The 61-day request and the 15-year request give the same daily values (same dataset version)."""
        clim = js("power_il_clim")["properties"]["parameter"]["PRECTOTCORR"]
        one = js("power_il_2012")["properties"]["parameter"]["PRECTOTCORR"]
        assert all(clim[k] == v for k, v in one.items())

    @pytest.mark.parametrize("change", [
        lambda d: d["header"].update(sources=["MERRA2", "GEOSIT"]),
        lambda d: d["header"].update(sources="MERRA2"),
        lambda d: d["header"].update(start="20120602"),
        lambda d: d["parameters"]["PRECTOTCORR"].update(units="mm/hour"),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20120615": -999.0}),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20120615": -0.5}),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20120615": None}),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20120615": "1,2"}),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].pop("20120615"),
        lambda d: d["properties"]["parameter"]["PRECTOTCORR"].update({"20120801": 0.0}),
        lambda d: d["properties"]["parameter"].pop("PRECTOTCORR"),
        lambda d: d.pop("header"),
    ])
    def test_malformed_is_refused(self, change):
        d = json.loads(body("power_il_2012"), parse_float=str)
        change(d)
        assert M.gs_parse_power(M.gs_json(json.dumps(d)), D("2012-06-01"), D("2012-07-31")) is None

    def test_error_bodies_are_refused(self):
        assert CAP["power_badlat"]["status"] == 422
        assert M.gs_parse_power(js("power_badlat"), D("2012-06-01"), D("2012-06-30")) is None
        assert M.gs_parse_power(None, D("2012-06-01"), D("2012-06-30")) is None
        assert M.gs_parse_power([], D("2012-06-01"), D("2012-06-30")) is None


# ------------------------------------------------------------------ ERA5 via Open-Meteo

class TestEra5:
    @pytest.mark.parametrize("site,year,total,cell", [("il", 2012, 3350, [397500, -892500]), ("il", 2014, 22090, [397500, -892500]),
                                                      ("zm", 2024, 10650, [-167500, 270000]), ("ke", 2021, 4760, [22500, 380000]),
                                                      ("pk", 2022, 36510, [267500, 677500])])
    def test_real_seasons(self, site, year, total, cell):
        _, _, s, e = window(site, year)
        got = M.gs_parse_era5(js(f"era5_{site}_{year}"), s, e)
        assert got[0] == total and got[2] == (e - s).days + 1 and got[3] == cell

    def test_not_yet_in_archive_is_refused(self):
        """Real answer asked on 4 Dec 2026 for 20 Nov-3 Dec: the last five days are null."""
        d = js("era5_recent")
        assert d["daily"]["precipitation_sum"][-5:] == [None] * 5
        assert M.gs_parse_era5(d, D("2026-11-20"), D("2026-12-03")) is None

    def test_error_body_is_refused(self):
        assert CAP["era5_badrange"]["status"] == 400
        assert M.gs_parse_era5(js("era5_badrange"), D("2012-07-31"), D("2012-06-01")) is None

    def test_window_slice_equals_climatology(self):
        clim = js("era5_il_clim")["daily"]
        one = js("era5_il_2012")["daily"]
        i = clim["time"].index("2012-06-01")
        assert clim["precipitation_sum"][i:i + 61] == one["precipitation_sum"]

    @pytest.mark.parametrize("change", [
        lambda d: d["daily"]["precipitation_sum"].__setitem__(10, None),
        lambda d: d["daily"]["precipitation_sum"].__setitem__(10, "-0.10"),
        lambda d: d["daily"]["precipitation_sum"].pop(),
        lambda d: d["daily"]["time"].__setitem__(0, "2012-05-31"),
        lambda d: d["daily_units"].update(precipitation_sum="inch"),
        lambda d: d.update(utc_offset_seconds="3600"),
        lambda d: d.update(error=True),
        lambda d: d.update(latitude=None),
        lambda d: d.pop("daily"),
    ])
    def test_malformed_is_refused(self, change):
        d = json.loads(body("era5_il_2012"), parse_float=str, parse_int=str)
        change(d)
        assert M.gs_parse_era5(M.gs_json(json.dumps(d)), D("2012-06-01"), D("2012-07-31")) is None


# ------------------------------------------------------------------ trigger rule

class TestOutcome:
    @pytest.mark.parametrize("site,year,want", [("il", 2012, "yes"), ("il", 2014, "no"), ("zm", 2024, "yes"),
                                                ("zm", 2023, "no"), ("ke", 2022, "yes"), ("ke", 2021, "unknown"),
                                                ("ke", 2019, "no"), ("pk", 2022, "yes"), ("pk", 2021, "no")])
    def test_real_seasons(self, site, year, want):
        _, _, _, _, peril, thr = SITES[site]
        assert M.rain_outcome(read_rain(site, year), peril, thr, 5000) == want

    def test_kenya_2021_straddle(self):
        """POWER saw 218.91 mm, ERA5 47.60 mm: on both sides of 85 mm and 78% apart."""
        r = read_rain("ke", 2021)
        assert (r["power_mm_x100"], r["era5_mm_x100"], r["spread_bps"]) == (21891, 4760, 7825)
        assert M.rain_outcome(r, "drought", 8500, 7825) == "no"            # within a looser limit: the mean (133.25 mm) decides
        assert M.rain_outcome(r, "drought", 8500, 7824) == "unknown"

    def r(self, a, b):
        return {"power_mm_x100": a, "era5_mm_x100": b, "index_mm_x100": (a + b) // 2, "spread_bps": M.gs_spread_bps(a, b)}

    @pytest.mark.parametrize("a,b,peril,thr,spread,want", [
        (100, 100, "drought", 101, 0, "yes"), (100, 100, "drought", 100, 0, "no"),     # strictly below
        (100, 100, "flood", 100, 0, "yes"), (99, 99, "flood", 100, 0, "no"),           # at or above
        (90, 120, "drought", 100, 5000, "no"), (90, 105, "drought", 100, 5000, "yes"),  # straddle: mean 105 / 97
        (90, 120, "flood", 100, 5000, "yes"), (90, 105, "flood", 100, 5000, "no"),
        (10, 1000, "drought", 100, 5000, "unknown"), (10, 1000, "flood", 100, 10000, "yes"),
        (0, 0, "drought", 1, 0, "yes"), (0, 0, "flood", 1, 0, "no"),
        (5, 5000, "drought", 6000, 0, "yes"),                                          # far apart but both trigger
    ])
    def test_rule(self, a, b, peril, thr, spread, want):
        assert M.rain_outcome(self.r(a, b), peril, thr, spread) == want

    def test_empty_reading_is_unknown(self):
        assert M.rain_outcome({}, "drought", 100, 5000) == "unknown"

    def test_bad_peril(self):
        with pytest.raises(ValueError, match="peril must be"):
            M.rain_outcome(self.r(1, 1), "fire", 100, 0)


# ------------------------------------------------------------------ MODIS NDVI and NOAA GHCN

NDVI, REL = "250m_16_days_NDVI", "250m_16_days_pixel_reliability"


def ndvi_rows(name, s, e):
    n = M.gs_parse_modis(js(f"modis_ndvi_{name}"), NDVI, D(s), D(e))
    r = M.gs_parse_modis(js(f"modis_rel_{name}"), REL, D(s), D(e))
    return M.gs_ndvi_combine(n, r)


class TestNdvi:
    def test_illinois_corn_2012_vs_2014(self):
        a = ndvi_rows("ilA_2012", "2012-07-01", "2012-08-31")
        b = ndvi_rows("ilA_2014", "2014-07-01", "2014-08-31")
        assert [x[1] for x in a] == [7434, 6721, 6242, 5292]
        assert [x[1] for x in b] == [9035, 9109, 8834, 6845]
        assert all(x[2] == x[3] == 81 for x in a + b)                       # 9 x 9 pixels, all good or marginal
        assert [x[4] for x in a] == ["2021212101439", "2021213104203", "2021214064934", "2021215101557"]  # NASA processing dates kept

    def test_cloudy_pixels_are_left_out(self):
        rows = ndvi_rows("zmC_2023", "2023-01-15", "2023-03-15")
        assert rows[0][2:4] == [38, 81]                                      # 43 pixels flagged snow/cloud

    def test_urls_match_capture(self):
        assert M.gs_modis_url(397000, -893000, D("2012-07-01"), D("2012-08-31"), NDVI) == CAP["modis_ndvi_ilA_2012"]["url"]

    def test_more_than_ten_composites_is_refused_by_the_api(self):
        assert CAP["modis_ndvi_toolong"]["status"] == 400 and "maximum subset tiles support of 10" in body("modis_ndvi_toolong")
        assert M.GS_MAX_NDVI_DAYS // 16 <= 10

    @pytest.mark.parametrize("change", [
        lambda d: d.update(band="250m_16_days_EVI"),
        lambda d: d["subset"][0]["data"].pop(),
        lambda d: d["subset"].append(dict(d["subset"][0])),
        lambda d: d["subset"][0].update(calendar_date="12-07-2012"),
        lambda d: d.update(nrows="x"),
        lambda d: d.pop("subset"),
    ])
    def test_malformed_modis(self, change):
        d = json.loads(body("modis_ndvi_ilA_2012"))
        change(d)
        assert M.gs_parse_modis(M.gs_json(json.dumps(d)), NDVI, D("2012-07-01"), D("2012-08-31")) is None

    def test_combine_rules(self):
        n = {"2012-07-11": ("p", ["5000", "-3000", "7000", "12000"])}
        assert M.gs_ndvi_combine(n, {"2012-07-11": ("p", ["0", "0", "1", "0"])}) is None              # out of range
        n = {"2012-07-11": ("p", ["5000", "-3000", "7000", "6000"])}
        assert M.gs_ndvi_combine(n, {"2012-07-11": ("p", ["0", "0", "1", "3"])}) == [["2012-07-11", 5000, 2, 4, "p"]]
        assert M.gs_ndvi_combine(n, {"2012-07-11": ("p", ["3", "3", "3", "3"])})[0][1:3] == [None, 0]
        assert M.gs_ndvi_combine(n, {"2012-07-27": ("p", ["0"] * 4)}) is None                        # different composites
        assert M.gs_ndvi_combine({}, {}) is None


class TestGhcn:
    def test_springfield_gauge(self):
        assert M.gs_parse_ghcn(js("ghcn_spi_2012"), "USW00093822", D("2012-06-01"), D("2012-07-31")) == (327, 61, 97)
        assert M.gs_parse_ghcn(js("ghcn_spi_2014"), "USW00093822", D("2014-06-01"), D("2014-07-31")) == (2898, 61, 653)

    def test_unknown_station_is_empty(self):
        assert json.loads(body("ghcn_unknown")) == []
        assert M.gs_parse_ghcn(js("ghcn_unknown"), "USW99999999", D("2012-06-01"), D("2012-07-31")) == (0, 0, 0)

    @pytest.mark.parametrize("change", [
        lambda d: d[0].update(STATION="USW00000001"), lambda d: d.append(dict(d[0])),
        lambda d: d[0].update(PRCP="-1.0"), lambda d: d[0].update(PRCP=None), lambda d: d[0].update(DATE="2012-05-31"),
    ])
    def test_malformed(self, change):
        d = json.loads(body("ghcn_spi_2012"))
        change(d)
        assert M.gs_parse_ghcn(M.gs_json(json.dumps(d)), "USW00093822", D("2012-06-01"), D("2012-07-31")) is None


class TestDroppedSources:
    def test_firms_needs_a_key(self):
        assert CAP["firms_nokey"]["status"] == 400 and body("firms_nokey").strip() == "Invalid MAP_KEY."


# ------------------------------------------------------------------ contract (direct mode)

@pytest.fixture
def ins(direct_vm, direct_deploy, direct_alice):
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


def create(vm, c, who, site, year, cover=GEN, premium=GEN // 10, spread=5000, **kw):
    la, lo, a, b, peril, thr = SITES[site]
    args = dict(insured=addr(who), peril=peril, lat_e4=la, lon_e4=lo, start=f"{year}-{a}", end=f"{year}-{b}",
                threshold_mm_x100=thr, max_spread_bps=spread, premium=premium,
                sale_ends="2026-12-31T00:00:00Z", void_after="2027-01-31T00:00:00Z")
    args.update(kw)
    vm.value = cover
    try:
        return c.create_policy(*args.values())
    finally:
        vm.value = 0


def buy(vm, c, insured, pid, premium=GEN // 10):
    insurer = vm.sender
    vm.sender, vm.value = insured, premium
    try:
        return c.pay_premium(pid)
    finally:
        vm.sender, vm.value = insurer, 0


class TestReadings:
    def test_record_rain_real(self, ins, direct_vm):
        rain(direct_vm, "il", 2012)
        r = ins.record_rain(397000, -893000, "2012-06-01", "2012-07-31")
        assert r == {"lat_e4": 397000, "lon_e4": -893000, "start": "2012-06-01", "end": "2012-07-31", "days": 61,
                     "power_mm_x100": 4113, "power_max_day_mm_x100": 1417, "era5_mm_x100": 3350,
                     "era5_max_day_mm_x100": 990, "era5_cell_e4": [397500, -892500],
                     "index_mm_x100": 3731, "spread_bps": 1855}
        assert ins.reading("rain|397000|-893000|2012-06-01|2012-07-31") == r

    def test_validator_with_the_same_data_agrees(self, ins, direct_vm):
        rain(direct_vm, "zm", 2024)
        ins.record_rain(-168000, 269500, "2024-01-15", "2024-03-15")
        assert direct_vm.run_validator() is True

    def test_validator_seeing_another_number_rejects(self, ins, direct_vm):
        rain(direct_vm, "zm", 2024)
        ins.record_rain(-168000, 269500, "2024-01-15", "2024-03-15")
        direct_vm.clear_mocks()
        rain(direct_vm, "zm", 2024, era5=body("era5_zm_2024").replace("24.90", "24.80", 1))
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("which", ["power", "era5"])
    def test_validator_with_a_source_down_rejects(self, ins, direct_vm, which):
        rain(direct_vm, "zm", 2024)
        ins.record_rain(-168000, 269500, "2024-01-15", "2024-03-15")
        direct_vm.clear_mocks()
        rain(direct_vm, "zm", 2024, **{which: 503})
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("kw", [{"power": 503}, {"era5": 429}, {"power": "<html>busy</html>"},
                                    {"era5": body("era5_badrange")},
                                    {"power": edit("power_il_2012", lambda d: d["header"].update(sources=["GEOSIT"]))}])
    def test_unknown_refuses_and_stores_nothing(self, ins, direct_vm, kw):
        rain(direct_vm, "il", 2012, **kw)
        with direct_vm.expect_revert("did not give validators an agreed"):
            ins.record_rain(397000, -893000, "2012-06-01", "2012-07-31")
        assert ins.reading("rain|397000|-893000|2012-06-01|2012-07-31") == {}

    def test_leader_unknown_is_rejected_by_a_validator_that_can_read(self, ins, direct_vm):
        """A leader cannot block a payout by claiming "unknown": a validator that gets the data disagrees."""
        rain(direct_vm, "il", 2012, era5=503)
        with direct_vm.expect_revert("did not give validators an agreed"):
            ins.record_rain(397000, -893000, "2012-06-01", "2012-07-31")
        direct_vm.clear_mocks()
        rain(direct_vm, "il", 2012)
        assert direct_vm.run_validator() is False
        direct_vm.clear_mocks()
        rain(direct_vm, "il", 2012, power=503)                      # a validator that also cannot read agrees
        assert direct_vm.run_validator() is True

    def test_stored_reading_needs_no_web(self, ins, direct_vm):
        rain(direct_vm, "il", 2014)
        r = ins.record_rain(397000, -893000, "2014-06-01", "2014-07-31")
        direct_vm.clear_mocks()
        assert ins.record_rain(397000, -893000, "2014-06-01", "2014-07-31") == r

    def test_recent_window_refused_before_any_request(self, ins, direct_vm):
        with direct_vm.expect_revert("final from 2026-12-05"):
            ins.record_rain(397000, -893000, "2026-07-01", "2026-08-07")

    def test_record_ndvi(self, ins, direct_vm):
        for b, t in ((NDVI, "ndvi"), (REL, "rel")):
            mock(direct_vm, M.gs_modis_url(397000, -893000, D("2012-07-01"), D("2012-08-31"), b), body(f"modis_{t}_ilA_2012"))
        r = ins.record_ndvi(397000, -893000, "2012-07-01", "2012-08-31")
        assert r["mean_ndvi_e4"] == (7434 + 6721 + 6242 + 5292) // 4 and len(r["composites"]) == 4
        assert r["product"] == "MOD13Q1"
        assert direct_vm.run_validator() is True

    def test_ndvi_window_limit(self, ins, direct_vm):
        with direct_vm.expect_revert("at most 160 days"):
            ins.record_ndvi(397000, -893000, "2012-01-01", "2012-12-31")

    def test_record_station(self, ins, direct_vm):
        mock(direct_vm, M.gs_ghcn_url("USW00093822", D("2012-06-01"), D("2012-07-31")), body("ghcn_spi_2012"))
        r = ins.record_station("usw00093822", "2012-06-01", "2012-07-31")
        assert r == {"station": "USW00093822", "start": "2012-06-01", "end": "2012-07-31", "days": 61,
                     "days_reported": 61, "total_mm_x10": 327, "max_day_mm_x10": 97}

    def test_unknown_station_refuses(self, ins, direct_vm):
        mock(direct_vm, M.gs_ghcn_url("USW99999999", D("2012-06-01"), D("2012-07-31")), body("ghcn_unknown"))
        with direct_vm.expect_revert("did not give validators an agreed"):
            ins.record_station("USW99999999", "2012-06-01", "2012-07-31")

    def test_bad_station_id(self, ins, direct_vm):
        with direct_vm.expect_revert("station must be an 11-character"):
            ins.record_station("USW-0009382", "2012-06-01", "2012-07-31")


class TestPolicies:
    @pytest.mark.parametrize("site,year", [("il", 2012), ("zm", 2024), ("ke", 2022), ("pk", 2022)])
    def test_trigger_pays_the_insured(self, ins, direct_vm, direct_alice, direct_bob, sent, site, year):
        pid = create(direct_vm, ins, direct_bob, site, year)
        assert ins.policy(pid)["state"] == "offered" and ins.policy(pid)["cover"] == GEN
        buy(direct_vm, ins, direct_bob, pid)
        rain(direct_vm, site, year)
        p = ins.settle(pid)
        assert p["state"] == "paid" and p["outcome"] == "yes"
        assert sent == [(addr(direct_bob), GEN), (addr(direct_alice), GEN // 10)]

    @pytest.mark.parametrize("site,year", [("il", 2014), ("zm", 2023), ("ke", 2019), ("pk", 2021)])
    def test_normal_season_returns_cover_and_premium_to_insurer(self, ins, direct_vm, direct_alice, direct_bob, sent, site, year):
        pid = create(direct_vm, ins, direct_bob, site, year)
        buy(direct_vm, ins, direct_bob, pid)
        rain(direct_vm, site, year)
        p = ins.settle(pid)
        assert p["state"] == "no_claim" and p["outcome"] == "no"
        assert sent == [(addr(direct_alice), GEN + GEN // 10)]

    def test_settled_policy_keeps_the_reading(self, ins, direct_vm, direct_bob, sent):
        pid = create(direct_vm, ins, direct_bob, "il", 2012)
        buy(direct_vm, ins, direct_bob, pid)
        rain(direct_vm, "il", 2012)
        ins.settle(pid)
        assert ins.policy(pid)["reading"] == {"days": 61, "era5_mm_x100": 3350, "index_mm_x100": 3731,
                                              "power_mm_x100": 4113, "spread_bps": 1855}
        with direct_vm.expect_revert("policy is paid"):
            ins.settle(pid)

    def test_sources_disagree_reverts_then_void_refunds_premium(self, ins, direct_vm, direct_alice, direct_bob, sent):
        pid = create(direct_vm, ins, direct_bob, "ke", 2021)
        buy(direct_vm, ins, direct_bob, pid)
        rain(direct_vm, "ke", 2021)
        with direct_vm.expect_revert("disagree at the threshold (NASA POWER 21891, ERA5 4760 mm x100, 7825 bps apart"):
            ins.settle(pid)
        assert ins.policy(pid)["state"] == "active" and sent == []
        with direct_vm.expect_revert("can be voided after 2027-01-31T00:00:00Z"):
            ins.void(pid)
        set_tx_time(direct_vm, "2027-01-31T00:00:00Z")
        assert ins.void(pid)["state"] == "void"
        assert sent == [(addr(direct_bob), GEN // 10), (addr(direct_alice), GEN)]

    def test_wider_spread_limit_settles_kenya_2021_on_the_mean(self, ins, direct_vm, direct_bob, sent):
        pid = create(direct_vm, ins, direct_bob, "ke", 2021, spread=8000)
        buy(direct_vm, ins, direct_bob, pid)
        rain(direct_vm, "ke", 2021)
        assert ins.settle(pid)["outcome"] == "no"                 # mean 133.25 mm is above 85 mm

    def test_unknown_data_reverts_and_keeps_policy_active(self, ins, direct_vm, direct_bob, sent):
        pid = create(direct_vm, ins, direct_bob, "il", 2012)
        buy(direct_vm, ins, direct_bob, pid)
        rain(direct_vm, "il", 2012, era5=503)
        with direct_vm.expect_revert("did not give validators an agreed"):
            ins.settle(pid)
        assert ins.policy(pid)["state"] == "active" and sent == []
        direct_vm.clear_mocks()
        rain(direct_vm, "il", 2012)
        assert ins.settle(pid)["state"] == "paid"

    def test_two_policies_share_one_reading(self, ins, direct_vm, direct_bob, sent):
        a = create(direct_vm, ins, direct_bob, "il", 2012)
        b = create(direct_vm, ins, direct_bob, "il", 2012, threshold_mm_x100=3000)   # 30 mm: not a drought by this policy
        buy(direct_vm, ins, direct_bob, a)
        buy(direct_vm, ins, direct_bob, b)
        rain(direct_vm, "il", 2012)
        assert ins.settle(a)["outcome"] == "yes"
        direct_vm.clear_mocks()                                     # second settle reads storage only
        assert ins.settle(b)["outcome"] == "no"

    def test_settle_before_data_is_final(self, ins, direct_vm, direct_bob):
        pid = create(direct_vm, ins, direct_bob, "il", 2026, sale_ends="2026-05-31T00:00:00Z")
        with direct_vm.expect_revert("policy is offered"):
            ins.settle(pid)
        set_tx_time(direct_vm, "2026-05-01T00:00:00Z")
        buy(direct_vm, ins, direct_bob, pid)
        set_tx_time(direct_vm, "2026-11-27T23:59:59Z")
        with direct_vm.expect_revert("final from 2026-11-28; settle then"):
            ins.settle(pid)

    def test_premium_rules(self, ins, direct_vm, direct_alice, direct_bob, direct_charlie):
        pid = create(direct_vm, ins, direct_bob, "il", 2012)
        with direct_vm.expect_revert("only the insured can pay"):
            buy(direct_vm, ins, direct_charlie, pid)
        with direct_vm.expect_revert(f"send exactly the premium: {GEN // 10}"):
            buy(direct_vm, ins, direct_bob, pid, premium=GEN // 10 - 1)
        set_tx_time(direct_vm, "2026-12-31T00:00:01Z")
        with direct_vm.expect_revert("on sale until 2026-12-31T00:00:00Z"):
            buy(direct_vm, ins, direct_bob, pid)
        set_tx_time(direct_vm, NOW)
        buy(direct_vm, ins, direct_bob, pid)
        with direct_vm.expect_revert("policy is active"):
            buy(direct_vm, ins, direct_bob, pid)

    def test_cancel_before_premium(self, ins, direct_vm, direct_alice, direct_bob, sent):
        pid = create(direct_vm, ins, direct_bob, "pk", 2022, cover=3 * GEN)
        direct_vm.sender = direct_bob
        with direct_vm.expect_revert("only the insurer can cancel"):
            ins.cancel(pid)
        direct_vm.sender = direct_alice
        assert ins.cancel(pid)["state"] == "cancelled"
        assert sent == [(addr(direct_alice), 3 * GEN)]
        with direct_vm.expect_revert("policy is cancelled"):
            buy(direct_vm, ins, direct_bob, pid)

    def test_cannot_cancel_after_premium(self, ins, direct_vm, direct_bob):
        pid = create(direct_vm, ins, direct_bob, "pk", 2022)
        buy(direct_vm, ins, direct_bob, pid)
        with direct_vm.expect_revert("policy is active"):
            ins.cancel(pid)

    def test_zero_premium_policy(self, ins, direct_vm, direct_alice, direct_bob, sent):
        pid = create(direct_vm, ins, direct_bob, "pk", 2021, premium=0)
        buy(direct_vm, ins, direct_bob, pid, premium=0)
        rain(direct_vm, "pk", 2021)
        ins.settle(pid)
        assert sent == [(addr(direct_alice), GEN)]

    def test_count_and_missing(self, ins, direct_vm, direct_bob):
        assert ins.policy_count() == 0 and ins.policy(1) == {}
        create(direct_vm, ins, direct_bob, "il", 2012)
        create(direct_vm, ins, direct_bob, "il", 2014)
        assert ins.policy_count() == 2
        with direct_vm.expect_revert("no such policy"):
            ins.settle(3)

    @pytest.mark.parametrize("kw,msg", [({"peril": "fire"}, "peril must be drought or flood"),
                                        ({"lat_e4": 950000}, "lat_e4 must be"),
                                        ({"start": "2012-08-01"}, "end must not be before start"),
                                        ({"threshold_mm_x100": 0}, "threshold_mm_x100 must be"),
                                        ({"max_spread_bps": 10001}, "max_spread_bps must be"),
                                        ({"premium": -1}, "premium must be"),
                                        ({"sale_ends": "soon"}, "sale_ends must be"),
                                        ({"void_after": "2026-12-01T00:00:00Z"}, "void_after must be later"),
                                        ({"insured": "0x12"}, "insured must be"),
                                        ({"cover": 0}, "send the cover")])
    def test_bad_policies(self, ins, direct_vm, direct_bob, kw, msg):
        cover = kw.pop("cover", GEN)
        with direct_vm.expect_revert(msg):
            create(direct_vm, ins, direct_bob, "il", 2012, cover=cover, **kw)
