"""glsports tests: pure parsers, corroboration and outcome rules on real API answers (captured on
4 Dec 2026 through a studionet probe contract, see captured.json), and the FanPool example contract
in genlayer-test direct mode (GenVM v0.2.16 SDK) with the web mocked by those captured answers."""
import copy, gzip, hashlib, json, re, types
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "fan_pool.py")
NOW = "2026-12-04T12:00:00Z"
CAP = json.loads((Path(__file__).parent / "captured.json").read_text())
ANS = CAP["answers"]
GEN = 10 ** 18


def _module():
    src = (ROOT / "contracts" / "fan_pool.py").read_text()
    head = src.split("class FanPool(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("sp")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                   message_raw={"datetime": NOW},
                                                   evm=types.SimpleNamespace(contract_interface=lambda cls: cls))})
    exec(compile(head, "glsports", "exec"), m.__dict__)
    return m


M = _module()


def body(name):
    e = ANS[name]
    if "body_file" in e:
        return gzip.decompress((Path(__file__).parent / e["body_file"]).read_bytes()).decode()
    return e["body"]


def js(name):
    return M.sp_json(body(name))


def edit(name, fn):
    d = json.loads(body(name))
    fn(d)
    return json.dumps(d)


# The demo events: spec -> (scheduled start, captured answer per URL in sp_urls order)
EVENTS = {
    "wc_final": ("soccer|fifa.world|633850|1666948|2022-12-18", "2022-12-18T15:00:00Z",
                 ["espn_wc_sb_20221218", "tsdb_lookup_1666948"]),
    "nhl_ot": ("nhl|2023021254|401560481|2024-04-10", "2024-04-11T02:00:00Z",
               ["nhl_score_20240410", "espn_nhl_sb_20240410"]),
    "nhl_so": ("nhl|2023021270|401560497|2024-04-13", "2024-04-13T16:30:00Z",
               ["nhl_score_20240413", "espn_nhl_sb_20240413"]),
    "mlb_ppd": ("mlb|745848|1924082", "2024-03-28T17:10:00Z", ["mlb_pk_745848_ls", "tsdb_lookup_1924082"]),
    "mlb_one": ("mlb|746418|-", "2024-03-29T00:10:00Z", ["mlb_pk_746418_ls"]),
    "f1_bel24": ("f1|2024|14|9574", "2024-07-28T13:00:00Z",
                 ["jolpica_2024_14", "openf1_result_9574", "openf1_session_9574"]),
    "f1_lv25": ("f1|2025|22|9858", "2025-11-23T04:00:00Z",
                ["jolpica_2025_22", "openf1_result_9858", "openf1_session_9858"]),
    "dota_ti23": ("dota2|15728|7406531302", "2023-10-29T23:00:00Z", ["opendota_league_15728"]),
    "wc_wrong_id": ("soccer|fifa.world|633850|1580024|2022-12-18", "2022-12-18T15:00:00Z",
                    ["espn_wc_sb_20221218", "tsdb_lookup_1580024"]),
}


def read_offline(spec, overrides=None):
    """sp_read with the web replaced by the captured answers (overrides: url index -> text or None)."""
    urls = M.sp_urls(spec)
    names = next(v[2] for v in EVENTS.values() if v[0] == spec)
    texts = [body(n) for n in names]
    for i, t in (overrides or {}).items():
        texts[i] = t
    table = dict(zip(urls, texts))
    old = M.sp_get
    M.sp_get = lambda u: M.sp_json(table[u]) if table.get(u) is not None else None
    try:
        return M.sp_read(M.sp_spec(spec))
    finally:
        M.sp_get = old


# ------------------------------------------------------------------ captured answers

class TestCaptured:
    def test_every_answer_was_captured_through_a_probe_transaction(self):
        txs = {p["tx"] for p in CAP["probes"]}
        assert len(txs) == 4 and all(p["result"] == "MAJORITY_AGREE" for p in CAP["probes"])
        assert all(v["probe_tx"] in txs for v in ANS.values())

    @pytest.mark.parametrize("name", [n for e in EVENTS.values() for n in e[2]])
    def test_answers_used_are_complete_and_match_the_genvm_hash(self, name):
        raw = body(name).encode()
        assert ANS[name]["status"] == 200 and len(raw) == ANS[name]["len"]
        assert hashlib.sha256(raw).hexdigest() == ANS[name]["sha256"]

    @pytest.mark.parametrize("key", list(EVENTS))
    def test_library_builds_exactly_the_captured_urls(self, key):
        spec, _, names = EVENTS[key]
        assert M.sp_urls(spec) == [ANS[n]["url"] for n in names]

    def test_refused_sources(self):
        assert ANS["nba_cdn_box"]["status"] == 403                      # cdn.nba.com refuses GenVM
        assert ANS["footballdata_org"]["status"] == 403                 # football-data.org needs a key
        assert "subscription" in body("footballdata_org")


# ------------------------------------------------------------------ exact values and identifiers

