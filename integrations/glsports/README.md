# glsports: official final results for GenLayer Intelligent Contracts, including the ones that change after the whistle

**At the 2024 Belgian Grand Prix, George Russell crossed the line first. Hours later the stewards
disqualified him (his car was underweight) and Lewis Hamilton was declared the winner.** A contract
that pays on "who won" and reads the result at the chequered flag pays the wrong person. glsports
waits out each sport's official-final window, reads two independent sources, and in the live
studionet run below the validators agreed that car 44 won and that car 63 was disqualified: the fan
who picked Russell got nothing, the fan who picked Hamilton got the sponsor's bonus.

Sports results look like the easiest data an oracle can read. They are not. Results are **overturned**
(disqualifications, awarded games), games are **postponed** and replayed under the same id, matches
go to **extra time and penalties**, and free sources sometimes **contradict themselves or each other**.
glsports is a small, dependency-free library that turns one fixed event into one canonical,
consensus-safe answer with an explicit state, never a guess:

```python
event_result("soccer|fifa.world|633850|1666948|2022-12-18", "2022-12-18T15:00:00Z")   # ESPN + TheSportsDB
# {"state": "final", "home": 3, "away": 3, "decided_by": "penalties", "shootout": [4, 2], "winner": "home",
#  "home_team": "Argentina", "away_team": "France", "sources": ["espn", "thesportsdb"], ...}
event_result("f1|2024|14|9574", "2024-07-28T13:00:00Z")                               # Jolpica + OpenF1
# {"state": "final", "race": "Belgian Grand Prix", "winner": "44", "podium": [44, 81, 16], "dsq": [63], ...}
event_result("mlb|745848|1924082", "2024-03-28T17:10:00Z")                            # MLB Stats API + TheSportsDB
# {"state": "final", "day": "2024-03-29", "home": 1, "away": 3, "winner": "away", ...}  rained out the day before
event_outcome(result, min_sources=2)   # "home" | "44" | "void:postponed" | "wait" | "disputed" | "unknown"
```

It ships with an example contract, **FanPool**: a sponsor puts up a bonus, fans make **free** picks
(no entry fee, no stake, no odds, no house), and after the official result the bonus is split among
the fans who were right; or a **sponsorship bonus** that pays an athlete's or team's account only
if the official result says so. Postponed, cancelled, abandoned and forfeited events void the pool
and the bonus goes back to the sponsor. This is a promotion mechanic, not a betting product, and
nothing here is betting advice.

Status: `genvm-lint check` passes (lint and validation, FanPool: 9 methods). Tests: **207 passed**
(GenVM v0.2.16 SDK, genlayer-test 0.29.2) on 35 real API answers captured through studionet
validators. Deployed and exercised on studionet with 31 transactions, all decided `MAJORITY_AGREE`:
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

## The events replayed live

All real, all finished. Each row is a pool or bonus on studionet, settled by validators that fetched
both sources themselves.

