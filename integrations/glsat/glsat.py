# ======================= glsat v1 (MIT) - begin =======================
# Consensus-safe Earth-observation and weather readings for GenLayer Intelligent Contracts, from
# public, key-free APIs. Inline this block into a contract (build.py does it). Needs: json, re,
# `from datetime import date, timedelta` and `from genlayer import *` already imported.
#
#   rain_season(lat_e4, lon_e4, start, end)   -> season rainfall from TWO independent sources:
#        NASA POWER (MERRA-2 reanalysis, PRECTOTCORR) and ECMWF ERA5 (via the Open-Meteo archive)
#   rain_outcome(reading, peril, threshold_mm_x100, max_spread_bps) -> "yes" | "no" | "unknown"
#   ndvi_season(lat_e4, lon_e4, start, end)   -> MODIS Terra 250 m NDVI composites (ORNL DAAC)
#   station_rain(station, start, end)         -> NOAA GHCN-Daily rain-gauge total (NCEI)
#
# Design rules
#   * Only finalised history. Every window must end at least GS_LAG_DAYS (120) days before the
#     transaction's own UTC date. ERA5's preliminary release (ERA5T) is replaced by validated ERA5
#     2-3 months later; POWER's MERRA-2 values are "a month behind" and NASA advises staying 2
#     months behind near-real-time. The date comes from the transaction, so every validator
#     applies the same cut-off. POWER answers that name any source other than MERRA-2 (the
#     near-real-time GEOS FP-IT fill) are refused as not final.
#   * Fixed identifiers. URLs are built from integers (coordinates x1e4) and ISO dates only, so
#     every validator asks for byte-identical URLs.
#   * No floats. JSON numbers are parsed as text and scaled to integers by hand (rain in mm x100).
#   * Complete or nothing. Every day of the window must be present in both sources; a missing,
#     null or fill value (-999) makes the reading unknown, never zero rain.
#   * Validators redo the whole read and compare the canonical dict with strict equality. The
#     leader's {} ("unknown") is rejected by any validator that can read the data.
#   * Outage, malformed payload, wrong window or not-final data -> {} (unknown). Callers revert.

GS_MAX_BODY = 400_000
GS_UA = "glsat/1"
GS_LAG_DAYS = 120
GS_MAX_DAYS = 366
GS_MAX_NDVI_DAYS = 160            # ORNL serves at most 10 composites (16 days each) per request
GS_FIRST_DAY = date(1981, 1, 1)   # MERRA-2 in POWER starts 1981-01-01
GS_FIRST_NDVI_DAY = date(2000, 2, 18)
GS_DEC_RE = re.compile(r"(-?)(\d{1,30})(?:\.(\d{1,30}))?(?:[eE]([+-]?\d{1,2}))?")
GS_DAY_RE = re.compile(r"(19|20)\d\d-\d\d-\d\d")
GS_STATION_RE = re.compile(r"[A-Z0-9]{11}")
GS_PERILS = ("drought", "flood")
GS_NDVI_FILL = -3000
GS_GOOD_PIXELS = ("0", "1")       # MOD13Q1 pixel reliability: 0 good, 1 marginal (2 snow, 3 cloudy)


def gs_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- exact numbers (pure)

def gs_dec(x, scale: int):
    """Decimal text ("11.96", "0.0", "2.1E1", "-999.0") -> int(value * 10**scale), rounded half away
    from zero. None for anything that is not plain decimal text (bool, float, None, "")."""
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        return None
    m = GS_DEC_RE.fullmatch(str(x).strip())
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


def gs_json(text: str):
    """JSON with numbers kept as their original text (no float rounding). None if invalid."""
    try:
        return json.loads(text, parse_float=str, parse_int=str, parse_constant=lambda c: None)
    except Exception:
        return None


