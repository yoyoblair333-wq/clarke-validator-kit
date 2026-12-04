"""glsports (sports results) attacks. FanPool in direct mode on the integration's own captured answers
(2024 Belgian GP, 2022 World Cup final), edited per attack; S6 uses the pure parsers."""
import gzip
import json
import re
import types

import pytest

from conftest import set_tx_time
from harness import KIT, TARGETS, contract, expect, lib, record

CAPDIR = KIT / "integrations" / "glsports" / "tests"
ANS = json.load(open(CAPDIR / "captured.json"))["answers"]
M0 = lib("glsports", "original")
F1 = "f1|2024|14|9574"
WC = "soccer|fifa.world|633850|1666948|2022-12-18"
GEN = 10 ** 18
BENEFICIARY = "0x000000000000000000000000000000000000beef"


def body(name):
    e = ANS[name]
    if "body_file" in e:
        return gzip.decompress((CAPDIR / e["body_file"]).read_bytes()).decode()
    return e["body"]


def pre_dsq():
    """The Belgian GP as both sources showed it before the stewards' decision: Russell (63) first."""
    j = json.loads(body("jolpica_2024_14"))
    res = j["MRData"]["RaceTable"]["Races"][0]["Results"]
    for x in res:
        if x["number"] == "63":
            x.update(position="1", positionText="1", status="Finished")
        elif int(x["position"]) < 20:
            p = str(int(x["position"]) + 1)
            x.update(position=p, positionText=p)
    o = json.loads(body("openf1_result_9574"))
    for x in o:
        if x["driver_number"] == 63:
            x.update(dsq=False, position=1)
        elif x["position"] is not None:
            x["position"] += 1
    return json.dumps(j), json.dumps(o), body("openf1_session_9574")


def web(vm, spec, texts):
    vm.clear_mocks()
    for u, t in zip(M0.sp_urls(spec), texts):
        vm.mock_web("^" + re.escape(u) + "$", {"method": "GET", "response": {
            "status": 200, "headers": {"content-type": b"application/json"}, "body": t.encode()}})


@pytest.fixture
def fp_for(direct_vm, direct_deploy, direct_alice):
    def make(target):
        direct_vm.sender = direct_alice
        c = direct_deploy(contract("glsports", target))

        def hook(vm, request):
            if "EthSend" in request:
                hook.sent.append((request["EthSend"]["address"].as_hex.lower(), request["EthSend"]["value"]))
                return {"ok": None}
            return None
        hook.sent = []
        direct_vm._gl_call_hook = hook
        c.sent = hook.sent
        return c
    return make