| Event | Why it is hard | Sources (both agreed) | Live result |
|---|---|---|---|
| **2024 Belgian GP** (F1 2024 round 14, OpenF1 session 9574) | **Overturned.** Russell finished 0.526 s ahead of Hamilton (OpenF1 race times 4797.040 s and 4797.566 s), then was disqualified. Jolpica writes this DSQ as `positionText "20"`, status `Disqualified` | Jolpica + OpenF1: winner 44, podium 44-81-16, DSQ [63] | fan who picked **44** paid; fan who picked 63 not |
| **2025 Las Vegas GP** (2025 round 22, session 9858) | **Overturned, twice.** Norris (2nd on the road) and Piastri both disqualified after the race (Jolpica: `positionText "D"`) | winner 1, podium 1-63-12, DSQ [4, 81] | sponsorship bonus on car 4 went **back to the sponsor** |
| **2022 World Cup final** (ESPN 633850, TheSportsDB 1666948) | **Extra time and penalties.** 3-3 after 120 minutes, 4-2 on penalties. ESPN says `STATUS_FINAL_PEN` + `shootoutScore`; TheSportsDB says `AP` + `intHomeScoreExtra` | 3-3, penalties 4-2, winner home (Argentina) | fan who picked Argentina paid |
| **MLB Brewers at Mets**, opening day 2024 (gamePk 745848, TheSportsDB 1924082) | **Postponed, same id.** Rained out on 28 March, played 29 March under the same gamePk: the MLB answer lists the game twice, `Postponed` and `Final`. TheSportsDB silently moved its record to the 29th | 3-1 Brewers, played 2024-03-29 | pool with `play_by` 31 March: Brewers picker paid. Bonus with `play_by` 28 March: **void**, played too late |
| **NHL Islanders at Rangers**, 13 Apr 2024 (NHL 2023021270, ESPN 401560497) | **Shootout.** Both sources count the shootout goal in the final score (3-2); both say how it ended (`SO`, `Final/SO`) | 3-2 home, decided by shootout | sponsorship bonus to the athlete account paid |
| **NHL Coyotes at Canucks**, 10 Apr 2024 (NHL 2023021254, ESPN 401560481) | **Overtime** | 4-3 away, overtime | nobody picked Arizona: bonus back to the sponsor |
| **Dota 2, TI 2023 grand final game** (OpenDota league 15728, match 7406531302) | **One source only** (no key-free second source exists) | OpenDota: Team Spirit (7119388) won, 36-32 kills | paid, because that pool explicitly set `min_sources` 1 |
| World Cup final with a **wrong second id** (TheSportsDB 1580024, Burgos v Huesca) | **Sources disagree** (here because the identifiers do not name the same match) | ESPN 3-3 pens v TheSportsDB 1-1 | **refused** as `disputed` by consensus, then voided after `void_after` |

The numbers in this table are what the validators read on chain (see [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md)),
not figures typed in by hand.

