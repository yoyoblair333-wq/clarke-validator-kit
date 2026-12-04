# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ParametricCropInsurance - example contract built on glsat
=========================================================

Index insurance that pays out on rainfall, with no claim form and no loss adjuster: the payout
is decided by what two independent Earth-observation datasets recorded at the insured point.

    create_policy(insured, "drought", lat_e4, lon_e4, start, end, threshold_mm_x100,
                  max_spread_bps, premium, sale_ends, void_after)   payable: the insurer locks the cover
    pay_premium(policy_id)      payable: the insured pays exactly the premium before sale_ends
    settle(policy_id)           anyone, once the season's data is final (120 days after `end`):
                                  drought: rain below the threshold  -> cover to the insured
                                  flood:   rain at/above threshold   -> cover to the insured
                                  otherwise                          -> cover and premium to the insurer
                                  sources disagree at the threshold  -> reverts, nothing moves
    cancel(policy_id)           the insurer takes the cover back while no premium is paid
    void(policy_id)             after void_after, if the policy could never be settled:
                                the premium goes back to the insured and the cover to the insurer
    policy(policy_id)           the stored policy, with the reading and outcome once settled

Readings other contracts can reuse (each stored once, then served from storage):

    record_rain(lat_e4, lon_e4, start, end)        NASA POWER + ERA5 season rainfall
    record_ndvi(lat_e4, lon_e4, start, end)        MODIS NDVI (satellite vegetation greenness)
    record_station(station, start, end)            NOAA GHCN-Daily rain-gauge total
    reading(key)                                   a stored reading, {} if none

Amounts are integers: rain in mm x100, coordinates in degrees x10000, GEN in its smallest unit.
GEN is paid out with external transfer messages through a gl.evm.contract_interface, as the
GenLayer value-transfer docs prescribe for accounts.
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import date, datetime, timedelta, timezone

# @@GLSAT@@

UNKNOWN = "the data sources did not give validators an agreed, complete and final answer; nothing changed, try again later"


def _time(raw) -> datetime:
    s = str(raw)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _when(raw, name: str) -> datetime:
    try:
        return _time(raw)
    except Exception:
        gs_fail(f"{name} must be an ISO-8601 time such as 2027-01-31T00:00:00Z")


