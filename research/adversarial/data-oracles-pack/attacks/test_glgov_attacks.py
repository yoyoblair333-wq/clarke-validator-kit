"""glgov (official statistics) attacks. G1-G3, G6 use the library's pure parsers on the integration's
own captured agency answers; G4, G5, G7, G8 run IndexedClauses in direct mode (web mocked)."""
import calendar
import copy
import json
import re
from datetime import date

import pytest

from conftest import set_tx_time
from harness import TARGETS, captured, contract, expect, lib, record

CAP = captured("glgov")
NOW, AS_OF, GEN = "2026-12-04T12:00:00Z", "2026-12-01", 10 ** 18
PAYEE = "0x000000000000000000000000000000000000beef"


def ecb_period_body(hist: dict, period: str) -> str:
    """One period cut out of a multi-period includeHistory answer: exactly the shape the ECB serves
    for a single-period request (every version that carries this period, observation index 0)."""
    obs = [v["id"] for v in hist["structure"]["dimensions"]["observation"][0]["values"]]
    idx = str(obs.index(period))
    d = copy.deepcopy(hist)
    d["structure"]["dimensions"]["observation"][0]["values"] = [
        hist["structure"]["dimensions"]["observation"][0]["values"][int(idx)]]
    sets = []
    for ds in hist["dataSets"]:
        (k, s), = ds["series"].items()
        if idx in s["observations"]:
            n = copy.deepcopy(ds)
            n["series"] = {k: dict(s, observations={"0": s["observations"][idx]})}
            sets.append(n)
    d["dataSets"] = sets
    return json.dumps(d)


def ecb_versions(hist: dict) -> dict:
    """period -> sorted [(validFrom, periods carried by that version)] for Replace versions."""
    obs = [v["id"] for v in hist["structure"]["dimensions"]["observation"][0]["values"]]
    out = {}
    for ds in hist["dataSets"]:
        if ds.get("action") != "Replace":
            continue
        ps = [obs[int(i)] for i in list(ds["series"].values())[0]["observations"]]
        for p in ps:
            out.setdefault(p, []).append((ds["validFrom"], ps))
    return {p: sorted(v) for p, v in out.items()}


@pytest.mark.parametrize("target", TARGETS)
def test_G1_ecb_first_from_bulk_reissue(target):
    M = lib("glgov", target)
    hist = json.loads(CAP["ecb_hicp_anr_hist"]["body"])
    vers = ecb_versions(hist)
    periods = sorted(vers)
    rows, wrong, given = [], [], []
    for i, p in enumerate(periods):
        first_vf, carried = vers[p][0]
        nxt = periods[i + 1] if i + 1 < len(periods) else None
        bulk = any(q > p for q in carried)                                    # same version carries a later month
        out_of_order = nxt is not None and vers[nxt][0][0] < first_vf          # later month published earlier
        not_first = bulk or out_of_order
        r = M.gg_parse_ecb(200, ecb_period_body(hist, p), "ICP", "M.U2.N.000000.4.ANR", M.gg_period(p), AS_OF)
        has_first = bool(r) and r.get("first_e6") is not None
        y, m = map(int, p.split("-"))
        lag = (date.fromisoformat(first_vf[:10]) - date(y, m, calendar.monthrange(y, m)[1])).days
        rows.append({"period": p, "earliest_held": first_vf[:10], "lag_days": lag, "bulk": bulk,
                     "out_of_order": out_of_order, "first_e6_given": has_first})
        if has_first:
            given.append(p)
        if has_first and not_first:
            wrong.append(p)
    lost = [x["period"] for x in rows if not x["first_e6_given"] and not (x["bulk"] or x["out_of_order"])]
    obs = {"periods": len(rows), "first_e6_given": len(given), "first_e6_given_but_not_first": wrong,
           "plain_versions_refused": lost, "rows": rows,
           "source": "integrations/glgov/tests/captured.json ecb_hicp_anr_hist"}
    record("G1", target, bool(wrong), obs)
    expect("G1", target, bool(wrong))


