# glgov: settle contracts on official statistics, including their revisions, for GenLayer Intelligent Contracts

**Official statistics are not facts, they are releases: a number is published, then revised, re-based or
sometimes never published at all. glgov is the first library in this kit that lets an Intelligent
Contract say *which* release it settles on ("first published" or "as published on day X") and have
GenLayer validators prove that choice from the agency's own records.** On studionet a CPI-indexed
payment paid out exactly `1 GEN x 324.800 / 315.301` from the US Bureau of Labor Statistics;
a euro-area inflation clause settled on the ECB's *first* publication of October 2022's 10.6% (dated
2022-11-17T10:13:03Z by the ECB itself); and a euro-area unemployment clause asking for a first release
the ECB no longer holds was refused by consensus and later voided, instead of settling on a revised
number.
Eleven clauses, 25 transactions, all decided `MAJORITY_AGREE`; the payee's balance rose by exactly the
6.048714128350051627 GEN the clauses owed.

```python
stat("ecb:ICP/M.U2.N.000000.4.ANR", "2022-10", "2026-12-01")      # euro-area HICP inflation
# {"found": True, "value_e6": 10600000, "first_e6": 10600000, "first_published": "2022-11-17T10:13:03Z",
#  "vintage": "2022-11-17T10:13:03Z", "vintages": 1, ...}
stat("ecb:ICP/M.U2.N.000000.4.ANR", "2022-10", "2022-11-16")      # the day before it was published
# {}  -> unknown: not public yet on that day, never "no"
stat("bls:CUUR0000SA0", "2025-10", "2026-12-01")                  # US CPI-U, October 2025
# {"found": False, "status": "unavailable", "footnotes": "X"}     # BLS: never collected (2025 shutdown)
stat("bls:CES0000000001", "2026-10", "2026-12-01")                # US payrolls
# {"found": True, "value_e6": 159215000000, "preliminary": True, "footnotes": "P", ...}  -> never settles
stat("statcan:2062815", "2024-01", "2026-12-01")                  # Canada unemployment rate
# {"found": True, "value_e6": 5700000, "first_e6": None, "vintage": "2026-01-26T08:30", ...}  revised in 2026
```