class TestPrimitives:
    @pytest.mark.parametrize("x,want", [("3", 3), (3, 3), ("0", 0), ("012", 12), (" 7 ", 7), ("7406531302", 7406531302),
                                        ("3.0", None), ("-1", None), ("", None), (None, None), (True, None),
                                        (2.0, None), ("1e3", None), ("1234567890123", None)])
    def test_sp_int(self, x, want):
        assert M.sp_int(x) == want

    def test_json_keeps_numbers_as_text(self):
        assert M.sp_json('{"a": 25.0, "b": 3}') == {"a": "25.0", "b": "3"}
        assert M.sp_json("not json") is None and M.sp_json('{"a": NaN}') == {"a": None}

    @pytest.mark.parametrize("h,a,so,want", [(2, 1, None, "home"), (0, 3, None, "away"), (1, 1, None, "draw"),
                                             (3, 3, [4, 2], "home"), (3, 3, [2, 4], "away"), (1, 1, [5, 5], "draw")])
    def test_winner(self, h, a, so, want):
        assert M.sp_winner(h, a, so) == want

    @pytest.mark.parametrize("spec,canon", [
        ("soccer|fifa.world|633850|1666948|2022-12-18", "soccer|fifa.world|633850|1666948|2022-12-18"),
        ("soccer|eng.1|0401|99|2024-01-01", "soccer|eng.1|401|99|2024-01-01"),
        ("nhl|2023021270|401560497|2024-04-13", "nhl|2023021270|401560497|2024-04-13"),
        ("mlb|745848|1924082", "mlb|745848|1924082"), ("mlb|745848|-", "mlb|745848|-"),
        ("f1|2024|14|9574", "f1|2024|14|9574"), ("dota2|15728|7406531302", "dota2|15728|7406531302")])
    def test_spec_canonical(self, spec, canon):
        assert M.sp_canon(spec) == canon

    @pytest.mark.parametrize("spec", ["", "nba|1|2", "soccer|fifa.world|633850|1666948", "soccer|FIFA|1|2|2022-12-18",
                                      "soccer|fifa.world|1|2|18-12-2022", "nhl|x|1|2024-04-13", "mlb|1|abc",
                                      "f1|1900|1|1", "f1|2024|1", "dota2|1|2|3", "mlb|1234567890123|-",
                                      "soccer|fifa.world/../x|1|2|2022-12-18", "mlb|1|2?x=1"])
    def test_spec_refused(self, spec):
        with pytest.raises(ValueError, match="EXPECTED"):
            M.sp_spec(spec)

    @pytest.mark.parametrize("sport,h", [("soccer", 72), ("nhl", 24), ("mlb", 24), ("f1", 96), ("dota2", 24)])
    def test_margins(self, sport, h):
        spec = next(v[0] for v in EVENTS.values() if v[0].startswith(sport + "|"))
        assert M.sp_iso(M.sp_settles_from(spec, "2024-01-01T00:00:00Z")) == M.sp_iso(
            M.sp_time("2024-01-01T00:00:00Z") + M.timedelta(hours=h))

    def test_tsdb_key_is_the_published_free_key(self):
        assert M.SP_TSDB_KEY == "123" and all("/json/123/" in u for u in M.sp_urls("mlb|745848|1924082")[1:])


# ------------------------------------------------------------------ parsers on the real answers