[1] Motorsport Week, [FIA confirms shortened deadline on F1 right of review requests](https://www.motorsportweek.com/2023/12/20/fia-confirms-shortened-deadline-on-f1-right-of-review-requests/)
("expires after 96 hours from the end of the competition concerned", previously 14 days).
[2] TheSportsDB, [API documentation](https://www.thesportsdb.com/docs/api) (free key `123`, v1 only, 30 requests a minute).

## Quick start (5 minutes)

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit && cd clarke-validator-kit/integrations/glsports
pip install -r requirements-dev.txt
python build.py && python -m pytest                     # 207 passed, no network needed
genvm-lint check contracts/fan_pool.py                  # lint + validation passed
```

Use it in your own contract: copy `glsports.py` next to your source, put `# @@GLSPORTS@@` under the
imports, and inline it with `build.py` (GenVM contracts deploy as one file).

```python
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *

import json
import re
from datetime import datetime, timedelta, timezone

# @@GLSPORTS@@


class WhoWon(gl.Contract):
    winner: str

    def __init__(self):
        self.winner = ""

    @gl.public.write
    def check(self, spec: str, starts_at: str) -> str:
        out = event_outcome(event_result(spec, starts_at))     # two sources, agreed exactly
        if out in ("unknown", "disputed", "wait"):
            raise gl.vm.UserError("[EXPECTED] no agreed official result yet: " + out)
        self.winner = out                                      # or "void:postponed", "void:abandoned", ...
        return out
```

`check("f1|2024|14|9574", "2024-07-28T13:00:00Z")` returns `"44"`.

Deploy the example on studionet and replay the events: `python scripts/live_run.py` (needs
`genlayer-py` 0.19 or newer; it creates four throw-away keys outside the repository).

## The consensus problems, and what glsports does

A leader and several validators each fetch the result themselves, seconds or minutes apart. For
sports data that is harder than it looks:

| Problem | What glsports does |
|---|---|
| **Results change after the event.** F1 stewards disqualified the first car across the line in Belgium 2024 and two cars in Las Vegas 2025 after the race; football bodies award forfeits; baseball suspends and resumes | **Official-final timing.** A result is read only after the scheduled start plus a per-sport margin, measured with the transaction's own time so every validator applies the same cut-off, and checked before any request: **F1 96 h** (since 2024 a right-of-review petition must be lodged within 96 hours of the end of the competition [1]), **football 72 h**, **NHL, MLB and Dota 2 24 h**. Live: an F1 read 1 h after the start was refused |
| **Postponed games keep their id.** MLB's gamePk 745848 is listed twice in one answer: `Postponed` (28 Mar) and `Final` (29 Mar), and MLB stamps the postponed entry with the make-up day as its `officialDate` | **One final entry decides; two are refused.** No final entry: `postponed` (or `not_final` if a make-up is scheduled). The result carries the day it was actually played, and a pool's `play_by` decides whether a late make-up still counts (live: one pool paid, one voided on the same game) |
| **Extra time, penalties, overtime, shootouts** are written differently by each source (ESPN `STATUS_FINAL_PEN` + `shootoutScore`; TheSportsDB `AP` + `intHomeScoreExtra`; NHL `lastPeriodType: SO`; ESPN `Final/SO`) | Every result says **how it was decided** (`regulation`, `extra_time`, `penalties`, `overtime`, `shootout`, `extra_innings`, `shortened`) and the score after play; the shootout separately. The sources must agree on that too, where both report it |
| **Status words nobody planned for** | **Closed vocabularies.** Each source's status words are mapped to `final`, `postponed`, `cancelled`, `abandoned`, `awarded` (forfeit) or `not_final`. Any other word is refused (`{}`), never guessed |
| **A source contradicts itself.** Captured: TheSportsDB lists an ECHL game as finished (`FT`) **and** postponed (`strPostponed: "yes"`). ESPN's per-team `winner` flag could disagree with its own score | Contradictory records are refused. ESPN's winner flag must match the score and shootout |
| **Two sources, two different stories** (one lagging, a data error, or ids that do not name the same event) | **`disputed` is a first-class, agreed answer.** If the sources differ on state, score, winner or how it ended, every validator produces the same canonical record of both views, and the contract refuses to pay with both views in the message. Live: the wrong-id pool. A source that is merely **down** gives `{}` (unknown) instead, because a dispute must be reproducible |
| **Different validators could ask about different events** | **Fixed identifiers, one per source**, in a canonical spec string; integers only; each parser re-checks the id (and season, round, session, league, game day) inside the payload. F1 also checks that Jolpica's race day equals OpenF1's session day, so a round number and a session key cannot silently name two races. The tests assert the library builds byte-for-byte the URLs that were captured |
| **Floats** (OpenF1 points are `25.0`, times `4797.566`) | **No floats.** JSON numbers are kept as text and only integers are read; points and lap times are never used |
| A leader could claim "unknown" or "disputed" to block a payout | Validators redo the whole read and compare the canonical dict with strict equality; a validator that reads an agreeing final result rejects the leader's `{}` (tested) |
| One source only (Dota 2) | The result lists its `sources`; `event_outcome(result, min_sources)` returns `unknown` if there are fewer than the contract demands. FanPool defaults to 2; a Dota 2 pool must opt in to 1 |

Three kinds of answer, never a guess: **a winner** settles; **void** (postponed past `play_by`,
cancelled, abandoned, awarded, or played after `play_by`) returns the bonus; **wait / disputed /
unknown** reverts with nothing changed, and `void()` returns the bonus if a pool can never be settled.

## API

| Function | Returns |
|---|---|
| `event_result(spec, starts_at)` | canonical result `{"spec", "sport", "sources", "state", ...}`, or `{}` (unknown). Refused (`[EXPECTED]`) before `starts_at` + the sport's margin |
| `event_outcome(result, min_sources=2)` | `"<winner>"`, `"void:<state>"`, `"wait"`, `"disputed"` or `"unknown"` (pure, no web) |
| `sp_urls(spec)`, `sp_canon(spec)`, `sp_settles_from(spec, starts_at)` | the exact URLs fetched, the canonical spec, the first readable moment |

Specs (one fixed identifier per source):

| Sport | Spec | Source 1 | Source 2 |
|---|---|---|---|
| football | `soccer\|<espn league>\|<espn event id>\|<thesportsdb event id>\|<espn scoreboard day>` | ESPN site API scoreboard (`site.api.espn.com`) | TheSportsDB `lookupevent` |
| NHL | `nhl\|<nhl game id>\|<espn event id>\|<game day>` | NHL.com `api-web.nhle.com/v1/score/{day}` | ESPN NHL scoreboard |
| MLB | `mlb\|<gamePk>\|<thesportsdb event id or ->` | MLB Stats API `schedule?gamePk=…&hydrate=linescore` | TheSportsDB `lookupevent` |
| Formula 1 | `f1\|<season>\|<round>\|<OpenF1 session_key>` | Jolpica (Ergast-compatible) `results.json` | OpenF1 `session_result` + `sessions` |
| Dota 2 | `dota2\|<league id>\|<match id>` | OpenDota `leagues/{id}/matches` | (none) |

Result fields. Team sports, when final: `home`, `away` (score after play, shootout goals included
in the NHL as the league counts them), `decided_by`, `shootout` (`[home, away]` for football
penalties, else `null`), `winner` (`home` / `away` / `draw`), `day` (UTC day played, from source 1),
`home_team`, `away_team`. F1: `race`, `day`, `winner` (car number as text), `podium` (three car
numbers), `dsq` (sorted car numbers). Dota 2: `winner` (team id as text), `radiant_team_id`,
`dire_team_id`, `radiant_kills`, `dire_kills`, `duration_s`, `day`. Disputed: `views`, one per source.

Pure helpers you can reuse or test: `sp_int`, `sp_json`, `sp_winner`, `sp_spec`, `sp_parse_espn`,
`sp_parse_tsdb`, `sp_parse_nhl`, `sp_parse_mlb`, `sp_parse_jolpica`, `sp_parse_openf1`,
`sp_parse_opendota`, `sp_combine`.

### Sources checked from GenVM

Every candidate was fetched from a studionet probe contract (`docs/live/probe_contract.py`, driven by `scripts/probe.py`, 4 probe
transactions listed in `tests/captured.json` and [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md))
before it was used. Captured bodies are checked against the SHA-256 the validators computed.

| Source | Key-free | From GenVM | Terms, as we read them | Used |
|---|---|---|---|---|
| ESPN site API (`site.api.espn.com`) | yes | 200 | Undocumented, unofficial public JSON used by ESPN's own site; no published API terms. Fine for a demo; a commercial product should license data | **yes**, football source 1, NHL source 2 |
| TheSportsDB v1 (`thesportsdb.com/api/v1/json/123/`) | **free public key `123`**, the same for everyone, published in its docs [2] (not an account key) | 200 | "A free API that anyone can use", 30 requests a minute [2]; crowd-sourced data (records show `strLocked: "unlocked"`); the free tier caps list endpoints at a few rows, so only `lookupevent` by id is used | **yes**, football and MLB source 2 |
| NHL.com (`api-web.nhle.com`) | yes | 200 | The league's own public web API, undocumented | **yes**, NHL source 1 |
| MLB Stats API (`statsapi.mlb.com`) | yes | 200 | Every answer carries "Copyright 2026 MLB Advanced Media, L.P. Use of any content on this page acknowledges agreement to the terms posted here" (`gdx.mlb.com/components/copyright.txt`) | **yes**, MLB source 1 |
| Jolpica F1 (`api.jolpi.ca`, Ergast successor) | yes | 200 | Open community API, rate limits published | **yes**, F1 source 1 |
| OpenF1 (`api.openf1.org`) | yes, for historical data | 200 | Unofficial, free for historical data; live data needs a paid account (not used) | **yes**, F1 source 2 |
| OpenDota (`api.opendota.com`) | yes (free tier, rate-limited) | 200 | Free tier without key | **yes**, Dota 2 (single source) |
| openfootball `worldcup.json` (GitHub raw) | yes | 200 | Public domain (CC0) | not used: no event ids to fix a match to, and the 2022 file lacks the score detail the others give |
| NBA CDN (`cdn.nba.com` liveData) | yes | **403** | | **dropped**: refuses GenVM |
| football-data.org v4 | **no** | **403** "check your subscription" | | **dropped**: needs a key |

## FanPool (example contract, `src/fan_pool.py`)

* `create_pool(spec, starts_at, play_by, void_after, min_sources, picks_close)`, payable: the sponsor locks the GEN sent as the bonus
* `create_bonus(spec, starts_at, play_by, void_after, min_sources, beneficiary, choice)`, payable: pays the beneficiary if the result is `choice`, else back to the sponsor
* `pick(pool_id, choice)`: free, one pick per address (changeable) until `picks_close`, at most 100 fans per pool. Choices: football and MLB `home` / `away` / `draw`, NHL `home` / `away`, F1 a car number, Dota 2 a team id
* `settle(pool_id)`: anyone, after `picks_close` and from start + margin. Winner: the bonus is split equally among correct picks (the integer remainder and a bonus nobody won go back to the sponsor). Void cases return the bonus. Wait, disputed and unknown revert with the reason
* `void(pool_id)`: after `void_after`, a pool that was never settled returns the bonus
* `record_result(spec, starts_at)`, `result(spec)`: final results are stored once per spec and reused by every pool on that event (only `final` is stored: a postponed game can still be played)
* GEN moves with external transfer messages through a `gl.evm.contract_interface`, the pattern [glevm](../glevm) found works on studionet

A note on the demo: the live run replays **finished** events, so picks closed after the games had
been played (`picks_close` in December 2026). A real pool closes picks at the start; the contract does
not force it, so the replay is possible.

## How this differs from existing kit work

The kit's other readers ([glfx](../glfx), [gledgar](../gledgar), [glsat](../glsat), [glfeeds](../glfeeds), [glgov](../glgov))
read **numbers that only ever get more final**: a rate, a filing, a rainfall total. Their
consensus problem is "make validators compute the same number". glsports' problem is different:
**the answer can flip.** A winner becomes a disqualified driver, a game id becomes two games, a
fixture becomes void. What is new here:

* **An event-state machine** (`final`, `postponed`, `cancelled`, `abandoned`, `awarded`, `not_final`, `disputed`) with closed vocabularies per source, and a contract that maps each state to pay, void or wait. No other kit item has postponement, forfeit or replay semantics.
* **Official-final timing per sport**, chosen from how each sport overturns results, instead of a data-lag rule.
* **Identity corroboration**, not just value corroboration: every source carries its own id for the same event, and the payload must prove it is that event (season, round, session day, game day). A mismatch surfaces as `disputed`, shown live.
* **`disputed` as an agreed, reproducible answer**, distinct from "a source is down" (`{}`), so a contract can tell "the world disagrees" from "the network failed".
* **A non-financial payout model**: free-to-enter fan pools and sponsorship bonuses, with play-by deadlines.

What it shares with them, plainly: the kit's house pattern (inline library, `run_nondet_unsafe` with
a strict-equality validator, `[EXPECTED]` errors, captured payloads, a resumable live run). That is
deliberate: it is how the kit makes web reads safe. The sources, parsers, states and contract are new.

## Tests (`tests/test_glsports.py`, 207)

* **Real answers:** 35 HTTP answers captured on 4 Dec 2026 through the studionet probe contract, in `tests/captured.json` (URL, status, length, SHA-256, probe transaction; large bodies gzipped in `tests/fixtures/`), including the two refusals (NBA CDN 403, football-data.org 403)
* **Captured data (29):** every answer used is complete and matches the hash the validators computed; the library builds exactly the captured URLs for all nine demo specs
* **Exact values and identifiers (47):** integer parsing, winner rule, spec canonicalisation and 13 refused specs, per-sport margins
* **The real events (10):** the nine demo events end to end, MLB's double listing, Jolpica's two ways of writing a DSQ, OpenF1's race times showing Russell crossed first
* **Edge cases and malformed data (71):** every status word to its state; unknown words refused; 26 malformed or contradictory payload variants refused, and the real TheSportsDB `FT` + postponed record; postponed-only, make-up-scheduled and double-final MLB answers; extra innings and shortened games; NHL postponed and cancelled; a lagging source and an un-overturned F1 result become `disputed`; cancelled and not-yet-run F1 races; any source down is unknown
* **Outcome rule (9)**
* **Contract, results (11, direct mode with the captured answers):** a final result is stored once and reused; a validator with the same data agrees; a validator that does not see the DSQ, or has a source down, disagrees; a leader's `{}` is rejected by a validator that can read; disputes are returned, not stored; the margin is refused before any request and its boundary is exact
* **Contract, pools (30):** the World Cup bonus split among two fans with the remainder to the sponsor; Hamilton pickers paid, Russell pickers not; nobody right; postponed game played in time pays, played late voids; still postponed waits then voids; abandoned, cancelled and forfeit void; sponsorship bonus paid and returned; single-source rules; dispute reverts then voids; outage reverts and a later settle pays; two pools share one stored result; pick, choice and create rules

```
python build.py && python -m pytest                   # 207 passed
genvm-lint check contracts/fan_pool.py                # lint + validation passed
```

## Live evidence

FanPool was deployed to GenLayer studionet on 4 Dec 2026 and sent **31 transactions** from three
throw-away accounts (sponsor and two fans; a fourth, the athlete, only received), with the validators
fetching ESPN, TheSportsDB, NHL.com, the MLB Stats API, Jolpica, OpenF1 and OpenDota themselves. All
31 were decided `MAJORITY_AGREE`; one validator disagreed once (on the Las Vegas settlement, reason not
in the receipt). Six pools and three bonuses ended exactly as in the table above: 5 GEN of test bonus
went to the fans and the athlete who were right, 4 GEN went back to the sponsor (a disqualified
driver, a game played after its deadline, a pool nobody won, and the disputed pool voided). The three
rollbacks were all intended: the disputed settle, a second settle, and an NHL read 1 h after its start
(refused by the 24 h margin before any request). One step meant as a refusal was instead answered from
storage, because that result was already final on chain; the evidence file says so. The seven
results stored on chain are equal, field for field, to what the library computes from the answers
captured independently through the probe. Before the run, 4 probe transactions (plus the probe's
deploy) checked every source from GenVM: 36 studionet transactions in all. Contract address, every
transaction hash, returned values, stored results and balances: [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md);
raw record `docs/live/run.json`.

## Limits

* **"Official" has no single meaning.** The margins are this library's choice. F1's 96 h matches the right-of-review deadline, but stewards may extend it by 24 h [1] and an appeal to the FIA court can take longer; football forfeits for an ineligible player can come weeks later. A result stored after the margin is final for the contract even if a sporting body changes it later.
* **Free sources, no service guarantee.** ESPN's and NHL.com's APIs are undocumented and can change shape without notice (glsports then answers `{}`, it does not guess). TheSportsDB's records are crowd-edited and its free tier is rate-limited; MLB's answers point to MLB's own terms. A real product should license data.
* **Two sources are not always independent.** ESPN and TheSportsDB may share upstream feeds; Jolpica and OpenF1 both ultimately reflect the FIA classification. Agreement is evidence that nobody mistyped, not proof.
* **Dota 2 has one source.** There is no key-free second source (Valve's Web API and STRATZ need keys). Pools must opt in with `min_sources` 1.
* **Team identity is by position, not by name.** Sources must agree on which side is home; a neutral-venue game listed the other way round by one source comes out `disputed`, never paid the wrong way, but it does not settle until fixed.
* **Not exercised live:** postponed-and-never-played, abandoned, cancelled and forfeited events (real captured data had none, so these are tested on edited copies of real answers); a lagging source; a source outage; a disagreeing validator. Which endpoints each validator reached was not recorded.
* **Studionet only.** Not deployed on a testnet or mainnet. SDK: written and tested against the GenVM v0.2.16 Python SDK. GEN here is studionet test GEN.

MIT licensed.