Status: `genvm-lint check` passes (lint and validation, IndexedClauses: 8 methods). Tests: **220
passed** (GenVM v0.2.16 SDK, genlayer-test 0.29.2), on 56 real HTTP answers captured through a studionet
probe contract. Live on studionet: [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

## The problem only this solves: which release?

Every contract that pays on an economic statistic has to answer a question that price feeds and
weather data never raise: *the number as first published, or as it reads today?* Both are legitimate
(an inflation-linked bond uses the first release of non-seasonally-adjusted CPI precisely because it is
never revised; a research bet may want the latest benchmark), but they are different numbers, and on
GenLayer the gap is a consensus hazard:

| What happens to official statistics | Why it breaks naive consensus | What glgov does |
|---|---|---|
| **Revisions.** Seasonally adjusted series are revised every year (BLS re-estimated January 2026 unemployment with new population controls; Statistics Canada re-released 2024 labour-force data on 26 Jan 2026) | A leader reading before a revision and a validator after it disagree; worse, a contract settled "on CPI" does not say which CPI | Every reading carries `value_e6` and, where the agency's own records prove it, `first_e6`. The contract chooses `basis = "first"` or `"latest"` when the clause is written |
| **Publication history exists, but only at one agency.** The ECB Data Portal serves every past version of a series with its `validFrom` time (`includeHistory=true`); BLS, the World Bank and StatCan serve only the current figure | Without history, "first release" cannot be checked by a validator who reads later | ECB: `first` = earliest version, `latest` = the version valid on `as_of`. Both are fixed history, so **a revision published after `as_of` cannot change the agreed answer** (tested). StatCan: each value carries its release time, so a value released within 120 days of the period end was provably never revised after that. BLS, World Bank: the contract stores the first agreed reading once and every clause settles on it |
| **History can be dropped.** The ECB re-loaded its euro-area unemployment series on 23 Jan 2026; for January 2024 it now holds only that version (6.6%), not the 2024 first release | A library that called the earliest held version "first" would settle on a revised number | `first_e6` is given only if the earliest held version is dated within 120 days of the period end; otherwise `basis = "first"` is **unknown** (live: refused, then voided) |
| **Release calendars.** A figure appears at 08:30 or 10:00 local time on a scheduled day | A leader can see it and a validator a second earlier not | "Not published (yet)" is **unknown, never "no"**: a missing period, the ECB's empty 200, a World Bank `null` cell, StatCan's `[]` all revert. The race can delay a settlement, never flip it. `as_of` must be 2 days before the transaction's own date |
| **Numbers that will never exist.** BLS did not collect October 2025 prices (2025 lapse in appropriations) and publishes `"-"` with footnote `X` | Treating "no number" as 0, or as "condition not met", pays the wrong side | `{"found": False, "status": "unavailable"}`: a definitive answer **stated by the agency**, and the clause is **void** (deposit returned), a fourth outcome next to yes / no / unknown |
| **Preliminary figures.** BLS payrolls carry footnote `P` for two months | Settling on a preliminary number settles on a value the agency has announced it will change | A preliminary reading is stored (it is the agreed fact) but can never settle a clause |
| **Throttled or key-walled answers that look fine.** BLS v1 answers `REQUEST_NOT_PROCESSED` with HTTP 200 once a daily limit is hit; the Census API answers HTTP **200** with an HTML "Missing Key" page | A parser that trusts the status code turns a refusal into "no data" | Every answer is parsed against the series, period and shape asked; anything else is unknown. Only the agency's own explicit "does not exist" answers become `found: False` |
| JSON floats (`2.94952520485207`, `0.7035844779048395`) | Float rounding can differ | Numbers parsed as text and scaled to integers x1e6 by hand; indexation is integer arithmetic |

## How this differs from existing kit work

* **[glfx](../glfx)** reads ECB *exchange-rate* fixings and World Bank indicators. Overlap, stated
  plainly: glgov's World Bank adapter reads the same API as glfx's `wb_indicator`. glgov adds it only so
  one `stat()` call and one revision rule cover four agencies; if you need only World Bank data, glfx
  is enough. What glfx does not do, and glgov does: publication **history** (it never asks the ECB for
  past versions), first-release proof, BLS (POST per year, `"-"`/`P` footnotes), Statistics Canada
  release times, and a void outcome for figures the agency says do not exist. FX fixings are never
  revised, so glfx has no revision problem to solve; glgov is about exactly that problem.
* **[gledgar](../gledgar)** also returns "as first reported" and "as last reported", but for company
  filings, where each restatement is a new filing with its own accession number. Statistical agencies
  publish no such record per number; glgov gets first-release evidence from the ECB's version history and
  StatCan's release times, and falls back to storing the first agreed reading where neither exists.
* **[glsat](../glsat)** waits 120 days for weather reanalyses to become final and refuses data that is
  still provisional. Official statistics are never "final" in that sense (BLS revises five years of
  seasonal factors every January), so glgov does not wait for finality; it pins a release.
* New in this kit: an inflation-escalation payment (`base x index_t / index_0`, capped) and a **void**
  outcome for figures an agency states will never exist.

## Quick start

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit && cd clarke-validator-kit/integrations/glgov
pip install -r requirements-dev.txt
python build.py && python -m pytest                     # 220 passed, no network needed
genvm-lint check contracts/indexed_clauses.py           # lint + validation passed
```

Use it in your own contract: copy `glgov.py` next to your source, put `# @@GLGOV@@` under the imports
(`json`, `re`, `from datetime import date, timedelta`, `from genlayer import *`) and inline it with
`build.py` (GenVM contracts deploy as one file).

```python
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *

import json
import re
from datetime import date, timedelta

# @@GLGOV@@


class InflationCheck(gl.Contract):
    result: str

    def __init__(self):
        self.result = ""

    @gl.public.write
    def check(self, period: str, as_of: str) -> str:
        r = stat("ecb:ICP/M.U2.N.000000.4.ANR", period, as_of)     # agreed exactly, or {}
        self.result = stat_outcome(r, "first", ">=", 3_000_000)   # first release at least 3.0%?
        if self.result == "unknown":
            raise gl.vm.UserError("[EXPECTED] no provable first release yet; try again later")
        return self.result                                         # "yes" | "no" | "void"
```

`check("2022-10", "2026-12-01")` returns `"yes"`; `check("2025-06", "2026-12-01")` returns `"no"`.

Deploy the example and replay the live run: `python scripts/live_run.py` (genlayer-py 0.19 or newer;
it creates two throw-away keys outside the repository). Capture fresh answers through GenVM with
`python scripts/probe.py <batch.json>`.

## API

| Function | Returns |
|---|---|
| `stat(ref, period, as_of)` | `{"found": True, "ref", "period", "as_of", "value_e6", "first_e6", "preliminary", "footnotes", "vintage", "vintages"}` (+ `"first_published"` for ECB), `{"found": False, "status": "unavailable" \| "no_series", ...}`, or `{}` |
| `stat_outcome(reading, basis, op, threshold_e6)` | `"yes"`, `"no"`, `"void"` or `"unknown"` (pure, no web) |

| `ref` | Agency, endpoint | `period` | `first_e6` | `vintage` |
|---|---|---|---|---|
| `bls:<series>` e.g. `bls:CUUR0000SA0` (CPI-U NSA), `bls:LNS14000000` (unemployment rate), `bls:CES0000000001` (payrolls) | US Bureau of Labor Statistics, public API **v1** (no key), `POST` of exactly that calendar year | `YYYY-MM`, `YYYY-Qn` | null (no history) | "" |
| `ecb:<flow>/<key>` e.g. `ecb:ICP/M.U2.N.000000.4.ANR` | ECB Data Portal SDMX REST, one period, `includeHistory=true` | `YYYY-MM`, `YYYY-Qn`, `YYYY` | earliest held version, if dated within 120 days of the period end | time of the version valid on `as_of` |
| `wb:<ISO3>/<indicator>` e.g. `wb:ZAF/SL.UEM.TOTL.ZS` | World Bank indicators API v2 | `YYYY` | null | database update day |
| `statcan:<vector>` e.g. `statcan:41690973` (CPI Canada) | Statistics Canada Web Data Service | `YYYY-MM`, `YYYY-Qn`, `YYYY` | the value, if released within 120 days of the period end | release time |

* `value_e6`: the value x1e6 (CPI 324.800 -> `324800000`, 4.4% -> `4400000`). ECB: as published on
  `as_of`. Others: as published when read.
* `as_of`: `YYYY-MM-DD`, after the period end and at least 2 days before the transaction's UTC date.
* `{}` means unknown. Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`, before any request.
* Pure helpers you can reuse or test: `gg_dec`, `gg_json`, `gg_period`, `gg_ref`, `gg_url`,
  `gg_parse_bls`, `gg_parse_ecb`, `gg_parse_wb`, `gg_parse_statcan`.

### Sources checked from GenVM

Every candidate was fetched from a studionet probe contract (`docs/live/probe_contract.py`; probe
transactions in `docs/live/probe.json`, answers in `tests/captured.json`) before it was used:

| Source | Key-free | From GenVM | Used |
|---|---|---|---|
| BLS public API v1 (`api.bls.gov/publicAPI/v1`) | yes | 200 JSON; GET ignores `startyear`/`endyear` and serves ~3 recent years, POST serves the year asked | **yes**, POST |
| BLS flat files (`download.bls.gov/pub/time.series`) | yes | **406** | no |
| ECB Data Portal (`data-api.ecb.europa.eu`) | yes | 200 SDMX-JSON, `includeHistory=true` works; 404 problem+json for an unknown key; **empty 200** for an unpublished period | **yes** |
| World Bank indicators v2 (`api.worldbank.org`) | yes | 200 JSON; `null` for an unfilled year | **yes** (overlaps glfx) |
| Statistics Canada WDS (`www150.statcan.gc.ca/t1/wds`) | yes | 200 JSON with `releaseTime` per value; `[]` for an unknown vector | **yes** |
| US Census API (`api.census.gov`) | **no** | **200 with an HTML "Missing Key" page** | dropped |
| Eurostat dissemination API | yes | 200 JSON-stat | not used: `prc_hicp_manr` is labelled discontinued ("1997-2025"); the ECB serves the same HICP with history |
| OECD SDMX, ABS SDMX, IMF DataMapper, US Treasury Fiscal Data | yes | 200 | not used: no publication history in the answer (IMF mixes forecasts with outturns) |

## IndexedClauses (example contract, `src/indexed_clauses.py`)

* `create_indexed_payment(payee, ref, base_period, target_period, base_amount, basis, as_of, void_after)`,
  payable: the payer locks a deposit (the cap). `settle` pays the payee
  `base_amount x index(target) // index(base)`, at most the deposit, and returns the rest.
* `create_trigger(payee, ref, period, op, threshold_e6, basis, as_of, void_after)`, payable: `yes` pays
  the stake to the payee, `no` returns it to the payer.
* `settle(id)`: anyone, from `as_of + 2 days`. **void** (the agency states no number exists) returns the
  deposit. **unknown** reverts with nothing moved. Readings are stored once per `(ref, period, as_of)`,
  so every clause on the same figure settles on the same number.
* `void(id)`: after `void_after`, an open clause returns the deposit to the payer.
* `record(ref, period, as_of)`, `reading(...)`, `clause(id)`, `clause_count()`.
* GEN moves with external transfer messages through a `gl.evm.contract_interface`, the pattern
  [glevm](../glevm) and [glsat](../glsat) use on studionet.

## Tests (`tests/test_glgov.py`, 220)

* **Real answers:** 56 HTTP answers captured on 4 Dec 2026 through the studionet probe contract
  (`tests/captured.json`, with status, content type, length, SHA-256 and probe transaction). The 20 the
  library parses were fetched with **byte-for-byte the request glgov builds** (asserted), and are
  complete (length and SHA-256 re-checked).
* **BLS:** CPI Sep 2024 / Sep 2025, October 2025 `unavailable` for CPI (`X`) and unemployment (`9`),
  payrolls `P`, unknown series, unpublished month, invalid year, 8 malformed variants, HTTP failures.
* **ECB:** the 10.6% peak with its publication time, `as_of` the day before publication (unknown), a
  synthetic revision picked by `as_of`, history dropped for unemployment and GDP (first refused), the
  empty 200, the 404 for an unknown key (and not for another dataflow), 9 malformed variants.
* **World Bank, StatCan:** values, null cell unknown, invalid country, release-time proof of first
  release, a revised value refused as first, unknown vector not definitive, malformed variants.
* **Contract (direct mode):** exact stored reading; validators with the same data agree; a validator
  seeing another number, a source down, or able to read when the leader could not, disagrees; **a
  validator reading after a later ECB revision still agrees**; the escalation pays
  `1030126767755256088` wei-units and returns the rest; cap; October 2025 voids; StatCan first release;
  two clauses share one reading; outage reverts then settles; yes / no / void / preliminary / unprovable
  first / too early / settle twice / void after deadline; input rules.

```
python build.py && python -m pytest                   # 220 passed
genvm-lint check contracts/indexed_clauses.py         # lint + validation passed
```

## Live evidence

IndexedClauses was deployed to GenLayer studionet on 4 Dec 2026
([`0x86f97e7179B41e486b465B6741B6bFCdec21Dcc4`](https://explorer-studio.genlayer.com/address/0x86f97e7179B41e486b465B6741B6bFCdec21Dcc4)) and sent 25 transactions from a
throw-away payer, with the validators fetching BLS, the ECB, the World Bank and Statistics Canada
themselves. **All 25 were decided `MAJORITY_AGREE`, with no disagreeing vote.**

| Clause | Source, basis | Agreed figure | Live result |
|---|---|---|---|
| 1 GEN indexed to US CPI-U, Sep 2024 -> Sep 2025 | BLS `CUUR0000SA0`, first | 315.301 -> 324.800 | **paid** 1.030126767755256088 GEN, 0.069873232244743912 back |
| same, Oct 2024 -> Oct 2025 | BLS, first | Oct 2025: `"-"`, footnote X | first settle **reverted** (unknown, transient), second **void**: 1.1 GEN back |
| 1 GEN indexed to Canada CPI, Jun 2024 -> Jun 2025 | StatCan `41690973`, first (released 2024-07-16 / 2025-07-15) | 161.4 -> 164.4 | **paid** 1.018587360594795539 GEN |
| Euro-area HICP Oct 2022 >= 10% | ECB `ICP`, first (published 2022-11-17T10:13:03Z) | 10.6% | **yes**, 1 GEN to payee |
| Euro-area HICP Jun 2025 >= 2.5% | ECB, first (2025-07-01T09:00:02Z) | 2.0% | **no**, 1 GEN back |
| Euro-area unemployment Jan 2024 >= 6% | ECB `LFSI`, **first** | earliest held version is from 2026-01-23 | **refused** (unknown), then **voided** after its deadline |
| same | ECB, latest on 2026-12-01 | 6.6% | **yes** |
| US unemployment Sep 2025 >= 4.3% | BLS `LNS14000000`, latest | 4.4% | **yes** |
| US payrolls Oct 2026 >= 159.0 m | BLS `CES0000000001` | 159,215 thousand, footnote **P** | **refused**: preliminary |
| South Africa unemployment 2024 >= 30% | World Bank, latest | 32.279% | **yes** |
| any clause with `as_of` = today | | | **refused** before any request |

Two things did not go to plan and are reported in full in the evidence: the first October 2025 settle
reverted as unknown (a probe minutes later got normal BLS answers; the clause stayed open and the retry
voided it, which is the intended unknown -> retry path), and on a congested network the client re-sent
one `create_trigger`, leaving a duplicate open clause (id 3). Every hash, return value, read and balance:
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); raw record `docs/live/run.json`; probe transactions
`docs/live/probe.json`.

## Limits

* **"First release" is only as good as the agency's records.** The ECB's history is the strongest
  evidence here, and it has gaps (re-loaded series lose their earlier versions; glgov then refuses
  rather than guesses). For BLS and the World Bank, "first" means the first reading agreed on chain:
  correct only if the contract reads before the agency revises. For CPI-U not seasonally adjusted it
  makes no difference, because BLS does not revise it.
* **The ECB load time is not always the release time.** June 2024 HICP was published by Eurostat in
  July 2024 but the ECB holds it from 18 Sep 2024. glgov reports the ECB's own `validFrom` as
  `first_published`; it does not claim to know the press-release minute.
* **BLS v1 is keyless and therefore rationed** (a small daily query allowance per IP). Validators that
  share an address share it; once it is used up BLS answers `REQUEST_NOT_PROCESSED`, which glgov treats
  as unknown, so clauses revert and settle later. Readings are stored once to keep requests down.
  Annual averages are not offered by v1 POST and are refused.
* **World Bank: overlaps glfx**, annual only, and its whole database moves on update days
  (`vintage` = `lastupdated`); a read that straddles an update reverts.
* **StatCan**: an unknown vector answers `[]`, indistinguishable from "nothing yet", so it is unknown,
  never `no_series`. Only scale factor 0 (units) is accepted.
* **No release calendar is encoded.** glgov does not know that CPI comes out on the 10th-15th; it
  relies on "not listed = unknown" and the 2-day `as_of` margin instead.
* **Not exercised live:** a revision landing between the leader's and a validator's read, an ECB
  revision after `as_of`, and outages ran only in the unit tests. Studionet only, GenVM v0.2.16 SDK.

MIT licensed.