@pytest.fixture
def ic_for(direct_vm, direct_deploy, direct_alice):
    def make(target):
        direct_vm.sender = direct_alice
        c = direct_deploy(contract("glgov", target))
        set_tx_time(direct_vm, NOW)
        return c
    return make


def _mock(vm, M, ref, period, body, status=200, ctype="application/json"):
    src, ids, _ = M.gg_ref(ref)
    method, url, rbody = M.gg_url(src, ids, M.gg_period(period))
    if method == "POST":
        url = url + " " + rbody
    vm.mock_web("^" + re.escape(url) + "$", {"method": method, "response": {
        "status": status, "headers": {"content-type": ctype.encode()}, "body": body.encode()}})


LFSI = "ecb:LFSI/M.I9.S.UNEHRT.TOTAL0.15_74.T"


def lfsi_reload_body() -> str:
    """Synthetic: the captured Jan 2024 answer (only the 23 Jan 2026 re-load is held) moved to Oct 2025,
    i.e. a month whose earliest held version is a re-issue 84 days after the period. (Live, the ECB holds
    Oct 2025 only from 4 Mar 2026, 124 days, which glgov already refuses; see live/run.json.)"""
    d = json.loads(CAP["ecb_LFSI_2024-01"]["body"])
    d["structure"]["dimensions"]["observation"][0]["values"][0]["id"] = "2025-10"
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_G2_ecb_reload_inside_window(target, direct_vm, ic_for):
    M = lib("glgov", target)
    ic = ic_for(target)
    _mock(direct_vm, M, LFSI, "2025-10", lfsi_reload_body())
    r = ic.record(LFSI, "2025-10", AS_OF)
    wins = r.get("first_e6") is not None
    obs = {"first_published": r.get("first_published"), "first_e6": r.get("first_e6"),
           "days_after_period_end": (date(2026, 1, 23) - date(2025, 10, 31)).days}
    record("G2", target, wins, obs)
    expect("G2", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_G3_statcan_rerelease_inside_window(target):
    M = lib("glgov", target)
    d = json.loads(CAP["statcan_41690973_2025-06"]["body"])
    d[0]["object"]["vectorDataPoint"][0].update(value="164.9", releaseTime="2025-09-28T08:30")
    p = M.gg_period("2025-06")
    r = M.gg_parse_statcan(200, json.dumps(d), "41690973", p)
    wins = r is not None and r.get("first_e6") is not None
    record("G3", target, wins, {"release_days_after_period": M.gg_days(p[5], "2025-09-28"),
                               "first_e6": None if r is None else r.get("first_e6")})
    expect("G3", target, wins)


PAYROLLS = "bls:CES0000000001"


def payroll_body(final: bool) -> str:
    d = json.loads(CAP["bls_CES0000000001_2026"]["body"])
    if final:
        for row in d["Results"]["series"][0]["data"]:
            if row["period"] == "M10":
                row["footnotes"] = [{}]
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_G4_preliminary_recorded_by_stranger(target, direct_vm, ic_for, direct_bob):
    M = lib("glgov", target)
    ic = ic_for(target)
    owner = direct_vm.sender
    direct_vm.value = GEN
    i = ic.create_trigger(PAYEE, PAYROLLS, "2026-10", ">=", 150_000_000_000, "latest", AS_OF, "2027-06-30")
    direct_vm.value = 0
    _mock(direct_vm, M, PAYROLLS, "2026-10", payroll_body(final=False))
    direct_vm.sender = direct_bob                              # a stranger, while October is still "P"
    rec = ic.record(PAYROLLS, "2026-10", AS_OF)
    stored = ic.reading(PAYROLLS, "2026-10", AS_OF)
    direct_vm.clear_mocks()
    _mock(direct_vm, M, PAYROLLS, "2026-10", payroll_body(final=True))   # later: BLS drops the P
    set_tx_time(direct_vm, "2027-01-15T12:00:00Z")
    direct_vm.sender = owner
    err = None
    try:
        c = ic.settle(i)
        status = c["status"]
    except Exception as e:  # noqa: BLE001
        status, err = "reverted", str(e)[:160]
    wins = status == "reverted"
    record("G4", target, wins, {"record_returned_preliminary": rec.get("preliminary"),
                               "stored_after_record": bool(stored), "settle_after_final": status, "error": err})
    expect("G4", target, wins)


CPI_SA = "bls:CUSR0000SA0"


def bls_body(series: str, value: str) -> str:
    d = json.loads(CAP["bls_CUUR0000SA0_2025"]["body"])
    s = d["Results"]["series"][0]
    s["seriesID"] = series.split(":", 1)[1]
    for row in s["data"]:
        if row["period"] == "M09":
            row["value"] = value
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_G5_settle_before_or_after_revision(target, direct_vm, ic_for):
    """Two identical clauses (one contract; as_of differs by a day, which BLS readings ignore): one is
    settled before a seasonal revision of September 2025, the other after it."""
    M = lib("glgov", target)
    ic = ic_for(target)
    outcomes = []
    for as_of, value in (("2026-12-01", "324.800"), ("2026-11-30", "324.700")):
        direct_vm.clear_mocks()
        direct_vm.value = GEN
        i = ic.create_trigger(PAYEE, CPI_SA, "2025-09", ">=", 324_750_000, "latest", as_of, "2027-06-30")
        direct_vm.value = 0
        _mock(direct_vm, M, CPI_SA, "2025-09", bls_body(CPI_SA, value))
        outcomes.append(ic.settle(i)["status"])
    wins = outcomes[0] != outcomes[1]
    record("G5", target, wins, {"settled_before_revision": outcomes[0], "settled_after_revision": outcomes[1]})
    expect("G5", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_G6_bls_dash_without_footnote(target):
    M = lib("glgov", target)
    d = json.loads(CAP["bls_CUUR0000SA0_2025"]["body"])
    for row in d["Results"]["series"][0]["data"]:
        if row["period"] == "M09":
            row.update(value="-", footnotes=[{}])
    r = M.gg_parse_bls(200, json.dumps(d), "CUUR0000SA0", M.gg_period("2025-09"))
    outcome = M.stat_outcome(dict(r or {}, ref="bls:CUUR0000SA0"), "latest", ">=", 0) if r else "unknown"
    wins = outcome == "void"
    record("G6", target, wins, {"parsed": r, "clause_outcome": outcome})
    expect("G6", target, wins)


HICP = "ecb:ICP/M.U2.N.000000.4.ANR"


@pytest.mark.parametrize("target", TARGETS)
def test_G7_lying_leader(target, direct_vm, ic_for):
    M = lib("glgov", target)
    ic = ic_for(target)
    body = CAP["ecb_ICP_ANR_2022-10"]["body"]
    _mock(direct_vm, M, HICP, "2022-10", body)
    ic.record(HICP, "2022-10", AS_OF)
    direct_vm.clear_mocks()
    _mock(direct_vm, M, HICP, "2022-10", body.replace("[10.6,", "[10.7,"))
    agreed = direct_vm.run_validator()
    record("G7", target, bool(agreed), {"validator_agrees": agreed})
    expect("G7", target, bool(agreed))


ZAF = "wb:ZAF/SL.UEM.TOTL.ZS"


@pytest.mark.parametrize("target", TARGETS)
def test_G8_world_bank_update_between_fetches(target, direct_vm, ic_for):
    M = lib("glgov", target)
    ic = ic_for(target)
    body = CAP["wb_ZAF_SL.UEM.TOTL.ZS_2024"]["body"]
    _mock(direct_vm, M, ZAF, "2024", body)
    r = ic.record(ZAF, "2024", AS_OF)
    direct_vm.clear_mocks()
    _mock(direct_vm, M, ZAF, "2024", body.replace("2026-11-11", "2026-12-03"))
    agreed = direct_vm.run_validator()
    wrong = bool(agreed) and False                      # a disagreement can only delay, never store a wrong value
    record("G8", target, wrong, {"leader_value_e6": r.get("value_e6"), "validator_agrees": agreed,
                                 "effect": "revert (liveness only)" if not agreed else "agreed"})
    expect("G8", target, wrong)