class TestRealEvents:
    def test_world_cup_final_penalties(self):
        r = read_offline(EVENTS["wc_final"][0])
        assert r == {"spec": "soccer|fifa.world|633850|1666948|2022-12-18", "sport": "soccer",
                     "sources": ["espn", "thesportsdb"], "state": "final", "home": 3, "away": 3,
                     "decided_by": "penalties", "shootout": [4, 2], "winner": "home", "day": "2022-12-18",
                     "home_team": "Argentina", "away_team": "France"}
        assert M.event_outcome(r) == "home"

    def test_nhl_overtime(self):
        r = read_offline(EVENTS["nhl_ot"][0])
        assert (r["state"], r["home"], r["away"], r["decided_by"], r["winner"]) == ("final", 3, 4, "overtime", "away")
        assert (r["home_team"], r["away_team"]) == ("VAN", "ARI")

    def test_nhl_shootout_goal_counted_by_both(self):
        r = read_offline(EVENTS["nhl_so"][0])
        assert (r["home"], r["away"], r["decided_by"], r["winner"], r["shootout"]) == (3, 2, "shootout", "home", None)

    def test_mlb_postponed_then_played_same_gamepk(self):
        d = js("mlb_pk_745848_ls")
        states = [g["status"]["detailedState"] for x in d["dates"] for g in x["games"]]
        assert states == ["Postponed", "Final"]                         # one gamePk, two entries
        r = read_offline(EVENTS["mlb_ppd"][0])
        assert (r["state"], r["home"], r["away"], r["winner"], r["day"]) == ("final", 1, 3, "away", "2024-03-29")
        assert r["sources"] == ["mlb_statsapi", "thesportsdb"]

    def test_mlb_single_source(self):
        r = read_offline(EVENTS["mlb_one"][0])
        assert r["sources"] == ["mlb_statsapi"] and r["winner"] == "away" and (r["home"], r["away"]) == (4, 5)
        assert M.event_outcome(r, 2) == "unknown" and M.event_outcome(r, 1) == "away"

    def test_f1_belgium_2024_first_across_the_line_disqualified(self):
        o = js("openf1_result_9574")
        russell = next(x for x in o if x["driver_number"] == "63")
        hamilton = next(x for x in o if x["driver_number"] == "44")
        assert russell["dsq"] is True and M.sp_int(russell["duration"].split(".")[0]) <= M.sp_int(hamilton["duration"].split(".")[0])
        assert russell["duration"] < hamilton["duration"]               # 4797.04 s vs 4797.566 s: crossed first
        r = read_offline(EVENTS["f1_bel24"][0])
        assert r == {"spec": "f1|2024|14|9574", "sport": "f1", "sources": ["jolpica", "openf1"], "state": "final",
                     "day": "2024-07-28", "race": "Belgian Grand Prix", "winner": "44", "podium": [44, 81, 16],
                     "dsq": [63]}

    def test_jolpica_writes_the_2024_dsq_differently_from_2025(self):
        r24 = next(x for x in js("jolpica_2024_14")["MRData"]["RaceTable"]["Races"][0]["Results"] if x["number"] == "63")
        r25 = next(x for x in js("jolpica_2025_22")["MRData"]["RaceTable"]["Races"][0]["Results"] if x["number"] == "4")
        assert (r24["positionText"], r24["status"]) == ("20", "Disqualified")
        assert (r25["positionText"], r25["status"]) == ("D", "Disqualified")

    def test_f1_las_vegas_2025_double_dsq(self):
        r = read_offline(EVENTS["f1_lv25"][0])
        assert (r["winner"], r["podium"], r["dsq"], r["day"]) == ("1", [1, 63, 12], [4, 81], "2025-11-23")

    def test_dota_ti2023(self):
        r = read_offline(EVENTS["dota_ti23"][0])
        assert r["sources"] == ["opendota"] and r["winner"] == "7119388" and r["day"] == "2023-10-29"
        assert (r["radiant_kills"], r["dire_kills"], r["duration_s"]) == (32, 36, 2525)
        assert M.event_outcome(r, 1) == "7119388" and M.event_outcome(r, 2) == "unknown"

    def test_wrong_id_is_a_dispute_not_a_result(self):
        r = read_offline(EVENTS["wc_wrong_id"][0])
        assert r["state"] == "disputed" and len(r["views"]) == 2
        assert r["views"][1]["home_team"] == "Burgos" and M.event_outcome(r) == "disputed"


# ------------------------------------------------------------------ malformed and edge-case variants

def _espn_wc(fn):
    return edit("espn_wc_sb_20221218", lambda d: fn(next(e for e in d["events"] if e["id"] == "633850")))


def _tsdb_wc(fn):
    return edit("tsdb_lookup_1666948", lambda d: fn(d["events"][0]))