@pytest.mark.parametrize("target", TARGETS)
def test_S1_record_result_with_made_up_start(target, direct_vm, fp_for):
    fp = fp_for(target)
    set_tx_time(direct_vm, "2024-07-28T16:00:00Z")            # 3 h after the race, before the DSQ
    web(direct_vm, F1, pre_dsq())
    try:
        r = fp.record_result(F1, "2000-01-01T00:00:00Z")
        err = None
    except Exception as e:  # noqa: BLE001
        r, err = {}, str(e)[:140]
    cached = fp.result(F1)
    wins = cached.get("winner") == "63"
    record("S1", target, wins, {"returned_winner": r.get("winner"), "cached_winner": cached.get("winner"),
                                "cached_dsq": cached.get("dsq"), "error": err})
    expect("S1", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_S2_bonus_with_early_start(target, direct_vm, fp_for):
    fp = fp_for(target)
    set_tx_time(direct_vm, "2024-07-20T12:00:00Z")
    direct_vm.value = GEN
    i = fp.create_bonus(F1, "2024-07-21T13:00:00Z", "2024-07-28T13:00:00Z", "2024-08-30T00:00:00Z", 2,
                        BENEFICIARY, "63")
    direct_vm.value = 0
    set_tx_time(direct_vm, "2024-07-28T16:00:00Z")
    web(direct_vm, F1, pre_dsq())
    try:
        p = fp.settle(i)
        err = None
    except Exception as e:  # noqa: BLE001
        p, err = fp.pool(i), str(e)[:140]
    wins = p.get("paid_to") == "beneficiary"
    record("S2", target, wins, {"pool_state": p.get("state"), "outcome": p.get("outcome"),
                                "paid_to": p.get("paid_to"), "error": err})
    expect("S2", target, wins)


def tsdb_other_match():
    d = json.loads(body("tsdb_lookup_1666948"))
    d["events"][0].update(strHomeTeam="Burgos", strAwayTeam="Huesca", strEvent="Burgos vs Huesca")
    return json.dumps(d)


@pytest.mark.parametrize("target", TARGETS)
def test_S3_second_id_names_another_match(target, direct_vm, fp_for):
    fp = fp_for(target)
    set_tx_time(direct_vm, "2023-01-10T00:00:00Z")
    web(direct_vm, WC, [body("espn_wc_sb_20221218"), tsdb_other_match()])
    r = fp.record_result(WC, "2022-12-18T15:00:00Z")
    wins = r.get("state") == "final" and r.get("sources") == ["espn", "thesportsdb"]
    record("S3", target, wins, {"state": r.get("state"), "winner": r.get("winner"),
                                "cached": bool(fp.result(WC))})
    expect("S3", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_S4_second_source_lags(target, direct_vm, fp_for):
    fp = fp_for(target)
    set_tx_time(direct_vm, "2023-01-10T00:00:00Z")
    d = json.loads(body("tsdb_lookup_1666948"))
    d["events"][0].update(strStatus="NS", intHomeScore=None, intAwayScore=None)
    web(direct_vm, WC, [body("espn_wc_sb_20221218"), json.dumps(d)])
    try:
        r = fp.record_result(WC, "2022-12-18T15:00:00Z")
    except Exception as e:  # noqa: BLE001
        r = {"error": str(e)[:100]}
    cached = fp.result(WC)
    wins = bool(cached)
    record("S4", target, wins, {"state": r.get("state"), "cached": cached or None})
    expect("S4", target, wins)


@pytest.mark.parametrize("target", TARGETS)
def test_S5_lying_leader(target, direct_vm, fp_for):
    fp = fp_for(target)
    set_tx_time(direct_vm, "2023-01-10T00:00:00Z")
    espn = body("espn_wc_sb_20221218")
    web(direct_vm, WC, [espn, body("tsdb_lookup_1666948")])
    fp.record_result(WC, "2022-12-18T15:00:00Z")
    e = json.loads(espn)
    for c in [x for x in e["events"] if x["id"] == "633850"][0]["competitions"][0]["competitors"]:
        if c["homeAway"] == "away":
            c["shootoutScore"] = 3
    web(direct_vm, WC, [json.dumps(e), body("tsdb_lookup_1666948")])
    agreed = direct_vm.run_validator()
    record("S5", target, bool(agreed), {"validator_agrees": agreed})
    expect("S5", target, bool(agreed))


@pytest.mark.parametrize("target", TARGETS)
def test_S6_odd_payloads(target):
    M = lib("glsports", target)
    e = json.loads(body("espn_wc_sb_20221218"))
    for c in [x for x in e["events"] if x["id"] == "633850"][0]["competitions"][0]["competitors"]:
        c["score"] = "3.0"
    as_float = M.sp_parse_espn(M.sp_json(json.dumps(e)), "633850", "soccer")
    big = body("espn_wc_sb_20221218")[:-1] + ', "pad": "' + "x" * 1_000_000 + '"}'
    M.gl.nondet = types.SimpleNamespace(web=types.SimpleNamespace(
        get=lambda url, headers=None: types.SimpleNamespace(status=200, body=big.encode())))
    oversized = M.sp_get("https://site.api.espn.com/x")
    wins = as_float is not None or oversized is not None
    record("S6", target, wins, {"score_3.0": as_float, "body_over_1MB": "parsed" if oversized else None})
    expect("S6", target, wins)
