# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FanPool - example contract built on glsports
============================================

Free-to-enter fan prediction pools and sponsorship bonuses that pay on an OFFICIAL FINAL result.
Fans never stake anything: a sponsor puts up the bonus, fans make one free pick each, and the
bonus goes to the fans who were right. A sponsor should close picks before the start; the contract
does not force it, so finished games can be replayed (the live demo does exactly that). There is no entry fee, no odds and no house; this is a
promotion, not a wager.

    create_pool(spec, starts_at, play_by, void_after, min_sources,
                picks_close)                                                payable: sponsor locks the bonus
    create_bonus(spec, starts_at, play_by, void_after, min_sources,
                 beneficiary, choice)                                       payable: pays `beneficiary` if
                                                                            the result is `choice`
    pick(pool_id, choice)       free; one pick per address, changeable until picks_close
    settle(pool_id)             anyone, after picks_close and once the result may be read
                                (scheduled start + the sport's margin):
                                  final, played by play_by  -> bonus split equally among correct picks
                                                               (none correct -> back to the sponsor);
                                                               bonus kind: to the beneficiary or back
                                  final, played after play_by, cancelled, abandoned, awarded (forfeit),
                                  or postponed / not final once play_by + margin has passed
                                                            -> void: bonus back to the sponsor
                                  postponed / not final before then        -> reverts ("wait")
                                  sources disagree, or no agreed reading   -> reverts, nothing moves
    void(pool_id)               anyone, after void_after, for a pool that was never settled
    record_result(spec, starts_at)   a result other contracts can reuse; final results are stored once
    pool(pool_id), result(spec), pool_count()

Choices: soccer and MLB "home" | "away" | "draw"; NHL "home" | "away"; F1 a car number ("44");
Dota 2 a team id ("7119388"). Amounts are integers in GEN's smallest unit (studionet test GEN).
SDK target: GenVM v0.2.16 Python SDK. Caller errors start with [EXPECTED].
"""

from genlayer import *

import json
import re
from datetime import datetime, timedelta, timezone

# ======================= glsports v1 (MIT) - begin =======================
# Consensus-safe sports and esports results for GenLayer Intelligent Contracts, from public,
# key-free JSON endpoints. Inline this block into a contract (build.py does it). Needs: json, re,
# `from datetime import datetime, timedelta, timezone` and `from genlayer import *` already imported.
#
#   event_result(spec, starts_at)        -> the official result of ONE fixed event, read from two
#                                           independent sources and agreed exactly, or {} (unknown)
#   event_outcome(result, min_sources)   -> "<winner>" | "void:<reason>" | "wait" | "disputed" | "unknown"
#
# An event is named by a spec string of fixed identifiers, one per source:
#   soccer|<espn league>|<espn event id>|<thesportsdb event id>|<espn scoreboard day YYYY-MM-DD>
#   nhl|<nhl.com game id>|<espn event id>|<game day YYYY-MM-DD>
#   mlb|<MLB gamePk>|<thesportsdb event id, or - for MLB alone>
#   f1|<season>|<round>|<OpenF1 session_key>
#   dota2|<OpenDota league id>|<match id>                       (one source only, see README)
#
# Design rules
#   * Official-final timing. A result is read only SP_MARGIN_H[sport] hours after the scheduled
#     start, measured with the transaction's own time (the same for every validator). F1 waits 96 h
#     because stewards' decisions come after the flag: the driver who crossed the line first at the
#     2024 Belgian GP was disqualified hours later.
#   * Explicit states, never a guess: final, postponed, cancelled, abandoned, awarded (forfeit),
#     not_final, disputed. Only "final" names a winner. Unknown status words are refused, not mapped.
#   * Fixed identifiers: one event id per source, checked inside every payload (id, season, round,
#     session, league). A postponed MLB game keeps its gamePk and appears twice (the postponed date
#     and the make-up date); the reader takes the one final entry, and refuses two.
#   * Two-source corroboration: the sources must agree on state, score and winner (and how it was
#     decided where both say). If they disagree the reading is "disputed": a canonical record of both
#     views, which validators agree on, and on which no contract should pay.
#   * No floats. JSON numbers are kept as text and read as integers; F1 points are never used.
#   * Outage, malformed payload or an unrecognised status -> {} (unknown). Callers revert.

SP_MAX_BODY = 1_000_000
SP_UA = "glsports/1"
SP_TSDB_KEY = "123"   # TheSportsDB's published free public key (same for everyone), not an account key
SP_MARGIN_H = {"soccer": 72, "nhl": 24, "mlb": 24, "f1": 96, "dota2": 24}
SP_SOURCES = {"soccer": ("espn", "thesportsdb"), "nhl": ("nhl.com", "espn"), "mlb": ("mlb_statsapi", "thesportsdb"),
              "f1": ("jolpica", "openf1"), "dota2": ("opendota",)}
SP_STATES = ("final", "postponed", "cancelled", "abandoned", "awarded", "not_final")
SP_VOID_STATES = ("postponed", "cancelled", "abandoned", "awarded")
SP_INT_RE = re.compile(r"\d{1,12}")
SP_DAY_RE = re.compile(r"(19|20)\d\d-\d\d-\d\d")
SP_SLUG_RE = re.compile(r"[a-z0-9]{2,12}(\.[a-z0-9_]{1,20}){0,2}")

# status words -> state. Anything not listed is refused (unknown), never guessed.
SP_ESPN_STATUS = {
    "STATUS_FINAL": "final", "STATUS_FULL_TIME": "final", "STATUS_FINAL_AET": "final", "STATUS_FINAL_PEN": "final",
    "STATUS_FINAL_OT": "final", "STATUS_END_OF_EXTRATIME": "not_final",
    "STATUS_POSTPONED": "postponed", "STATUS_CANCELED": "cancelled", "STATUS_ABANDONED": "abandoned",
    "STATUS_FORFEIT": "awarded", "STATUS_SCHEDULED": "not_final", "STATUS_IN_PROGRESS": "not_final",
    "STATUS_HALFTIME": "not_final", "STATUS_FIRST_HALF": "not_final", "STATUS_SECOND_HALF": "not_final",
    "STATUS_END_PERIOD": "not_final", "STATUS_OVERTIME": "not_final", "STATUS_SHOOTOUT": "not_final",
    "STATUS_DELAYED": "not_final", "STATUS_RAIN_DELAY": "not_final", "STATUS_SUSPENDED": "not_final",
}
SP_TSDB_STATUS = {
    "FT": "final", "AET": "final", "AP": "final", "AOT": "final", "Match Finished": "final",
    "PST": "postponed", "Postponed": "postponed", "CANC": "cancelled", "Cancelled": "cancelled",
    "ABD": "abandoned", "Abandoned": "abandoned", "AWD": "awarded", "WO": "awarded",
    "NS": "not_final", "Not Started": "not_final", "1H": "not_final", "HT": "not_final", "2H": "not_final",
    "ET": "not_final", "BT": "not_final", "P": "not_final", "SUSP": "not_final", "INT": "not_final",
}
SP_NHL_STATE = {"OFF": "final", "FINAL": "final", "FUT": "not_final", "PRE": "not_final", "LIVE": "not_final",
                "CRIT": "not_final"}
SP_NHL_SCHEDULE = {"PPD": "postponed", "CNCL": "cancelled", "SUSP": "not_final"}
SP_NHL_PERIOD = {"REG": "regulation", "OT": "overtime", "SO": "shootout"}
# MLB codedGameState: F final (Final, Game Over, Completed Early), D postponed, C cancelled,
# S/P/I/... scheduled, pre-game, in progress. Others (suspended U/T, etc.) are refused.
SP_MLB_STATE = {"F": "final", "O": "final", "D": "postponed", "C": "cancelled", "S": "not_final",
                "P": "not_final", "I": "not_final", "M": "not_final", "N": "not_final", "W": "not_final"}


def sp_fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


# ---------------------------------------------------------------- exact values (pure)

def sp_json(text: str):
    """JSON with numbers kept as their original text (no floats). None if invalid."""
    try:
        return json.loads(text, parse_float=str, parse_int=str, parse_constant=lambda c: None)
    except Exception:
        return None


def sp_int(x):
    """Non-negative integer from JSON text ("3", 3 kept as "3"). None for anything else (bool, "3.5", "", None)."""
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        return None
    s = str(x).strip()
    return int(s) if SP_INT_RE.fullmatch(s) else None


def sp_time(raw) -> datetime:
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def sp_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sp_when(raw, name: str) -> datetime:
    try:
        return sp_time(raw)
    except Exception:
        sp_fail(f"{name} must be an ISO-8601 UTC time such as 2026-07-19T19:00:00Z")


def sp_winner(home: int, away: int, shootout) -> str:
    if home != away:
        return "home" if home > away else "away"
    if shootout is not None and shootout[0] != shootout[1]:
        return "home" if shootout[0] > shootout[1] else "away"
    return "draw"


# ---------------------------------------------------------------- the fixed identifiers

def sp_id(x, name: str) -> str:
    s = str(x).strip()
    if not SP_INT_RE.fullmatch(s):
        sp_fail(f"{name} must be a numeric id (at most 12 digits)")
    return str(int(s))


def sp_spec(spec) -> list:
    """Validated spec -> [sport, ...ids], in canonical text. Raises [EXPECTED] on anything else."""
    parts = str(spec or "").strip().split("|")
    sport = parts[0]
    want = {"soccer": 5, "nhl": 4, "mlb": 3, "f1": 4, "dota2": 3}
    if sport not in want or len(parts) != want[sport]:
        sp_fail("spec must be one of soccer|league|espn_id|tsdb_id|day, nhl|game_id|espn_id|day, "
                "mlb|gamePk|tsdb_id, f1|season|round|session_key, dota2|league_id|match_id")
    if sport == "soccer":
        if not SP_SLUG_RE.fullmatch(parts[1]):
            sp_fail("ESPN league must look like fifa.world or eng.1")
        if not SP_DAY_RE.fullmatch(parts[4]):
            sp_fail("day must be YYYY-MM-DD")
        return [sport, parts[1], sp_id(parts[2], "ESPN event id"), sp_id(parts[3], "TheSportsDB event id"), parts[4]]
    if sport == "nhl":
        if not SP_DAY_RE.fullmatch(parts[3]):
            sp_fail("day must be YYYY-MM-DD")
        return [sport, sp_id(parts[1], "NHL game id"), sp_id(parts[2], "ESPN event id"), parts[3]]
    if sport == "mlb":
        return [sport, sp_id(parts[1], "gamePk"), "-" if parts[2] == "-" else sp_id(parts[2], "TheSportsDB event id")]
    if sport == "f1":
        season = sp_id(parts[1], "season")
        if not (1950 <= int(season) <= 2100):
            sp_fail("season out of range")
        return [sport, season, sp_id(parts[2], "round"), sp_id(parts[3], "OpenF1 session_key")]
    return [sport, sp_id(parts[1], "league id"), sp_id(parts[2], "match id")]


def sp_canon(spec) -> str:
    return "|".join(sp_spec(spec))


def sp_settles_from(spec, starts_at) -> datetime:
    """First moment the event's result may be read: scheduled start + the sport's margin."""
    return sp_when(starts_at, "starts_at") + timedelta(hours=SP_MARGIN_H[sp_spec(spec)[0]])


def sp_urls(spec) -> list:
    """The exact URLs every validator fetches for a spec (byte-identical for all of them)."""
    p = sp_spec(spec)
    tsdb = f"https://www.thesportsdb.com/api/v1/json/{SP_TSDB_KEY}/lookupevent.php?id="
    if p[0] == "soccer":
        return [f"https://site.api.espn.com/apis/site/v2/sports/soccer/{p[1]}/scoreboard?dates={p[4].replace('-', '')}",
                tsdb + p[3]]
    if p[0] == "nhl":
        return [f"https://api-web.nhle.com/v1/score/{p[3]}",
                f"https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?dates={p[3].replace('-', '')}"]
    if p[0] == "mlb":
        u = [f"https://statsapi.mlb.com/api/v1/schedule?gamePk={p[1]}&hydrate=linescore"]
        return u + ([tsdb + p[2]] if p[2] != "-" else [])
    if p[0] == "f1":
        return [f"https://api.jolpi.ca/ergast/f1/{p[1]}/{p[2]}/results.json",
                f"https://api.openf1.org/v1/session_result?session_key={p[3]}",
                f"https://api.openf1.org/v1/sessions?session_key={p[3]}"]
    return [f"https://api.opendota.com/api/leagues/{p[1]}/matches"]


# ---------------------------------------------------------------- parsers (pure): payload -> view or None
# A view is {"state", ...}. Final team-sport views add home, away, winner, decided_by, shootout,
# day, home_team, away_team. Every parser returns None for anything it does not fully understand.

def sp_view_team(state, home, away, decided_by, shootout, day, home_team, away_team) -> dict:
    if state != "final":
        return {"state": state, "day": day, "home_team": home_team, "away_team": away_team}
    return {"state": "final", "home": home, "away": away, "decided_by": decided_by, "shootout": shootout,
            "winner": sp_winner(home, away, shootout), "day": day, "home_team": home_team, "away_team": away_team}


def sp_parse_espn(data, event_id: str, sport: str):
    """ESPN site scoreboard JSON (soccer or NHL) -> view of the one event with this id, or None."""
    try:
        evs = [e for e in data["events"] if str(e["id"]) == event_id]
        if len(evs) != 1:
            return None
        e = evs[0]
        st = e["status"]["type"]
        state = SP_ESPN_STATUS.get(st["name"])
        if state is None:
            return None
        comp = e["competitions"][0]
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        if len(comp["competitors"]) != 2 or set(sides) != {"home", "away"}:
            return None
        day = str(e["date"])[:10]
        names = [str(sides[s]["team"]["displayName"]) for s in ("home", "away")]
        if state != "final":
            return sp_view_team(state, None, None, None, None, day, names[0], names[1])
        if st.get("completed") is not True:
            return None
        h, a = sp_int(sides["home"]["score"]), sp_int(sides["away"]["score"])
        if h is None or a is None:
            return None
        so = None
        if "shootoutScore" in sides["home"] or "shootoutScore" in sides["away"]:
            so = [sp_int(sides["home"].get("shootoutScore")), sp_int(sides["away"].get("shootoutScore"))]
            if None in so:
                return None
        detail = str(st.get("detail") or "")
        if sport == "soccer":
            by = {"STATUS_FINAL_PEN": "penalties", "STATUS_FINAL_AET": "extra_time"}.get(st["name"], "regulation")
            if (by == "penalties") != (so is not None):
                return None
        else:
            by = "shootout" if "/SO" in detail else ("overtime" if "OT" in detail else "regulation")
            so = None                                    # NHL: the shootout goal is already in the score
        v = sp_view_team("final", h, a, by, so, day, names[0], names[1])
        flags = [sides[s].get("winner") for s in ("home", "away")]
        if v["winner"] in ("home", "away") and flags != [v["winner"] == "home", v["winner"] == "away"]:
            return None                                  # ESPN's own winner flag must agree with the score
        return v
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def sp_parse_tsdb(data, event_id: str, sport: str):
    """TheSportsDB lookupevent JSON -> view, or None. A record that says both "finished" and
    "postponed" is contradictory and refused."""
    try:
        evs = [e for e in (data.get("events") or []) if str(e["idEvent"]) == event_id]
        if len(evs) != 1:
            return None
        e = evs[0]
        state = SP_TSDB_STATUS.get(str(e.get("strStatus") or "NS").strip())
        if state is None:
            return None
        if str(e.get("strPostponed") or "no") == "yes" and state != "postponed":
            return None
        day = str(e["dateEvent"])
        names = [str(e["strHomeTeam"]), str(e["strAwayTeam"])]
        if state != "final":
            return sp_view_team(state, None, None, None, None, day, names[0], names[1])
        h, a = sp_int(e["intHomeScore"]), sp_int(e["intAwayScore"])
        if h is None or a is None:
            return None
        status = str(e["strStatus"]).strip()
        so = None
        if status == "AP":
            so = [sp_int(e.get("intHomeScoreExtra")), sp_int(e.get("intAwayScoreExtra"))]
            if None in so:
                return None
        by = {"AP": "penalties", "AET": "extra_time", "AOT": "overtime"}.get(status, "regulation")
        if sport == "mlb":
            by = None                                    # TheSportsDB does not say how many innings
        return sp_view_team("final", h, a, by, so, day, names[0], names[1])
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def sp_parse_nhl(data, game_id: str, day: str):
    """NHL api-web /v1/score/{day} JSON -> view of the game with this id, or None."""
    try:
        gs = [g for g in data["games"] if str(g["id"]) == game_id]
        if len(gs) != 1 or str(data.get("currentDate")) != day:
            return None
        g = gs[0]
        sched = SP_NHL_SCHEDULE.get(str(g.get("gameScheduleState") or "OK"))
        state = sched if sched else SP_NHL_STATE.get(str(g["gameState"]))
        if state is None or (str(g.get("gameScheduleState") or "OK") not in ("OK",) and sched is None):
            return None
        names = [str(g["homeTeam"]["abbrev"]), str(g["awayTeam"]["abbrev"])]
        if state != "final":
            return sp_view_team(state, None, None, None, None, day, names[0], names[1])
        h, a = sp_int(g["homeTeam"]["score"]), sp_int(g["awayTeam"]["score"])
        by = SP_NHL_PERIOD.get(str(g["gameOutcome"]["lastPeriodType"]))
        if h is None or a is None or by is None or h == a:
            return None
        return sp_view_team("final", h, a, by, None, day, names[0], names[1])
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def sp_parse_mlb(data, game_pk: str):
    """MLB Stats API schedule?gamePk=...&hydrate=linescore -> view, or None.
    A postponed game keeps its gamePk: the answer then lists the postponed date AND the make-up date.
    One final entry decides; two final entries are refused; no final entry -> the latest state."""
    try:
        entries, days = [], []
        for d in data["dates"]:
            for g in d["games"]:
                if str(g["gamePk"]) == game_pk:
                    entries.append(g)
                    days.append(str(d["date"]))     # the postponed entry's officialDate is the make-up day
        if not entries:
            return None
        states = []
        for g in entries:
            s = SP_MLB_STATE.get(str(g["status"]["codedGameState"]))
            if s is None:
                return None
            states.append(s)
        finals = [g for g, s in zip(entries, states) if s == "final"]
        if len(finals) > 1:
            return None
        if finals:
            g = finals[0]
            h, a = sp_int(g["teams"]["home"].get("score")), sp_int(g["teams"]["away"].get("score"))
            ls = g.get("linescore") or {}
            inn, sched = sp_int(ls.get("currentInning")), sp_int(ls.get("scheduledInnings") or g.get("scheduledInnings"))
            if h is None or a is None or inn is None or sched is None:
                return None
            by = "extra_innings" if inn > sched else ("shortened" if inn < sched else "regulation")
            return sp_view_team("final", h, a, by, None, str(g["officialDate"]),
                                str(g["teams"]["home"]["team"]["name"]), str(g["teams"]["away"]["team"]["name"]))
        # no final entry: a postponed game with a make-up still to come is not final yet
        last = entries[-1]
        state = "not_final" if "not_final" in states else states[-1]
        return sp_view_team(state, None, None, None, None, days[-1],
                            str(last["teams"]["home"]["team"]["name"]), str(last["teams"]["away"]["team"]["name"]))
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def sp_parse_jolpica(data, season: str, rnd: str):
    """Jolpica (Ergast-compatible) results JSON -> {"state", "day", "race", "winner", "podium", "dsq"} or None.
    No race in the answer (not run yet, or cancelled) -> state not_final."""
    try:
        races = data["MRData"]["RaceTable"]["Races"]
        if not races:
            return {"state": "not_final"}
        if len(races) != 1:
            return None
        r = races[0]
        if str(r["season"]) != season or str(r["round"]) != rnd:
            return None
        ranked, dsq, seen = [], [], set()
        for x in r["Results"]:
            n, pos = sp_int(x["number"]), sp_int(x["position"])
            if n is None or pos is None or n in seen:
                return None
            seen.add(n)
            if str(x["status"]) == "Disqualified" or str(x["positionText"]) == "D":
                dsq.append(n)
            else:
                ranked.append((pos, n))
        ranked.sort()
        if len(ranked) < 3 or [p for p, _ in ranked[:3]] != [1, 2, 3]:
            return None
        podium = [n for _, n in ranked[:3]]
        return {"state": "final", "day": str(r["date"]), "race": str(r["raceName"]), "winner": str(podium[0]),
                "podium": podium, "dsq": sorted(dsq)}
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def sp_parse_openf1(results, sessions, session_key: str):
    """OpenF1 session_result + sessions JSON -> {"state", "day", "winner", "podium", "dsq"} or None."""
    try:
        if not isinstance(sessions, list) or len(sessions) != 1 or str(sessions[0]["session_key"]) != session_key:
            return None
        s = sessions[0]
        if str(s["session_name"]) != "Race":
            return None
        day = str(s["date_start"])[:10]
        if s["is_cancelled"] is True:
            return {"state": "cancelled", "day": day}
        if not isinstance(results, list):
            return None
        if not results:
            return {"state": "not_final", "day": day}
        pos, dsq, seen = {}, [], set()
        for x in results:
            n = sp_int(x["driver_number"])
            if str(x["session_key"]) != session_key or n is None or n in seen:
                return None
            seen.add(n)
            if x["dsq"] is True:
                dsq.append(n)
            elif x["position"] is not None:
                p = sp_int(x["position"])
                if p is None or p in pos:
                    return None
                pos[p] = n
        if not all(i in pos for i in (1, 2, 3)):
            return None
        podium = [pos[1], pos[2], pos[3]]
        return {"state": "final", "day": day, "winner": str(podium[0]), "podium": podium, "dsq": sorted(dsq)}
    except (KeyError, TypeError, IndexError, AttributeError, ValueError):
        return None


def sp_parse_opendota(data, league: str, match_id: str):
    """OpenDota league matches JSON -> view of one match, or None (a match only appears once played)."""
    try:
        if not isinstance(data, list):
            return None
        ms = [m for m in data if str(m["match_id"]) == match_id]
        if len(ms) != 1:
            return {"state": "not_final"} if not ms else None
        m = ms[0]
        if str(m["leagueid"]) != league or not isinstance(m["radiant_win"], bool):
            return None
        rt, dt = sp_int(m["radiant_team_id"]), sp_int(m["dire_team_id"])
        rk, dk, dur, start = (sp_int(m["radiant_score"]), sp_int(m["dire_score"]), sp_int(m["duration"]),
                              sp_int(m["start_time"]))
        if None in (rt, dt, rk, dk, dur, start):
            return None
        day = sp_iso(datetime.fromtimestamp(start, tz=timezone.utc))[:10]
        return {"state": "final", "day": day, "winner": str(rt if m["radiant_win"] else dt),
                "radiant_team_id": rt, "dire_team_id": dt, "radiant_kills": rk, "dire_kills": dk, "duration_s": dur}
    except (KeyError, TypeError, IndexError, AttributeError, ValueError, OverflowError, OSError):
        return None


# ---------------------------------------------------------------- corroboration (pure)

def sp_names(s) -> set:
    """F-S3: words of a team name that identify it (3+ letters, lower case, no filler)."""
    words = re.findall(r"[a-z0-9]+", str(s or "").lower())
    return {w for w in words if len(w) >= 3 and w not in ("the", "fc", "cf", "afc", "club", "united", "city")}


def sp_same_team(a, b) -> bool:
    x, y = sp_names(a), sp_names(b)
    return bool(x & y) or (not x and not y)


SP_COMPARE = {"soccer": ("state", "home", "away", "decided_by", "shootout", "winner"),
              "nhl": ("state", "home", "away", "decided_by", "winner"),
              "mlb": ("state", "home", "away", "winner"),
              "f1": ("state", "day", "winner", "podium", "dsq")}


def sp_combine(spec_parts: list, views: list) -> dict:
    """Views from the sources (in SP_SOURCES order) -> canonical result. None in views -> {} (unknown).
    Agreeing views -> the first (primary) view; disagreeing -> state "disputed" with both views."""
    sport = spec_parts[0]
    if not views or any(v is None for v in views):
        return {}
    base = {"spec": "|".join(spec_parts), "sport": sport, "sources": list(SP_SOURCES[sport][:len(views)])}
    if len(views) > 1:
        keys = SP_COMPARE[sport] if views[0]["state"] == "final" else ("state",)
        if sport == "f1" and views[0]["state"] != "final":
            keys = ("state",)
        if any({k: v.get(k) for k in keys} != {k: views[0].get(k) for k in keys} for v in views[1:]):
            return dict(base, state="disputed", views=views)
        if sport in ("soccer", "mlb") and any(
                not (sp_same_team(v.get("home_team"), views[0].get("home_team"))
                     and sp_same_team(v.get("away_team"), views[0].get("away_team"))) for v in views[1:]):
            return dict(base, state="disputed", views=views)    # F-S3: the ids name different matches
    out = dict(base)
    out.update(views[0])
    if sport == "f1" and len(views) > 1 and "race" not in out and "race" in views[1]:
        out["race"] = views[1]["race"]
    return out


def sp_get(url: str):
    """Non-deterministic GET -> parsed JSON (numbers as text), or None on any transport problem."""
    try:
        r = gl.nondet.web.get(url, headers={"Accept": "application/json", "User-Agent": SP_UA})
        body = r.body or b""
        if int(r.status) != 200 or len(body) > SP_MAX_BODY:
            return None
        return sp_json(body.decode("utf-8", "replace"))
    except Exception:
        return None


def sp_read(spec_parts: list) -> dict:
    """Non-deterministic: one validator's own canonical reading of the event."""
    p, urls = spec_parts, sp_urls("|".join(spec_parts))
    sport = p[0]
    if sport == "soccer":
        views = [sp_parse_espn(sp_get(urls[0]), p[2], "soccer")]
        if views[0] is not None:
            views.append(sp_parse_tsdb(sp_get(urls[1]), p[3], "soccer"))
    elif sport == "nhl":
        views = [sp_parse_nhl(sp_get(urls[0]), p[1], p[3])]
        if views[0] is not None:
            views.append(sp_parse_espn(sp_get(urls[1]), p[2], "nhl"))
    elif sport == "mlb":
        views = [sp_parse_mlb(sp_get(urls[0]), p[1])]
        if views[0] is not None and len(urls) > 1:
            views.append(sp_parse_tsdb(sp_get(urls[1]), p[2], "mlb"))
    elif sport == "f1":
        views = [sp_parse_jolpica(sp_get(urls[0]), p[1], p[2])]
        if views[0] is not None:
            views.append(sp_parse_openf1(sp_get(urls[1]), sp_get(urls[2]), p[3]))
        if None not in views and views[0]["state"] == "not_final" and views[1]["state"] == "cancelled":
            views[0] = {"state": "cancelled", "day": views[1]["day"]}     # no race held, OpenF1 says cancelled
    else:
        views = [sp_parse_opendota(sp_get(urls[0]), p[1], p[2])]
    return sp_combine(p, views)


def event_result(spec, starts_at) -> dict:
    """Consensus result of one fixed event. starts_at is the scheduled start (ISO-8601 UTC); the read
    is refused before starts_at + SP_MARGIN_H[sport] hours (transaction time), before any request.
    Returns the canonical result ({"spec", "sport", "sources", "state", ...}) or {} (unknown)."""
    p = sp_spec(spec)
    ready = sp_settles_from(spec, starts_at)
    if sp_time(gl.message_raw["datetime"]) < ready:
        sp_fail(f"a {p[0]} result is read from {sp_iso(ready)} ({SP_MARGIN_H[p[0]]} h after the start)")

    def read() -> dict:
        return sp_read(p)

    def validator_fn(res) -> bool:
        return isinstance(res, gl.vm.Return) and res.calldata == read()
    r = gl.vm.run_nondet_unsafe(read, validator_fn)
    # F-S1: the official-final window also runs from the day the SOURCES say the event was played
    # (a caller-chosen starts_at alone can be any earlier time).
    if isinstance(r, dict) and r.get("state") == "final" and SP_DAY_RE.fullmatch(str(r.get("day", ""))):
        anchor = sp_time(str(r["day"]) + "T00:00:00Z") + timedelta(days=1, hours=SP_MARGIN_H[p[0]])
        if sp_time(gl.message_raw["datetime"]) < anchor:
            return {}
    return r


def event_outcome(result: dict, min_sources: int = 2) -> str:
    """Pure decision over a result: the winner ("home" | "away" | "draw" | driver number | team id),
    "void:<state>" (postponed, cancelled, abandoned, awarded), "wait" (not final yet),
    "disputed" (sources disagree) or "unknown" (no reading, or fewer sources than required)."""
    if not result:
        return "unknown"
    st = result.get("state")
    if st == "disputed":
        return "disputed"
    if len(result.get("sources") or []) < min_sources:
        return "unknown"
    if st == "final":
        return str(result["winner"])
    if st in SP_VOID_STATES:
        return "void:" + st
    return "wait"
# ======================= glsports v1 - end =======================

MAX_FANS = 100
UNKNOWN = "the sources did not give validators an agreed answer (outage or unreadable data); nothing changed, try again later"


def _amount_from_message() -> int:
    v = int(gl.message.value)
    if v <= 0:
        sp_fail("send the bonus (in GEN) with this call")
    return v


def _choice(sport: str, c) -> str:
    c = str(c or "").strip().lower()
    if sport in ("soccer", "mlb") and c in ("home", "away", "draw"):
        return c
    if sport == "nhl" and c in ("home", "away"):
        return c
    if sport == "f1" and SP_INT_RE.fullmatch(c) and 1 <= int(c) <= 99:
        return str(int(c))
    if sport == "dota2" and SP_INT_RE.fullmatch(c):
        return str(int(c))
    sp_fail({"soccer": "choice must be home, away or draw", "mlb": "choice must be home, away or draw",
             "nhl": "choice must be home or away", "f1": "choice must be a car number 1-99",
             "dota2": "choice must be a team id"}[sport])


def _addr(x, name: str) -> str:
    try:
        return Address(str(x or "").strip()).as_hex.lower()
    except Exception:
        sp_fail(f"{name} must be a 0x address")


@gl.evm.contract_interface
class _Account:
    """An account on the GenLayer chain (sponsor, fan or beneficiary). Sending GEN to it is an
    external message, per the GenLayer value-transfer docs."""
    class View:
        pass

    class Write:
        pass


class FanPool(gl.Contract):
    pools: TreeMap[str, str]       # pool id -> json pool
    results: TreeMap[str, str]     # canonical spec -> json FINAL result (stored once, never re-read)
    next_id: u256

    def __init__(self):
        self.next_id = u256(1)

    # ------------------------------------------------------------ helpers

    def _now(self) -> datetime:
        return sp_time(gl.message_raw["datetime"])

    def _load(self, pool_id: int) -> dict:
        k = str(int(pool_id))
        if k not in self.pools:
            sp_fail("no such pool")
        return json.loads(self.pools[k])

    def _save(self, pool_id: int, p: dict) -> None:
        self.pools[str(int(pool_id))] = json.dumps(p, sort_keys=True)

    def _pay(self, to: str, amount: int) -> None:
        if amount > 0:
            _Account(Address(to)).emit_transfer(value=u256(amount))

    def _result(self, spec: str, starts_at: str) -> dict:
        if spec in self.results:
            return json.loads(self.results[spec])
        r = event_result(spec, starts_at)
        if r and r.get("state") == "final":
            self.results[spec] = json.dumps(r, sort_keys=True)
        return r

    def _new(self, kind: str, spec, starts_at, play_by, void_after, min_sources, extra: dict) -> int:
        canon = sp_canon(spec)
        sport = canon.split("|")[0]
        st, pb, va = sp_when(starts_at, "starts_at"), sp_when(play_by, "play_by"), sp_when(void_after, "void_after")
        if pb < st:
            sp_fail("play_by must not be before starts_at")
        if va <= pb + timedelta(hours=SP_MARGIN_H[sport]):
            sp_fail(f"void_after must be later than play_by + {SP_MARGIN_H[sport]} h")
        n = len(SP_SOURCES[sport])
        if isinstance(min_sources, bool) or not isinstance(min_sources, int) or not (1 <= min_sources <= n):
            sp_fail(f"min_sources must be 1-{n} for {sport}")
        if canon.startswith("mlb|") and canon.endswith("|-") and min_sources > 1:
            sp_fail("an MLB spec without a TheSportsDB id has one source; set min_sources to 1")
        pid = int(self.next_id)
        self.next_id = u256(pid + 1)
        p = {"kind": kind, "sponsor": gl.message.sender_address.as_hex.lower(), "spec": canon, "sport": sport,
             "starts_at": sp_iso(st), "play_by": sp_iso(pb), "void_after": sp_iso(va), "min_sources": min_sources,
             "settles_from": sp_iso(sp_settles_from(canon, starts_at)), "bonus": _amount_from_message(),
             "state": "open", "picks": {}}
        p.update(extra)
        self._save(pid, p)
        return pid

    # ------------------------------------------------------------ pools

    @gl.public.write.payable
    def create_pool(self, spec: str, starts_at: str, play_by: str, void_after: str, min_sources: int,
                    picks_close: str) -> int:
        pc = sp_when(picks_close, "picks_close")
        if pc >= sp_when(void_after, "void_after"):
            sp_fail("picks_close must be before void_after")
        return self._new("picks", spec, starts_at, play_by, void_after, min_sources, {"picks_close": sp_iso(pc)})

    @gl.public.write.payable
    def create_bonus(self, spec: str, starts_at: str, play_by: str, void_after: str, min_sources: int,
                     beneficiary: str, choice: str) -> int:
        sport = sp_canon(spec).split("|")[0]
        return self._new("bonus", spec, starts_at, play_by, void_after, min_sources,
                         {"beneficiary": _addr(beneficiary, "beneficiary"), "choice": _choice(sport, choice)})

    @gl.public.write
    def pick(self, pool_id: int, choice: str) -> dict:
        p = self._load(pool_id)
        if p["kind"] != "picks" or p["state"] != "open":
            sp_fail("this pool does not take picks")
        if self._now() >= sp_time(p["picks_close"]):
            sp_fail("picks closed at " + p["picks_close"])
        who = gl.message.sender_address.as_hex.lower()
        if who not in p["picks"] and len(p["picks"]) >= MAX_FANS:
            sp_fail(f"this pool is full ({MAX_FANS} fans)")
        p["picks"][who] = _choice(p["sport"], choice)
        self._save(pool_id, p)
        return {"pool": int(pool_id), "fan": who, "choice": p["picks"][who], "fans": len(p["picks"])}

    def _void(self, pool_id: int, p: dict, reason: str) -> dict:
        p["state"], p["void_reason"] = "void", reason
        self._save(pool_id, p)
        self._pay(p["sponsor"], p["bonus"])
        return p

    @gl.public.write
    def settle(self, pool_id: int) -> dict:
        p = self._load(pool_id)
        if p["state"] != "open":
            sp_fail("pool is " + p["state"])
        if p["kind"] == "picks" and self._now() < sp_time(p["picks_close"]):
            sp_fail("picks are open until " + p["picks_close"] + "; settle after that")
        r = self._result(p["spec"], p["starts_at"])
        out = event_outcome(r, p["min_sources"])
        now = self._now()
        deadline = sp_time(p["play_by"]) + timedelta(hours=SP_MARGIN_H[p["sport"]])
        if out == "unknown":
            if r and len(r.get("sources") or []) < p["min_sources"]:
                sp_fail(f"this pool needs {p['min_sources']} sources; the reading has {len(r['sources'])}")
            sp_fail(UNKNOWN)
        if out == "disputed":
            sp_fail("the sources disagree about this event: " + json.dumps(r["views"], sort_keys=True)[:600]
                    + "; nothing changed. If it is never resolved, void() returns the bonus after " + p["void_after"])
        if out in ("wait", "void:postponed"):
            if now < deadline:
                sp_fail(f"the event is {r['state']}; waiting for it to be played by {p['play_by']} "
                        f"(the pool can be voided from {sp_iso(deadline)})")
            p["result"] = {"state": r["state"]}
            return self._void(pool_id, p, f"{r['state']}: not played by play_by")
        p["result"] = {k: r[k] for k in r if k not in ("views",)}
        if out.startswith("void:"):
            return self._void(pool_id, p, out[5:])
        if r["day"] > p["play_by"][:10]:
            return self._void(pool_id, p, f"played on {r['day']}, after play_by")
        p["outcome"] = out
        p["state"] = "settled"
        if p["kind"] == "bonus":
            won = out == p["choice"]
            p["paid_to"] = "beneficiary" if won else "sponsor"
            self._save(pool_id, p)
            self._pay(p["beneficiary"] if won else p["sponsor"], p["bonus"])
            return p
        winners = sorted(a for a, c in p["picks"].items() if c == out)
        share = p["bonus"] // len(winners) if winners else 0
        p["winners"], p["share"] = winners, share
        self._save(pool_id, p)
        for a in winners:
            self._pay(a, share)
        self._pay(p["sponsor"], p["bonus"] - share * len(winners))
        return p

    @gl.public.write
    def void(self, pool_id: int) -> dict:
        p = self._load(pool_id)
        if p["state"] != "open":
            sp_fail("pool is " + p["state"])
        if self._now() < sp_time(p["void_after"]):
            sp_fail("a pool can be voided after " + p["void_after"])
        return self._void(pool_id, p, "void_after passed without a settlement")

    @gl.public.view
    def pool(self, pool_id: int) -> dict:
        k = str(int(pool_id))
        return json.loads(self.pools[k]) if k in self.pools else {}

    @gl.public.view
    def pool_count(self) -> int:
        return int(self.next_id) - 1

    # ------------------------------------------------------------ results

    @gl.public.write
    def record_result(self, spec: str, starts_at: str) -> dict:
        r = self._result(sp_canon(spec), sp_iso(sp_when(starts_at, "starts_at")))
        if not r:
            sp_fail(UNKNOWN)
        return r

    @gl.public.view
    def result(self, spec: str) -> dict:
        k = sp_canon(spec)
        return json.loads(self.results[k]) if k in self.results else {}