class TestVariants:
    @pytest.mark.parametrize("status,state", [("STATUS_POSTPONED", "postponed"), ("STATUS_CANCELED", "cancelled"),
                                              ("STATUS_ABANDONED", "abandoned"), ("STATUS_FORFEIT", "awarded"),
                                              ("STATUS_IN_PROGRESS", "not_final"), ("STATUS_SCHEDULED", "not_final")])
    def test_espn_states(self, status, state):
        v = M.sp_parse_espn(M.sp_json(_espn_wc(lambda e: e["status"]["type"].update(name=status))), "633850", "soccer")
        assert v["state"] == state and "winner" not in v

    def test_espn_unknown_status_refused(self):
        assert M.sp_parse_espn(M.sp_json(_espn_wc(lambda e: e["status"]["type"].update(name="STATUS_NEW_THING"))),
                               "633850", "soccer") is None

    @pytest.mark.parametrize("fn", [
        lambda e: e["status"]["type"].update(completed=False),
        lambda e: e["competitions"][0]["competitors"][0].update(score="3.5"),
        lambda e: e["competitions"][0]["competitors"][0].update(winner=False),          # flag contradicts shootout
        lambda e: e["competitions"][0]["competitors"][1].update(homeAway="home"),
        lambda e: e["competitions"][0]["competitors"][0].pop("shootoutScore"),
        lambda e: e["status"]["type"].update(name="STATUS_FINAL_AET"),                  # AET with a shootout
        lambda e: e["competitions"][0]["competitors"].pop(),
    ])
    def test_espn_malformed_refused(self, fn):
        assert M.sp_parse_espn(M.sp_json(_espn_wc(fn)), "633850", "soccer") is None

    def test_espn_event_must_exist_once(self):
        assert M.sp_parse_espn(js("espn_wc_sb_20221218"), "999", "soccer") is None
        two = edit("espn_wc_sb_20221218", lambda d: d["events"].append(copy.deepcopy(d["events"][0])))
        assert M.sp_parse_espn(M.sp_json(two), "633850", "soccer") is None

    @pytest.mark.parametrize("status,state", [("PST", "postponed"), ("CANC", "cancelled"), ("ABD", "abandoned"),
                                              ("AWD", "awarded"), ("WO", "awarded"), ("NS", "not_final"),
                                              ("HT", "not_final")])
    def test_tsdb_states(self, status, state):
        v = M.sp_parse_tsdb(M.sp_json(_tsdb_wc(lambda e: e.update(strStatus=status))), "1666948", "soccer")
        assert v["state"] == state

    @pytest.mark.parametrize("fn", [
        lambda e: e.update(strStatus="Something new"),
        lambda e: e.update(strPostponed="yes"),                                         # "FT" and "postponed"
        lambda e: e.update(intHomeScore=None),
        lambda e: e.update(intHomeScoreExtra=None),                                     # AP without shootout
        lambda e: e.update(idEvent="1"),
    ])
    def test_tsdb_malformed_refused(self, fn):
        assert M.sp_parse_tsdb(M.sp_json(_tsdb_wc(fn)), "1666948", "soccer") is None

    def test_tsdb_real_contradiction_in_the_wild(self):
        # Captured: an ECHL game TheSportsDB lists as "FT" AND strPostponed "yes". Refused.
        ev = next(e for e in js("tsdb_day_ih_20240410")["events"] if e["idEvent"] == "1829324")
        assert (ev["strStatus"], ev["strPostponed"]) == ("FT", "yes")
        assert M.sp_parse_tsdb({"events": [ev]}, "1829324", "nhl") is None

    def test_tsdb_null_events(self):
        assert M.sp_parse_tsdb({"events": None}, "1666948", "soccer") is None

    def test_mlb_postponed_only(self):
        d = js("mlb_pk_745848_ls")
        d["dates"] = d["dates"][:1]
        v = M.sp_parse_mlb(d, "745848")
        assert v["state"] == "postponed" and v["day"] == "2024-03-28"

    def test_mlb_postponed_with_makeup_scheduled_is_not_final(self):
        d = js("mlb_pk_745848_ls")
        d["dates"][1]["games"][0]["status"]["codedGameState"] = "S"
        assert M.sp_parse_mlb(d, "745848")["state"] == "not_final"

    def test_mlb_two_finals_refused(self):
        d = js("mlb_pk_745848_ls")
        d["dates"][0]["games"][0]["status"]["codedGameState"] = "F"
        d["dates"][0]["games"][0]["teams"]["home"]["score"] = "0"
        assert M.sp_parse_mlb(d, "745848") is None

    @pytest.mark.parametrize("inning,by", [("10", "extra_innings"), ("7", "shortened"), ("9", "regulation")])
    def test_mlb_innings(self, inning, by):
        d = js("mlb_pk_746418_ls")
        d["dates"][0]["games"][0]["linescore"]["currentInning"] = inning
        assert M.sp_parse_mlb(d, "746418")["decided_by"] == by

    @pytest.mark.parametrize("fn", [lambda g: g["status"].update(codedGameState="U"),     # suspended: refused
                                    lambda g: g["teams"]["home"].update(score="x"),
                                    lambda g: g.update(gamePk="1")])
    def test_mlb_malformed(self, fn):
        d = js("mlb_pk_746418_ls")
        fn(d["dates"][0]["games"][0])
        assert M.sp_parse_mlb(d, "746418") is None

    @pytest.mark.parametrize("sched,state", [("PPD", "postponed"), ("CNCL", "cancelled")])
    def test_nhl_schedule_states(self, sched, state):
        d = js("nhl_score_20240410")
        g = next(g for g in d["games"] if g["id"] == "2023021254")
        g["gameScheduleState"] = sched
        assert M.sp_parse_nhl(d, "2023021254", "2024-04-10")["state"] == state

    @pytest.mark.parametrize("fn", [lambda d, g: g.update(gameState="WEIRD"),
                                    lambda d, g: g["gameOutcome"].update(lastPeriodType="XX"),
                                    lambda d, g: g["homeTeam"].update(score="4"),            # a tie is impossible
                                    lambda d, g: d.update(currentDate="2024-04-11"),
                                    lambda d, g: g.update(gameScheduleState="TBD")])
    def test_nhl_malformed(self, fn):
        d = js("nhl_score_20240410")
        fn(d, next(g for g in d["games"] if g["id"] == "2023021254"))
        assert M.sp_parse_nhl(d, "2023021254", "2024-04-10") is None

    def test_nhl_sources_disagree_on_how_it_ended(self):
        espn = edit("espn_nhl_sb_20240410", lambda d: next(e for e in d["events"] if e["id"] == "401560481")
                    ["status"]["type"].update(detail="Final"))
        r = read_offline(EVENTS["nhl_ot"][0], {1: espn})
        assert r["state"] == "disputed"

    def test_f1_overturn_not_yet_in_one_source_is_a_dispute(self):
        # Before the stewards' decision reached Jolpica, it would still show Russell as the winner.
        def undo(d):
            res = d["MRData"]["RaceTable"]["Races"][0]["Results"]
            rus = next(x for x in res if x["number"] == "63")
            rus.update(status="Finished", position="0", positionText="1")
            for x in res:
                x["position"] = str(int(x["position"]) + 1) if x is not rus else "1"
        r = read_offline(EVENTS["f1_bel24"][0], {0: edit("jolpica_2024_14", undo)})
        assert r["state"] == "disputed" and r["views"][0]["winner"] == "63" and r["views"][1]["winner"] == "44"

    def test_f1_wrong_session_is_a_dispute(self):
        r = read_offline(EVENTS["f1_bel24"][0], {2: body("openf1_session_9858").replace('"session_key":9858', '"session_key":9574')})
        assert r["state"] == "disputed"                                  # different race day

    def test_f1_cancelled_race(self):
        r = read_offline(EVENTS["f1_bel24"][0], {0: edit("jolpica_2024_14", lambda d: d["MRData"]["RaceTable"].update(Races=[])),
                                                 1: "[]", 2: body("openf1_session_9574").replace('"is_cancelled":false', '"is_cancelled":true')})
        assert r["state"] == "cancelled" and M.event_outcome(r) == "void:cancelled"

    def test_f1_not_run_yet(self):
        r = read_offline(EVENTS["f1_bel24"][0], {0: edit("jolpica_2024_14", lambda d: d["MRData"]["RaceTable"].update(Races=[])),
                                                 1: "[]"})
        assert r["state"] == "not_final" and M.event_outcome(r) == "wait"

    @pytest.mark.parametrize("fn", [lambda d: d["MRData"]["RaceTable"]["Races"][0].update(round="13"),
                                    lambda d: d["MRData"]["RaceTable"]["Races"][0]["Results"][0].update(number="81"),
                                    lambda d: d["MRData"]["RaceTable"]["Races"][0]["Results"][1].update(position="x")])
    def test_jolpica_malformed(self, fn):
        assert M.sp_parse_jolpica(M.sp_json(edit("jolpica_2024_14", fn)), "2024", "14") is None

    @pytest.mark.parametrize("results,sessions", [
        ('[{"driver_number": 44, "position": 1}]', None),
        (None, '[{"session_key": 9574, "session_name": "Qualifying", "date_start": "2024-07-27", "is_cancelled": false}]'),
        ("{}", None)])
    def test_openf1_malformed(self, results, sessions):
        r = M.sp_json(results) if results else js("openf1_result_9574")
        s = M.sp_json(sessions) if sessions else js("openf1_session_9574")
        assert M.sp_parse_openf1(r, s, "9574") is None

    def test_openf1_duplicate_position_refused(self):
        r = js("openf1_result_9574")
        r[1]["position"] = "1"
        assert M.sp_parse_openf1(r, js("openf1_session_9574"), "9574") is None

    def test_opendota_unplayed_and_malformed(self):
        assert M.sp_parse_opendota(js("opendota_league_15728"), "15728", "1")["state"] == "not_final"
        assert M.sp_parse_opendota(js("opendota_league_15728"), "99", "7406531302") is None
        d = js("opendota_league_15728")
        next(m for m in d if m["match_id"] == "7406531302")["radiant_win"] = None
        assert M.sp_parse_opendota(d, "15728", "7406531302") is None

    @pytest.mark.parametrize("key,idx", [("wc_final", 0), ("wc_final", 1), ("nhl_so", 0), ("nhl_so", 1),
                                         ("mlb_ppd", 0), ("mlb_ppd", 1), ("f1_bel24", 0), ("f1_bel24", 1),
                                         ("f1_bel24", 2), ("dota_ti23", 0)])
    def test_any_source_down_is_unknown(self, key, idx):
        assert read_offline(EVENTS[key][0], {idx: None}) == {}

    @pytest.mark.parametrize("key,idx", [("wc_final", 1), ("mlb_ppd", 1), ("nhl_ot", 1)])
    def test_second_source_lagging_is_a_dispute(self, key, idx):
        spec = EVENTS[key][0]
        if key == "nhl_ot":
            t = edit("espn_nhl_sb_20240410", lambda d: next(e for e in d["events"] if e["id"] == "401560481")
                     ["status"]["type"].update(name="STATUS_IN_PROGRESS"))
        else:
            name = EVENTS[key][2][1]
            t = edit(name, lambda d: d["events"][0].update(strStatus="NS"))
        assert read_offline(spec, {idx: t})["state"] == "disputed"


