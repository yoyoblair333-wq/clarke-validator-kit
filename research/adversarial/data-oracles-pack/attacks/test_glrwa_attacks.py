"""glrwa (reserve attestations) attacks. ReserveCovenant in direct mode with the issuers' real payloads
(the integration's own captured fixtures), edited per attack; R7/R8 use the pure library."""
import copy
import json
import re
import types

import pytest

from conftest import set_tx_time
from harness import TARGETS, contract, expect, fixture_gz, lib, record

NOW = "2026-12-04T12:00:00Z"
TETHER = fixture_gz("glrwa", "tether_pagedata.json")
USTB = fixture_gz("glrwa", "ustb_nav_2026-11.json")
USYC = fixture_gz("glrwa", "hashnote_usyc_rounds.json")
TUSD = fixture_gz("glrwa", "tusd_live_1.json")
M0 = lib("glrwa", "original")
URL = {k: v["url"] for k, v in M0.RW_SOURCES.items()}


def mock_src(vm, source, body, status=200, ctype="application/json"):
    vm.clear_mocks()
    vm.mock_web("^" + re.escape(URL[source]) + r"(\?.*)?$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": ctype.encode()},
        "body": body if isinstance(body, bytes) else body.encode()}})


@pytest.fixture
def rc_for(direct_vm, direct_deploy, direct_alice):
    def make(target):
        direct_vm.sender = direct_alice
        c = direct_deploy(contract("glrwa", target))
        set_tx_time(direct_vm, NOW)
        return c
    return make


def try_refresh(rc, i):
    try:
        return rc.refresh(i)["state"], None
    except Exception as e:  # noqa: BLE001
        return "reverted", str(e)[:140]