def gs_fmt_e4(v: int) -> str:
    """Coordinate x1e4 -> fixed decimal text: 398000 -> "39.8000", -896500 -> "-89.6500"."""
    a = abs(v)
    return ("-" if v < 0 else "") + f"{a // 10000}.{a % 10000:04d}"


def gs_spread_bps(a: int, b: int) -> int:
    """How far apart two non-negative totals are, in basis points of the larger one."""
    hi = max(a, b)
    return 0 if hi == 0 else (abs(a - b) * 10_000) // hi


# ---------------------------------------------------------------- arguments

def gs_coord(v, name: str, limit: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not (-limit <= v <= limit):
        gs_fail(f"{name} must be an integer in degrees x10000 (for example 398000 for 39.8)")
    return v


def gs_latlon(lat_e4, lon_e4) -> tuple:
    return gs_coord(lat_e4, "lat_e4", 900_000), gs_coord(lon_e4, "lon_e4", 1_800_000)


def gs_day(s, name: str = "day") -> date:
    s = str(s or "").strip()
    if not GS_DAY_RE.fullmatch(s):
        gs_fail(f"{name} must be YYYY-MM-DD")
    try:
        return date.fromisoformat(s)
    except ValueError:
        gs_fail(f"{name} is not a real calendar date")


def gs_tx_day() -> date:
    """UTC date of the transaction (the same for every validator)."""
    return date.fromisoformat(str(gl.message_raw["datetime"])[:10])


def gs_settles_on(end: date) -> date:
    """First UTC date on which a window ending on `end` may be read."""
    return end + timedelta(days=GS_LAG_DAYS)


def gs_window(start, end, max_days: int = GS_MAX_DAYS, first: date = GS_FIRST_DAY, settled: bool = True) -> tuple:
    """Validated (start, end) dates. settled=True also requires the window to be final today."""
    s, e = gs_day(start, "start"), gs_day(end, "end")
    if e < s:
        gs_fail("end must not be before start")
    if (e - s).days + 1 > max_days:
        gs_fail(f"the window may be at most {max_days} days")
    if s < first:
        gs_fail(f"the window must start on or after {first.isoformat()}")
    if settled and gs_tx_day() < gs_settles_on(e):
        gs_fail(f"data for a window ending {e.isoformat()} is final from {gs_settles_on(e).isoformat()} "
                f"({GS_LAG_DAYS} days later)")
    return s, e


def gs_days(s: date, e: date) -> list:
    return [(s + timedelta(days=i)).isoformat() for i in range((e - s).days + 1)]


# ---------------------------------------------------------------- transport

def gs_get(url: str):
    """Non-deterministic GET -> (status, text), or None on any transport problem."""
    try:
        r = gl.nondet.web.get(url, headers={"Accept": "application/json", "User-Agent": GS_UA})
        body = r.body or b""
        if len(body) > GS_MAX_BODY:
            return None
        return int(r.status), body.decode("utf-8", "replace")
    except Exception:
        return None


def gs_fetch_json(url: str):
    got = gs_get(url)
    return gs_json(got[1]) if got is not None and got[0] == 200 else None


# ---------------------------------------------------------------- source 1: NASA POWER (MERRA-2)

def gs_power_url(lat: int, lon: int, s: date, e: date) -> str:
    return ("https://power.larc.nasa.gov/api/temporal/daily/point?parameters=PRECTOTCORR&community=AG"
            f"&longitude={gs_fmt_e4(lon)}&latitude={gs_fmt_e4(lat)}"
            f"&start={s.strftime('%Y%m%d')}&end={e.strftime('%Y%m%d')}&format=JSON")


def gs_parse_power(data, s: date, e: date):
    """POWER daily point JSON -> (total, max_day, days) in mm x100, or None.
    Refused: any source other than MERRA-2 (near-real-time fill), a fill value, a negative value,
    a missing or extra day, wrong units or a header that does not match the window."""
    try:
        h = data["header"]
        if h["sources"] != ["MERRA2"]:
            return None
        if h["start"] != s.strftime("%Y%m%d") or h["end"] != e.strftime("%Y%m%d"):
            return None
        if data["parameters"]["PRECTOTCORR"]["units"] != "mm/day":
            return None
        fill = gs_dec(h["fill_value"], 2)
        series = data["properties"]["parameter"]["PRECTOTCORR"]
        want = [d.replace("-", "") for d in gs_days(s, e)]
        if not isinstance(series, dict) or sorted(series) != want:
            return None
        total, top = 0, 0
        for k in want:
            v = gs_dec(series[k], 2)
            if v is None or v == fill or v < 0:
                return None
            total += v
            top = max(top, v)
        return total, top, len(want)
    except (KeyError, TypeError, IndexError, AttributeError):
        return None


# ---------------------------------------------------------------- source 2: ECMWF ERA5 (Open-Meteo archive)

def gs_era5_url(lat: int, lon: int, s: date, e: date) -> str:
    return (f"https://archive-api.open-meteo.com/v1/archive?latitude={gs_fmt_e4(lat)}&longitude={gs_fmt_e4(lon)}"
            f"&start_date={s.isoformat()}&end_date={e.isoformat()}&daily=precipitation_sum&models=era5&timezone=GMT")


def gs_parse_era5(data, s: date, e: date):
    """Open-Meteo archive JSON (models=era5) -> (total, max_day, days, [cell_lat_e4, cell_lon_e4])
    in mm x100, or None. A null day (not in the archive yet) or any mismatch is refused."""
    try:
        if data.get("error") or str(data["utc_offset_seconds"]) != "0":
            return None
        if data["daily_units"]["precipitation_sum"] != "mm":
            return None
        days, vals = data["daily"]["time"], data["daily"]["precipitation_sum"]
        want = gs_days(s, e)
        if days != want or not isinstance(vals, list) or len(vals) != len(want):
            return None
        total, top = 0, 0
        for x in vals:
            v = gs_dec(x, 2)
            if v is None or v < 0:
                return None
            total += v
            top = max(top, v)
        cell = [gs_dec(data["latitude"], 4), gs_dec(data["longitude"], 4)]
        if None in cell:
            return None
        return total, top, len(want), cell
    except (KeyError, TypeError, IndexError, AttributeError):
        return None


# ---------------------------------------------------------------- rainfall: both sources

def gs_read_rain(lat: int, lon: int, s: date, e: date) -> dict:
    """Non-deterministic: one validator's own reading, already canonical. Both sources must answer
    in full; which one failed is not reported, so validators that failed differently still agree on {}."""
    p = gs_parse_power(gs_fetch_json(gs_power_url(lat, lon, s, e)), s, e)
    if p is None:
        return {}
    r = gs_parse_era5(gs_fetch_json(gs_era5_url(lat, lon, s, e)), s, e)
    if r is None:
        return {}
    return {"lat_e4": lat, "lon_e4": lon, "start": s.isoformat(), "end": e.isoformat(), "days": p[2],
            "power_mm_x100": p[0], "power_max_day_mm_x100": p[1],
            "era5_mm_x100": r[0], "era5_max_day_mm_x100": r[1], "era5_cell_e4": r[3],
            "index_mm_x100": (p[0] + r[0]) // 2, "spread_bps": gs_spread_bps(p[0], r[0])}


def rain_season(lat_e4, lon_e4, start, end) -> dict:
    """Consensus rainfall total for [start, end] (inclusive, UTC dates, at most 366 days) at one point.

    Returns {"lat_e4", "lon_e4", "start", "end", "days",
             "power_mm_x100", "power_max_day_mm_x100",          NASA POWER (MERRA-2) at the point
             "era5_mm_x100", "era5_max_day_mm_x100", "era5_cell_e4",   ERA5, nearest 0.25 deg cell
             "index_mm_x100",                                   floor of the mean of the two totals
             "spread_bps"}                                      |a-b| / max(a,b) in basis points
    or {} when either source is unreachable, incomplete, not final, or malformed."""
    lat, lon = gs_latlon(lat_e4, lon_e4)
    s, e = gs_window(start, end)

    def read() -> dict:
        return gs_read_rain(lat, lon, s, e)

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return gl.vm.run_nondet_unsafe(read, validator_fn)


def rain_outcome(reading: dict, peril: str, threshold_mm_x100: int, max_spread_bps: int) -> str:
    """Pure, deterministic trigger rule over a rain_season reading.

    drought: a source "triggers" when its total is BELOW the threshold.
    flood:   a source "triggers" when its total is AT OR ABOVE the threshold.
      both sources trigger                 -> "yes"
      neither source triggers              -> "no"
      they straddle the threshold          -> decided by index_mm_x100 (the mean) when the sources are
                                              within max_spread_bps of each other, else "unknown"
      empty reading                        -> "unknown"
    """
    if not reading:
        return "unknown"
    if peril not in GS_PERILS:
        gs_fail("peril must be drought or flood")

    def hit(v: int) -> bool:
        return v < threshold_mm_x100 if peril == "drought" else v >= threshold_mm_x100
    a, b = hit(reading["power_mm_x100"]), hit(reading["era5_mm_x100"])
    if a and b:
        return "yes"
    if not a and not b:
        return "no"
    if reading["spread_bps"] > max_spread_bps:
        return "unknown"
    return "yes" if hit(reading["index_mm_x100"]) else "no"


# ---------------------------------------------------------------- satellite vegetation: MODIS NDVI

def gs_modis_day(d: date) -> str:
    return f"A{d.year}{d.timetuple().tm_yday:03d}"


def gs_modis_url(lat: int, lon: int, s: date, e: date, band: str) -> str:
    return (f"https://modis.ornl.gov/rst/api/v1/MOD13Q1/subset?latitude={gs_fmt_e4(lat)}&longitude={gs_fmt_e4(lon)}"
            f"&startDate={gs_modis_day(s)}&endDate={gs_modis_day(e)}&kmAboveBelow=1&kmLeftRight=1&band={band}")


def gs_parse_modis(data, band: str, s: date, e: date):
    """ORNL DAAC subset JSON -> {calendar_date: (proc_date, [pixel values as text])}, or None."""
    try:
        if data["band"] != band:
            return None
        n = int(str(data["nrows"])) * int(str(data["ncols"]))
        out = {}
        for c in data["subset"]:
            day = c["calendar_date"]
            if c["band"] != band or not GS_DAY_RE.fullmatch(day) or day in out:
                return None
            if not (s.isoformat() <= day <= e.isoformat()):
                continue
            px = [str(v) for v in c["data"]]
            if len(px) != n or n == 0:
                return None
            out[day] = (str(c["proc_date"]), px)
        return out
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def gs_ndvi_combine(ndvi: dict, rel: dict):
    """Per composite: lower median NDVI (x1e4) of the pixels flagged good or marginal.
    -> [[calendar_date, median_e4 or None, good_pixels, pixels, proc_date], ...] or None."""
    if sorted(ndvi) != sorted(rel) or not ndvi:
        return None
    rows = []
    for day in sorted(ndvi):
        (proc, px), (_, fl) = ndvi[day], rel[day]
        if len(px) != len(fl):
            return None
        good = []
        for v, f in zip(px, fl):
            iv = gs_dec(v, 0)
            if iv is None or not (-2000 <= iv <= 10000 or iv == GS_NDVI_FILL):
                return None
            if f in GS_GOOD_PIXELS and iv != GS_NDVI_FILL:
                good.append(iv)
        good.sort()
        rows.append([day, good[(len(good) - 1) // 2] if good else None, len(good), len(px), proc])
    return rows


def gs_read_ndvi(lat: int, lon: int, s: date, e: date) -> dict:
    bn, br = "250m_16_days_NDVI", "250m_16_days_pixel_reliability"
    n = gs_parse_modis(gs_fetch_json(gs_modis_url(lat, lon, s, e, bn)), bn, s, e)
    if n is None:
        return {}
    r = gs_parse_modis(gs_fetch_json(gs_modis_url(lat, lon, s, e, br)), br, s, e)
    rows = gs_ndvi_combine(n, r) if r is not None else None
    if rows is None:
        return {}
    meds = [x[1] for x in rows if x[1] is not None]
    return {"lat_e4": lat, "lon_e4": lon, "start": s.isoformat(), "end": e.isoformat(), "product": "MOD13Q1",
            "composites": rows, "mean_ndvi_e4": (sum(meds) // len(meds)) if meds else None}


def ndvi_season(lat_e4, lon_e4, start, end) -> dict:
    """Consensus MODIS Terra NDVI (MOD13Q1, 250 m, 16-day composites) around a point: the ~3 x 3 km
    box the ORNL DAAC serves for kmAboveBelow=1, kmLeftRight=1. For each composite in [start, end]
    the lower median of the good or marginal pixels, x1e4. `proc_date` (NASA's processing date) is
    part of the result, so a reprocessed composite shows up as a disagreement, never as a silent change.
    Returns {"lat_e4", "lon_e4", "start", "end", "product", "composites", "mean_ndvi_e4"} or {}."""
    lat, lon = gs_latlon(lat_e4, lon_e4)
    s, e = gs_window(start, end, GS_MAX_NDVI_DAYS, GS_FIRST_NDVI_DAY)

    def read() -> dict:
        return gs_read_ndvi(lat, lon, s, e)

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return gl.vm.run_nondet_unsafe(read, validator_fn)


# ---------------------------------------------------------------- ground truth: NOAA GHCN-Daily

def gs_ghcn_url(station: str, s: date, e: date) -> str:
    return ("https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries"
            f"&stations={station}&startDate={s.isoformat()}&endDate={e.isoformat()}"
            "&dataTypes=PRCP&format=json&units=metric")


def gs_parse_ghcn(data, station: str, s: date, e: date):
    """NCEI daily-summaries JSON -> (total mm x10, days reported, max day mm x10), or None.
    Days the station did not report are simply absent; the count is part of the result."""
    if not isinstance(data, list):
        return None
    seen, total, top = set(), 0, 0
    for row in data:
        if not isinstance(row, dict) or row.get("STATION") != station:
            return None
        day, v = row.get("DATE"), gs_dec(row.get("PRCP"), 1)
        if not isinstance(day, str) or not GS_DAY_RE.fullmatch(day) or day in seen or v is None or v < 0:
            return None
        if not (s.isoformat() <= day <= e.isoformat()):
            return None
        seen.add(day)
        total += v
        top = max(top, v)
    return total, len(seen), top


def station_rain(station, start, end) -> dict:
    """Consensus rain-gauge total from one GHCN-Daily station (NOAA NCEI, key-free).
    Returns {"station", "start", "end", "days", "days_reported", "total_mm_x10", "max_day_mm_x10"}
    or {} (NCEI unreachable, unknown station, or no reports in the window)."""
    st = str(station or "").strip().upper()
    if not GS_STATION_RE.fullmatch(st):
        gs_fail("station must be an 11-character GHCN-Daily id such as USW00093822")
    s, e = gs_window(start, end)

    def read() -> dict:
        g = gs_parse_ghcn(gs_fetch_json(gs_ghcn_url(st, s, e)), st, s, e)
        if g is None or g[1] == 0:
            return {}
        return {"station": st, "start": s.isoformat(), "end": e.isoformat(), "days": (e - s).days + 1,
                "days_reported": g[1], "total_mm_x10": g[0], "max_day_mm_x10": g[2]}

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    return gl.vm.run_nondet_unsafe(read, validator_fn)
# ======================= glsat v1 - end =======================