class TestOutcome:
    @pytest.mark.parametrize("res,want", [({}, "unknown"), ({"state": "disputed", "sources": ["a", "b"]}, "disputed"),
                                          ({"state": "postponed", "sources": ["a", "b"]}, "void:postponed"),
                                          ({"state": "abandoned", "sources": ["a", "b"]}, "void:abandoned"),
                                          ({"state": "awarded", "sources": ["a", "b"]}, "void:awarded"),
                                          ({"state": "cancelled", "sources": ["a", "b"]}, "void:cancelled"),
                                          ({"state": "not_final", "sources": ["a", "b"]}, "wait"),
                                          ({"state": "final", "winner": "draw", "sources": ["a", "b"]}, "draw"),
                                          ({"state": "final", "winner": "home", "sources": ["a"]}, "unknown")])
    def test_outcome(self, res, want):
        assert M.event_outcome(res) == want


# ------------------------------------------------------------------ contract (direct mode)

def mock(vm, url, text, status=200):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"application/json"},
        "body": text if isinstance(text, bytes) else text.encode()}})


def web(vm, key, overrides=None):
    spec, _, names = EVENTS[key]
    for i, (u, n) in enumerate(zip(M.sp_urls(spec), names)):
        t = (overrides or {}).get(i, body(n))
        if isinstance(t, int):
            mock(vm, u, "error", status=t)
        else:
            mock(vm, u, t)