def _amount(v, name: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not (0 <= v < 2 ** 256):
        gs_fail(f"{name} must be a non-negative integer amount of GEN in its smallest unit")
    return v


@gl.evm.contract_interface
class _Account:
    """An account on the GenLayer chain (the insurer or the insured). Sending GEN to it is an
    external message, per the GenLayer value-transfer docs."""
    class View:
        pass

    class Write:
        pass


class ParametricCropInsurance(gl.Contract):
    policies: TreeMap[str, str]        # policy id -> json policy
    readings: TreeMap[str, str]        # "rain|lat|lon|start|end" etc. -> json reading
    next_id: u256

    def __init__(self):
        self.next_id = u256(1)

    # ------------------------------------------------------------ helpers

    def _now(self) -> datetime:
        return _time(gl.message_raw["datetime"])

    def _load(self, policy_id: int) -> dict:
        k = str(int(policy_id))
        if k not in self.policies:
            gs_fail("no such policy")
        return json.loads(self.policies[k])

    def _save(self, policy_id: int, p: dict) -> None:
        self.policies[str(int(policy_id))] = json.dumps(p, sort_keys=True)

    def _pay(self, to: str, amount: int) -> None:
        if amount > 0:
            _Account(Address(to)).emit_transfer(value=u256(amount))

    def _stored(self, key: str, read) -> dict:
        if key in self.readings:
            return json.loads(self.readings[key])
        r = read()
        if not r:
            gs_fail(UNKNOWN)
        self.readings[key] = json.dumps(r, sort_keys=True)
        return r

    def _rain(self, lat: int, lon: int, start: str, end: str) -> dict:
        return self._stored(f"rain|{lat}|{lon}|{start}|{end}", lambda: rain_season(lat, lon, start, end))

    # ------------------------------------------------------------ insurance

    @gl.public.write.payable
    def create_policy(self, insured: str, peril: str, lat_e4: int, lon_e4: int, start: str, end: str,
                      threshold_mm_x100: int, max_spread_bps: int, premium: int,
                      sale_ends: str, void_after: str) -> int:
        lat, lon = gs_latlon(lat_e4, lon_e4)
        s, e = gs_window(start, end, settled=False)
        pr = str(peril or "").strip().lower()
        if pr not in GS_PERILS:
            gs_fail("peril must be drought or flood")
        if isinstance(threshold_mm_x100, bool) or not isinstance(threshold_mm_x100, int) or not (0 < threshold_mm_x100 <= 10_000_000):
            gs_fail("threshold_mm_x100 must be a positive integer (rain in mm x100, e.g. 11000 for 110 mm)")
        if isinstance(max_spread_bps, bool) or not isinstance(max_spread_bps, int) or not (0 <= max_spread_bps <= 10_000):
            gs_fail("max_spread_bps must be 0-10000")
        cover = int(gl.message.value)
        if cover <= 0:
            gs_fail("send the cover (the payout) with this call")
        prem = _amount(premium, "premium")
        se, va = _when(sale_ends, "sale_ends"), _when(void_after, "void_after")
        if va <= se:
            gs_fail("void_after must be later than sale_ends")
        try:
            who = Address(str(insured or "").strip()).as_hex.lower()
        except Exception:
            gs_fail("insured must be a 0x address")
        pid = int(self.next_id)
        self.next_id = u256(pid + 1)
        self._save(pid, {
            "insurer": gl.message.sender_address.as_hex.lower(), "insured": who, "peril": pr,
            "lat_e4": lat, "lon_e4": lon, "start": s.isoformat(), "end": e.isoformat(),
            "threshold_mm_x100": threshold_mm_x100, "max_spread_bps": max_spread_bps,
            "cover": cover, "premium": prem, "sale_ends": _iso(se), "void_after": _iso(va),
            "settles_from": gs_settles_on(e).isoformat(), "state": "offered"})
        return pid

    @gl.public.write.payable
    def pay_premium(self, policy_id: int) -> dict:
        p = self._load(policy_id)
        if p["state"] != "offered":
            gs_fail("policy is " + p["state"])
        if gl.message.sender_address.as_hex.lower() != p["insured"]:
            gs_fail("only the insured can pay the premium")
        if self._now() > _time(p["sale_ends"]):
            gs_fail("the policy was on sale until " + p["sale_ends"])
        if int(gl.message.value) != p["premium"]:
            gs_fail(f"send exactly the premium: {p['premium']}")
        p["state"] = "active"
        self._save(policy_id, p)
        return p

    @gl.public.write
    def cancel(self, policy_id: int) -> dict:
        p = self._load(policy_id)
        if p["state"] != "offered":
            gs_fail("policy is " + p["state"])
        if gl.message.sender_address.as_hex.lower() != p["insurer"]:
            gs_fail("only the insurer can cancel")
        p["state"] = "cancelled"
        self._save(policy_id, p)
        self._pay(p["insurer"], p["cover"])
        return p

    @gl.public.write
    def settle(self, policy_id: int) -> dict:
        p = self._load(policy_id)
        if p["state"] != "active":
            gs_fail("policy is " + p["state"])
        if gs_tx_day() < date.fromisoformat(p["settles_from"]):
            gs_fail(f"the season's data is final from {p['settles_from']}; settle then")
        r = self._rain(p["lat_e4"], p["lon_e4"], p["start"], p["end"])
        out = rain_outcome(r, p["peril"], p["threshold_mm_x100"], p["max_spread_bps"])
        if out == "unknown":
            gs_fail(f"the two sources disagree at the threshold (NASA POWER {r['power_mm_x100']}, ERA5 "
                    f"{r['era5_mm_x100']} mm x100, {r['spread_bps']} bps apart, limit {p['max_spread_bps']}); "
                    f"nothing changed. If it is never settled, void() returns the premium after {p['void_after']}")
        p["reading"] = {k: r[k] for k in ("power_mm_x100", "era5_mm_x100", "index_mm_x100", "spread_bps", "days")}
        p["outcome"] = out
        if out == "yes":
            p["state"] = "paid"
            self._save(policy_id, p)
            self._pay(p["insured"], p["cover"])
            self._pay(p["insurer"], p["premium"])
        else:
            p["state"] = "no_claim"
            self._save(policy_id, p)
            self._pay(p["insurer"], p["cover"] + p["premium"])
        return p

    @gl.public.write
    def void(self, policy_id: int) -> dict:
        p = self._load(policy_id)
        if p["state"] != "active":
            gs_fail("policy is " + p["state"])
        if self._now() < _time(p["void_after"]):
            gs_fail("a policy can be voided after " + p["void_after"])
        p["state"] = "void"
        self._save(policy_id, p)
        self._pay(p["insured"], p["premium"])
        self._pay(p["insurer"], p["cover"])
        return p

    @gl.public.view
    def policy(self, policy_id: int) -> dict:
        k = str(int(policy_id))
        return json.loads(self.policies[k]) if k in self.policies else {}

    @gl.public.view
    def policy_count(self) -> int:
        return int(self.next_id) - 1

    # ------------------------------------------------------------ readings

    @gl.public.write
    def record_rain(self, lat_e4: int, lon_e4: int, start: str, end: str) -> dict:
        lat, lon = gs_latlon(lat_e4, lon_e4)
        s, e = gs_window(start, end)
        return self._rain(lat, lon, s.isoformat(), e.isoformat())

    @gl.public.write
    def record_ndvi(self, lat_e4: int, lon_e4: int, start: str, end: str) -> dict:
        lat, lon = gs_latlon(lat_e4, lon_e4)
        s, e = gs_window(start, end, GS_MAX_NDVI_DAYS, GS_FIRST_NDVI_DAY)
        return self._stored(f"ndvi|{lat}|{lon}|{s.isoformat()}|{e.isoformat()}",
                            lambda: ndvi_season(lat, lon, s.isoformat(), e.isoformat()))

    @gl.public.write
    def record_station(self, station: str, start: str, end: str) -> dict:
        st = str(station or "").strip().upper()
        s, e = gs_window(start, end)
        return self._stored(f"station|{st}|{s.isoformat()}|{e.isoformat()}",
                            lambda: station_rain(st, s.isoformat(), e.isoformat()))

    @gl.public.view
    def reading(self, key: str) -> dict:
        return json.loads(self.readings[key]) if key in self.readings else {}