def usyc_short(pct: int) -> str:
    d = json.loads(USYC)
    rounds = [r for r in d["data"] if M0.rw_epoch_day(r["timestamp"]) <= "2026-12-02"]
    r = max(rounds, key=lambda r: int(r["roundId"]))
    bal = M0.rw_dec(r["balance"], 6) * (100 - pct) // 100
    r["balance"] = "%d.%06d" % (bal // 10 ** 6, bal % 10 ** 6)
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_R1_hashnote_shortfall_after_ok(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("hashnote-usyc", 9990, 30)
    mock_src(direct_vm, "hashnote-usyc", USYC)
    first, _ = try_refresh(rc, i)
    mock_src(direct_vm, "hashnote-usyc", usyc_short(5))
    second, err = try_refresh(rc, i)
    healthy = rc.is_healthy(i)
    record("R1", target, healthy, {"first_refresh": first, "refresh_after_5pct_shortfall": second,
                                   "error": err, "status": rc.status(i), "is_healthy": healthy})
    expect("R1", target, healthy)


def ustb_short(pct: int) -> str:
    d = json.loads(USTB)
    row = max(d, key=lambda e: M0.rw_mdy(e["net_asset_value_date"]))
    aum = M0.rw_dec(row["assets_under_management"], 6) * (100 - pct) // 100
    row["assets_under_management"] = "%d.%06d" % (aum // 10 ** 6, aum % 10 ** 6)
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_R2_superstate_shortfall_after_ok(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("superstate-ustb", 9990, 30)
    mock_src(direct_vm, "superstate-ustb", USTB)
    first, _ = try_refresh(rc, i)
    mock_src(direct_vm, "superstate-ustb", ustb_short(3))
    second, err = try_refresh(rc, i)
    healthy = rc.is_healthy(i)
    record("R2", target, healthy, {"first_refresh": first, "refresh_after_3pct_shortfall": second,
                                   "error": err, "status": rc.status(i), "is_healthy": healthy})
    expect("R2", target, healthy)


def tether_half_update() -> str:
    d = json.loads(TETHER)
    data = d["result"]["data"]
    for n in data["pageText"]["nodes"]:
        if n["name"] == "ReportDate":
            assert "30 September 2026" in n["content"]["raw"]
            n["content"]["raw"] = n["content"]["raw"].replace("30 September 2026", "31 December 2026")
    new = copy.deepcopy(data["reports"]["nodes"][0])
    new["reportDate"] = "December 31, 2026"
    new["reportFile"]["file"]["url"] = new["reportFile"]["file"]["url"].replace("30-09-2026", "31-12-2026")
    data["reports"]["nodes"].insert(0, new)
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_R3_tether_half_update(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("tether-usdt", 10000, 120)
    mock_src(direct_vm, "tether-usdt", TETHER)
    first, _ = try_refresh(rc, i)
    d1 = rc.covenant(i).get("report_date")
    set_tx_time(direct_vm, "2027-02-10T12:00:00Z")
    mock_src(direct_vm, "tether-usdt", tether_half_update())
    second, err = try_refresh(rc, i)
    c = rc.covenant(i)
    wins = c.get("report_date") == "2026-12-31"
    record("R3", target, wins, {"first_refresh": first, "first_report_date": d1, "second_refresh": second,
                                "error": err, "report_date_now": c.get("report_date"),
                                "reserves_micro_now": c.get("evidence", {}).get("reserves_micro")})
    expect("R3", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_R4_tether_mid_edit(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("tether-usdt", 10000, 120)
    d = json.loads(TETHER)
    top = [n for n in d["result"]["data"]["enBreakdown"]["nodes"] if not n.get("contentfulparent")][0]
    top["value"] = int(top["value"]) - 1_000_000_000            # one category edited, total not yet
    mock_src(direct_vm, "tether-usdt", json.dumps(d))
    state, err = try_refresh(rc, i)
    wins = state not in ("reverted",)
    record("R4", target, wins, {"refresh": state, "error": err, "status": rc.status(i)})
    expect("R4", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_R5_trueusd_shortfall(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("trueusd-tusd", 10000, 30)
    d = json.loads(TUSD)
    d["totalTrust"] = 480000000.00
    d["updatedAt"] = "2026-12-03T18:37:35.550Z"
    mock_src(direct_vm, "trueusd-tusd", json.dumps(d))
    state, err = try_refresh(rc, i)
    wins = state != "under_collateralised"
    record("R5", target, wins, {"refresh": state, "coverage_bps": rc.covenant(i).get("coverage_bps"), "error": err})
    expect("R5", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_R6_trueusd_frozen(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("trueusd-tusd", 10000, 30)
    d = json.loads(TUSD)
    d["updatedAt"] = "2026-10-25T18:37:35.550Z"
    mock_src(direct_vm, "trueusd-tusd", json.dumps(d))
    state, err = try_refresh(rc, i)
    wins = state == "ok"
    record("R6", target, wins, {"refresh": state, "age_days": rc.covenant(i).get("age_days"), "error": err})
    expect("R6", target, wins)


def in_millions(v) -> str:
    v = int(v)
    return "%d.%06d" % (v // 10 ** 6, v % 10 ** 6)


@pytest.mark.parametrize("target", TARGETS)
def test_R7_tether_in_millions(target):
    M = lib("glrwa", target)
    d = json.loads(TETHER)
    data = d["result"]["data"]
    for n in data["pageText"]["nodes"]:
        if n["name"] in ("ReportAssets", "ReportLiabilities", "ReportEquity"):
            raw = json.loads(n["content"]["raw"])
            t = raw["content"][0]["content"][0]
            t["value"] = in_millions(t["value"])
            n["content"]["raw"] = json.dumps(raw)
    for n in data["enBreakdown"]["nodes"]:
        n["value"] = in_millions(n["value"])
    base = M.rw_parse_tether(M.rw_json(TETHER))
    f = M.rw_parse_tether(M.rw_json(json.dumps(d)))
    wins = bool(f) and f["coverage_bps"] == base["coverage_bps"] and base["reserves_micro"] == f["reserves_micro"] * 10 ** 6
    record("R7", target, wins, {"accepted": bool(f), "reserves_micro_units": base["reserves_micro"],
                                "reserves_micro_millions": f and f["reserves_micro"],
                                "coverage_bps_both": f and f["coverage_bps"]})
    expect("R7", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_R8_oversized_and_nested(target):
    M = lib("glrwa", target)
    bodies = {"over_2MB": b'{"pad":"' + b"x" * 2_000_100 + b'"}', "nested_100k": b"[" * 100_000 + b"]" * 100_000}
    out = {}
    for name, body in bodies.items():
        M.gl.nondet = types.SimpleNamespace(web=types.SimpleNamespace(
            get=lambda url, headers=None, b=body: types.SimpleNamespace(status=200, body=b)))
        out[name] = {s: M.rw_read(s, "2026-12-02", True) for s in ("tether-usdt", "hashnote-usyc", "trueusd-tusd")}
    wins = any(v for r in out.values() for v in r.values())
    record("R8", target, wins, {k: {s: (v or "unknown") for s, v in r.items()} for k, r in out.items()})
    expect("R8", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_R9_bot_wall_after_ok(target, direct_vm, rc_for):
    rc = rc_for(target)
    i = rc.watch("hashnote-usyc", 9990, 30)
    mock_src(direct_vm, "hashnote-usyc", USYC)
    first, _ = try_refresh(rc, i)
    set_tx_time(direct_vm, "2027-06-22T12:00:00Z")            # 200 days later, behind a bot wall
    mock_src(direct_vm, "hashnote-usyc", "<html>Just a moment...</html>", status=403, ctype="text/html")
    second, _ = try_refresh(rc, i)
    healthy = rc.is_healthy(i)
    within = rc.is_healthy_within(i, "2027-06-22", 7)
    record("R9", target, healthy, {"first_refresh": first, "refresh_200_days_later": second,
                                   "is_healthy": healthy, "is_healthy_within_7d": within})
    expect("R9", target, healthy)