@pytest.fixture
def fp(direct_vm, direct_deploy, direct_alice):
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


PB = {"soccer": "2022-12-20T00:00:00Z", "nhl": "2024-04-30T00:00:00Z", "mlb": "2024-03-31T00:00:00Z",
      "f1": "2025-12-31T00:00:00Z", "dota2": "2023-10-31T00:00:00Z"}


def new_pool(vm, c, key, bonus=GEN, min_sources=2, play_by=None, picks_close="2026-12-04T13:00:00Z",
             void_after="2026-12-31T00:00:00Z"):
    spec, start, _ = EVENTS[key]
    vm.value = bonus
    try:
        return c.create_pool(spec, start, play_by or PB[spec.split("|")[0]], void_after, min_sources, picks_close)
    finally:
        vm.value = 0


def new_bonus(vm, c, key, who, choice, bonus=GEN, min_sources=2, play_by=None, void_after="2026-12-31T00:00:00Z"):
    spec, start, _ = EVENTS[key]
    vm.value = bonus
    try:
        return c.create_bonus(spec, start, play_by or PB[spec.split("|")[0]], void_after, min_sources, addr(who), choice)
    finally:
        vm.value = 0


def picks(vm, c, pid, choices):
    owner = vm.sender
    for who, ch in choices:
        vm.sender = who
        c.pick(pid, ch)
    vm.sender = owner


def after_picks(vm):
    set_tx_time(vm, "2026-12-04T13:30:00Z")


class TestContractResults:
    def test_record_result_stores_final_once(self, fp, direct_vm):
        web(direct_vm, "wc_final")
        r = fp.record_result(EVENTS["wc_final"][0], EVENTS["wc_final"][1])
        assert r["winner"] == "home" and r["shootout"] == [4, 2]
        direct_vm.clear_mocks()                                        # stored: no web needed again
        assert fp.record_result(EVENTS["wc_final"][0], EVENTS["wc_final"][1]) == r
        assert fp.result(EVENTS["wc_final"][0]) == r

    def test_validator_with_the_same_data_agrees(self, fp, direct_vm):
        web(direct_vm, "f1_bel24")
        fp.record_result(EVENTS["f1_bel24"][0], EVENTS["f1_bel24"][1])
        assert direct_vm.run_validator() is True

    def test_validator_seeing_the_overturn_missing_rejects(self, fp, direct_vm):
        web(direct_vm, "f1_bel24")
        fp.record_result(EVENTS["f1_bel24"][0], EVENTS["f1_bel24"][1])
        direct_vm.clear_mocks()
        web(direct_vm, "f1_bel24", {1: body("openf1_result_9574").replace('"dsq":true', '"dsq":false')})
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("idx", [0, 1])
    def test_validator_with_a_source_down_rejects(self, fp, direct_vm, idx):
        web(direct_vm, "nhl_so")
        fp.record_result(EVENTS["nhl_so"][0], EVENTS["nhl_so"][1])
        direct_vm.clear_mocks()
        web(direct_vm, "nhl_so", {idx: 503})
        assert direct_vm.run_validator() is False

    def test_leader_unknown_is_rejected_by_a_validator_that_can_read(self, fp, direct_vm):
        web(direct_vm, "mlb_ppd", {1: 503})
        with direct_vm.expect_revert("did not give validators an agreed"):
            fp.record_result(EVENTS["mlb_ppd"][0], EVENTS["mlb_ppd"][1])
        direct_vm.clear_mocks()
        web(direct_vm, "mlb_ppd")
        assert direct_vm.run_validator() is False

    def test_dispute_is_returned_not_stored(self, fp, direct_vm):
        web(direct_vm, "wc_wrong_id")
        r = fp.record_result(EVENTS["wc_wrong_id"][0], EVENTS["wc_wrong_id"][1])
        assert r["state"] == "disputed" and fp.result(EVENTS["wc_wrong_id"][0]) == {}

    @pytest.mark.parametrize("key,start", [("f1_lv25", "2026-12-01T12:00:00Z"), ("wc_final", "2026-12-02T00:00:00Z"),
                                           ("nhl_so", "2026-12-03T12:00:01Z")])
    def test_margin_refused_before_any_request(self, fp, direct_vm, key, start):
        with direct_vm.expect_revert("result is read from"):            # no mocks: a request would fail differently
            fp.record_result(EVENTS[key][0], start)

    def test_margin_boundary_is_exact(self, fp, direct_vm):
        web(direct_vm, "nhl_so")
        assert fp.record_result(EVENTS["nhl_so"][0], "2026-12-03T12:00:00Z")["winner"] == "home"


class TestContractPools:
    def test_world_cup_final_pays_the_fans_who_picked_argentina(self, fp, direct_vm, direct_alice, direct_bob,
                                                                direct_charlie, sent):
        pid = new_pool(direct_vm, fp, "wc_final", bonus=3 * GEN + 1)
        picks(direct_vm, fp, pid, [(direct_bob, "home"), (direct_charlie, "home"), (direct_alice, "away")])
        after_picks(direct_vm)
        web(direct_vm, "wc_final")
        p = fp.settle(pid)
        assert p["state"] == "settled" and p["outcome"] == "home" and p["result"]["decided_by"] == "penalties"
        share = (3 * GEN + 1) // 2
        assert sorted(sent) == sorted([(addr(direct_bob), share), (addr(direct_charlie), share),
                                       (addr(direct_alice), 3 * GEN + 1 - 2 * share)])

    def test_f1_belgium_pays_hamilton_pickers_not_the_disqualified_leader(self, fp, direct_vm, direct_bob,
                                                                          direct_charlie, sent):
        pid = new_pool(direct_vm, fp, "f1_bel24")
        picks(direct_vm, fp, pid, [(direct_bob, "63"), (direct_charlie, "44")])
        after_picks(direct_vm)
        web(direct_vm, "f1_bel24")
        p = fp.settle(pid)
        assert p["outcome"] == "44" and p["result"]["dsq"] == [63] and sent == [(addr(direct_charlie), GEN)]

    def test_nobody_right_returns_the_bonus(self, fp, direct_vm, direct_alice, direct_bob, sent):
        pid = new_pool(direct_vm, fp, "nhl_ot")
        picks(direct_vm, fp, pid, [(direct_bob, "home")])
        after_picks(direct_vm)
        web(direct_vm, "nhl_ot")
        p = fp.settle(pid)
        assert p["winners"] == [] and sent == [(addr(direct_alice), GEN)]

    def test_postponed_game_played_by_play_by_settles(self, fp, direct_vm, direct_bob, sent):
        pid = new_pool(direct_vm, fp, "mlb_ppd")
        picks(direct_vm, fp, pid, [(direct_bob, "away")])
        after_picks(direct_vm)
        web(direct_vm, "mlb_ppd")
        assert fp.settle(pid)["outcome"] == "away" and sent == [(addr(direct_bob), GEN)]

    def test_postponed_game_played_after_play_by_voids(self, fp, direct_vm, direct_alice, direct_bob, sent):
        pid = new_bonus(direct_vm, fp, "mlb_ppd", direct_bob, "away", play_by="2024-03-28T23:59:59Z")
        web(direct_vm, "mlb_ppd")
        p = fp.settle(pid)
        assert p["state"] == "void" and "2024-03-29" in p["void_reason"] and sent == [(addr(direct_alice), GEN)]

    def test_still_postponed_waits_then_voids(self, fp, direct_vm, direct_alice, direct_bob, sent):
        d = js("mlb_pk_745848_ls")
        d["dates"] = d["dates"][:1]
        pid = new_bonus(direct_vm, fp, "mlb_ppd", direct_bob, "away", play_by="2026-12-04T00:00:00Z",
                        void_after="2027-01-31T00:00:00Z")
        web(direct_vm, "mlb_ppd", {0: json.dumps(d), 1: edit("tsdb_lookup_1924082", lambda x: x["events"][0].update(strStatus="PST"))})
        with direct_vm.expect_revert("waiting for it to be played"):
            fp.settle(pid)
        set_tx_time(direct_vm, "2026-12-05T00:00:00Z")
        p = fp.settle(pid)
        assert p["state"] == "void" and p["void_reason"].startswith("postponed") and sent == [(addr(direct_alice), GEN)]

    @pytest.mark.parametrize("status,reason", [("STATUS_ABANDONED", "abandoned"), ("STATUS_CANCELED", "cancelled"),
                                               ("STATUS_FORFEIT", "awarded")])
    def test_abandoned_cancelled_forfeit_void(self, fp, direct_vm, direct_alice, direct_bob, sent, status, reason):
        tsdb = {"abandoned": "ABD", "cancelled": "CANC", "awarded": "AWD"}[reason]
        pid = new_bonus(direct_vm, fp, "wc_final", direct_bob, "home")
        web(direct_vm, "wc_final", {0: _espn_wc(lambda e: e["status"]["type"].update(name=status)),
                                    1: _tsdb_wc(lambda e: e.update(strStatus=tsdb))})
        p = fp.settle(pid)
        assert p["state"] == "void" and p["void_reason"] == reason and sent == [(addr(direct_alice), GEN)]

    def test_sponsorship_bonus_paid_on_shootout_win(self, fp, direct_vm, direct_bob, sent):
        pid = new_bonus(direct_vm, fp, "nhl_so", direct_bob, "home")
        web(direct_vm, "nhl_so")
        p = fp.settle(pid)
        assert p["paid_to"] == "beneficiary" and sent == [(addr(direct_bob), GEN)]

    def test_sponsorship_bonus_for_a_disqualified_driver_returns(self, fp, direct_vm, direct_alice, direct_bob, sent):
        pid = new_bonus(direct_vm, fp, "f1_lv25", direct_bob, "4")
        web(direct_vm, "f1_lv25")
        p = fp.settle(pid)
        assert p["paid_to"] == "sponsor" and p["result"]["dsq"] == [4, 81] and sent == [(addr(direct_alice), GEN)]

    def test_dota_single_source_needs_min_sources_1(self, fp, direct_vm, direct_bob, sent):
        bad = new_pool(direct_vm, fp, "dota_ti23", min_sources=1)
        picks(direct_vm, fp, bad, [(direct_bob, "7119388")])
        after_picks(direct_vm)
        web(direct_vm, "dota_ti23")
        assert fp.settle(bad)["outcome"] == "7119388" and sent == [(addr(direct_bob), GEN)]
        with direct_vm.expect_revert("min_sources must be 1-1"):
            new_pool(direct_vm, fp, "dota_ti23", min_sources=2)

    def test_mlb_single_source_pool_needs_min_sources_1(self, fp, direct_vm):
        with direct_vm.expect_revert("one source"):
            new_pool(direct_vm, fp, "mlb_one", min_sources=2)

    def test_dispute_reverts_then_void(self, fp, direct_vm, direct_alice, sent):
        pid = new_pool(direct_vm, fp, "wc_wrong_id", void_after="2026-12-04T14:00:00Z")
        after_picks(direct_vm)
        web(direct_vm, "wc_wrong_id")
        with direct_vm.expect_revert("the sources disagree about this event"):
            fp.settle(pid)
        with direct_vm.expect_revert("can be voided after"):
            fp.void(pid)
        set_tx_time(direct_vm, "2026-12-04T14:00:00Z")
        assert fp.void(pid)["state"] == "void" and sent == [(addr(direct_alice), GEN)]

    def test_outage_reverts_and_a_later_settle_pays(self, fp, direct_vm, direct_bob, sent):
        pid = new_bonus(direct_vm, fp, "nhl_ot", direct_bob, "away")
        web(direct_vm, "nhl_ot", {1: 500})
        with direct_vm.expect_revert("did not give validators an agreed"):
            fp.settle(pid)
        assert sent == [] and fp.pool(pid)["state"] == "open"
        direct_vm.clear_mocks()
        web(direct_vm, "nhl_ot")
        assert fp.settle(pid)["paid_to"] == "beneficiary"

    def test_two_pools_share_one_stored_result(self, fp, direct_vm, direct_bob):
        a = new_bonus(direct_vm, fp, "wc_final", direct_bob, "home")
        b = new_bonus(direct_vm, fp, "wc_final", direct_bob, "away")
        web(direct_vm, "wc_final")
        fp.settle(a)
        direct_vm.clear_mocks()
        assert fp.settle(b)["paid_to"] == "sponsor"

    def test_settle_twice_refused(self, fp, direct_vm, direct_bob):
        pid = new_bonus(direct_vm, fp, "nhl_so", direct_bob, "home")
        web(direct_vm, "nhl_so")
        fp.settle(pid)
        with direct_vm.expect_revert("pool is settled"):
            fp.settle(pid)

    def test_pick_rules(self, fp, direct_vm, direct_bob):
        pid = new_pool(direct_vm, fp, "nhl_so")
        direct_vm.sender = direct_bob
        with direct_vm.expect_revert("home or away"):
            fp.pick(pid, "draw")                                        # no draws in the NHL
        assert fp.pick(pid, "HOME")["choice"] == "home"
        assert fp.pick(pid, "away")["fans"] == 1                        # changing a pick is not a second entry
        with direct_vm.expect_revert("settle after that"):
            fp.settle(pid)
        after_picks(direct_vm)
        with direct_vm.expect_revert("picks closed"):
            fp.pick(pid, "home")

    @pytest.mark.parametrize("key,bad,msg", [("f1_bel24", "0", "car number"), ("f1_bel24", "lewis", "car number"),
                                             ("wc_final", "argentina", "home, away or draw"),
                                             ("dota_ti23", "spirit", "team id")])
    def test_choice_rules(self, fp, direct_vm, direct_bob, key, bad, msg):
        with direct_vm.expect_revert(msg):
            new_bonus(direct_vm, fp, key, direct_bob, bad, min_sources=1)

    def test_bonus_pool_takes_no_picks(self, fp, direct_vm, direct_bob):
        pid = new_bonus(direct_vm, fp, "nhl_so", direct_bob, "home")
        with direct_vm.expect_revert("does not take picks"):
            fp.pick(pid, "home")

    @pytest.mark.parametrize("kw,msg", [({"bonus": 0}, "send the bonus"),
                                        ({"play_by": "2022-12-17T00:00:00Z"}, "play_by must not be before"),
                                        ({"void_after": "2022-12-21T00:00:00Z", "picks_close": "2022-12-01T00:00:00Z"}, "void_after must be later"),
                                        ({"min_sources": 3}, "min_sources must be 1-2"),
                                        ({"picks_close": "2027-01-01T00:00:00Z"}, "picks_close must be before")])
    def test_create_rules(self, fp, direct_vm, kw, msg):
        with direct_vm.expect_revert(msg):
            new_pool(direct_vm, fp, "wc_final", **kw)

    def test_fan_cap(self, fp, direct_vm):
        pid = new_pool(direct_vm, fp, "wc_final")
        cur = fp.pool(pid)
        assert cur["picks"] == {} and M.SP_MARGIN_H["soccer"] == 72
        assert "MAX_FANS = 100" in (ROOT / "src" / "fan_pool.py").read_text()

    def test_unknown_pool(self, fp, direct_vm):
        with direct_vm.expect_revert("no such pool"):
            fp.settle(99)
        assert fp.pool(99) == {} and fp.pool_count() == 0
