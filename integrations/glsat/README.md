# glsat: consensus-safe satellite and weather data for GenLayer Intelligent Contracts

**A drought-insurance policy for a farm near Choma, Zambia, paid out on its own: NASA's and ECMWF's
records of the 2024 El Niño drought both showed less rain than the policy's trigger, the GenLayer
validators each fetched the data themselves and agreed, and the contract sent the cover to the insured. No claim
form, no loss adjuster, no API key.** That policy is one of eight real seasons replayed on GenLayer
studionet with this library: the four documented droughts and floods paid out, the three normal
seasons did not, and the one season where the two datasets disagree was refused and its premium
later returned. Every one ended the way the contract's rules say it should.

glsat is a small, dependency-free library that lets any Intelligent Contract read free, key-free
Earth-observation data in a way validators agree on **exactly**:

```python
rain_season(397000, -893000, "2012-06-01", "2012-07-31")      # Illinois corn belt, the 2012 drought
# {"power_mm_x100": 4113, "era5_mm_x100": 3350, "index_mm_x100": 3731, "spread_bps": 1855, "days": 61,
#  "power_max_day_mm_x100": 1417, "era5_max_day_mm_x100": 990, "era5_cell_e4": [397500, -892500], ...}
rain_outcome(reading, "drought", 11000, 5000)                 # "yes" | "no" | "unknown"
ndvi_season(397000, -893000, "2012-07-01", "2012-08-31")      # MODIS satellite greenness, 250 m pixels
# {"mean_ndvi_e4": 6422, "composites": [["2012-07-11", 7434, 81, 81, "2021212101439"], ...], ...}
station_rain("USW00093822", "2012-06-01", "2012-07-31")       # NOAA rain gauge, Springfield airport
# {"total_mm_x10": 327, "days_reported": 61, "max_day_mm_x10": 97, ...}
```

It ships with an example contract, **ParametricCropInsurance**: an insurer locks the cover, the
insured pays a premium, and after the season anyone can call `settle()`. If rain fell below the
trigger (drought) or reached it (flood), the cover goes to the insured; otherwise cover and premium
go back to the insurer.

Status: `genvm-lint check` passes (lint and validation, ParametricCropInsurance: 11 methods).
Tests: **183 passed** (GenVM v0.2.16 SDK, genlayer-test 0.29.2), on 49 real API answers captured
through studionet validators. Deployed and exercised on studionet with 33 transactions, all decided
`MAJORITY_AGREE`: [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

![Season rainfall 2010-2024 at the four demo policies, NASA POWER and ERA5, against each policy's trigger](docs/rainfall_vs_threshold.png)

*Season rainfall at the four demo points, 2010-2024, from the two sources the contract reads
(numbers in the table below). Bold years were replayed live. Drawn by `scripts/make_chart.py`
from answers captured through a studionet probe contract.*

## The eight seasons replayed live

| Policy (point, window) | Season | What the record says | NASA POWER | ERA5 | Trigger | Live result |
|---|---|---|---|---|---|---|
| Illinois, 39.70 N 89.30 W, 1 Jun-31 Jul | **2012** | Illinois statewide rain was 43% of normal in June ("eighth driest June on record") and 36% in July ("fourth driest on record") [1] | 41.13 mm | 33.50 mm | drought, below 110 mm | **paid** 1 GEN to the insured |
| same | 2014 | normal season | 212.69 mm | 220.90 mm | below 110 mm | no claim |
| near Choma, Zambia, 16.80 S 26.95 E, 15 Jan-15 Mar | **2024** | "the driest February in a 40-year precipitation record for much of the country"; 1 million hectares of maize withered [2] | 177.88 mm | 106.50 mm | drought, below 185 mm | **paid** 1 GEN |
| same | 2023 | normal season | 375.03 mm | 539.40 mm | below 185 mm | no claim |
| Marsabit, Kenya, 2.33 N 37.99 E, Oct-Dec | **2022** | October-December 2022 completed "five consecutive seasons of drought" in the eastern Horn of Africa [3] | 81.83 mm | 54.90 mm | drought, below 85 mm | **paid** 1 GEN |
| same | 2021 | a failed season across most of Kenya [4]; here the two sources disagree | 218.91 mm | 47.60 mm | below 85 mm | **refused** (sources 78% apart, on both sides of the trigger); after `void_after` the premium went back to the insured |
| Dadu, Sindh, Pakistan, 26.73 N 67.78 E, August | **2022** | August rain "almost 8.3 times the average level in Sindh" (Pakistan Meteorological Department) [5] | 853.41 mm | 365.10 mm | flood, at or above 245 mm | **paid** 1 GEN |
| same | 2021 | dry August | 2.01 mm | 1.70 mm | at or above 245 mm | no claim |

The GEN really moved: the insured account ended the run at 103.299 GEN, which is its 100 GEN
funding, minus eight premiums of 0.1, plus four payouts of 1, plus the returned Kenya premium,
less 0.0006 GEN of fees (balances in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md)).

Sources for the "what the record says" column: [1] Illinois State Climatologist,
[June 2012](https://stateclimatologist.isws.illinois.edu/2012/07/02/june-in-illinois-hot-and-dry/) and
[July 2012](https://stateclimatologist.isws.illinois.edu/2012/08/01/no-surprise-july-was-hot-and-dry-for-illinois/);
[2] NASA Earth Observatory, [Parched Kafue Flats](https://science.nasa.gov/earth/earth-observatory/parched-kafue-flats-152746/)
(citing the UC Santa Barbara Climate Hazards Center); [3] FEWS NET,
[Horn of Africa experiences five consecutive seasons of drought](https://fews.net/horn-africa-experiences-five-consecutive-seasons-drought-first-time-history);
[4] FEWS NET, [East Africa seasonal monitor, December 2021](https://fews.net/east-africa/seasonal-monitor/december-2021)
("cumulatively well below average rainfall across most of the country");
[5] Copernicus Climate Change Service, [Pakistan devastated by August floods](https://climate.copernicus.eu/pakistan-devastated-august-floods).
The rainfall figures in the table are what the contract read on chain, not numbers from these sources.

**How the thresholds were set.** Before the live run, from the 15-year history in the chart: a
drought policy triggers below **50%** of the 2010-2024 mean of the index for its window, a flood
policy at or above **200%**, rounded down to 5 mm (Illinois 226.9 → 110 mm, Zambia 376.1 → 185 mm,
Kenya 174.3 → 85 mm, Sindh 122.6 → 245 mm). Back-tested on the same history, the same rule would
also have paid in Zambia 2019, Kenya 2010, and Sindh 2020 and 2024, and nowhere else (we did not
check those four against published reports). It would not have paid for Kenya's 2016 short rains
(index 99.6 mm against an 85 mm trigger), a season FEWS NET counts among the region's significant
droughts [4]: that is basis risk, and it is why the trigger level matters. A real product would set thresholds with an
actuary; the point here is that the rule is fixed in advance and the data decides.

## Quick start (5 minutes)

```bash
git clone https://github.com/yoyoblair333-wq/clarke-validator-kit && cd clarke-validator-kit/integrations/glsat
pip install -r requirements-dev.txt
python build.py && python -m pytest                     # 183 passed, no network needed
genvm-lint check contracts/crop_insurance.py            # lint + validation passed
```

Use it in your own contract: copy `glsat.py` next to your source, put `# @@GLSAT@@` under the
imports, and inline it with `build.py` (GenVM contracts deploy as one file).

```python
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *

import json
import re
from datetime import date, timedelta

# @@GLSAT@@


class RainCheck(gl.Contract):
    result: str

    def __init__(self):
        self.result = ""

    @gl.public.write
    def check(self, lat_e4: int, lon_e4: int, start: str, end: str, below_mm_x100: int) -> str:
        r = rain_season(lat_e4, lon_e4, start, end)        # both sources, agreed exactly, or {}
        if not r:
            raise gl.vm.UserError("[EXPECTED] no agreed, final data yet; try again later")
        self.result = rain_outcome(r, "drought", below_mm_x100, 5000)
        if self.result == "unknown":
            raise gl.vm.UserError("[EXPECTED] the two sources disagree at the threshold")
        return self.result
```

`check(397000, -893000, "2012-06-01", "2012-07-31", 11000)` returns `"yes"`.

Deploy the example on studionet and replay the eight seasons: `python scripts/live_run.py`
(needs `genlayer-py` 0.19 or newer; it creates two throw-away keys outside the repository).

## Why this data is hard to agree on

A leader and several validators each fetch the data themselves, minutes apart, possibly through
different networks. Weather and satellite archives make that harder than it looks:

| Problem | What glsat does |
|---|---|
| **Recent data changes.** ERA5's first release (ERA5T, 5 days behind real time) is overwritten by validated ERA5 "2-3 months" later ([ECMWF forum](https://forum.ecmwf.int/t/release-of-era5t/1136)). NASA POWER fills recent days from GEOS-IT and replaces them with MERRA-2, which is "a month behind" and "typically updated every several months"; NASA advises staying 2 months behind near-real-time ([POWER data sources](https://power.larc.nasa.gov/docs/methodology/data/sources/)) | **Only finalised history.** A window must end at least **120 days** before the transaction's own UTC date. The date comes from the transaction, so every validator applies the same cut-off, and the check happens before any request |
| A payload can quietly mix final and provisional data | POWER names its sources in the header. glsat accepts **only `["MERRA2"]`**: our capture for November 2026 says `["GEOSIT"]` and is refused. ERA5 days not in the archive yet come back `null` (captured for 29 Nov-3 Dec 2026) and are refused |
| A missing day must never count as "no rain" | **Complete or nothing.** Every day of the window must be present in both sources, with no `null`, no fill value (`-999`) and no negative value. Otherwise the answer is unknown (`{}`), never a smaller total |
| One model can be wrong in one place. In Marsabit, Oct-Dec 2021, POWER (MERRA-2) recorded 218.91 mm and ERA5 47.60 mm | **Two independent sources** (NASA's MERRA-2 and ECMWF's ERA5, different models and assimilation systems). If both are on the same side of the trigger, that decides. If they straddle it, the mean decides, but only when they are within `max_spread_bps` of each other; otherwise the outcome is **unknown** and nothing is paid. Kenya 2021 shows this live |
| JSON numbers become floats, and floats can differ after arithmetic | **No floats.** Numbers are parsed as text and scaled to integers by hand (rain in mm x100, coordinates and NDVI x1e4); totals are integer sums; the mean is a floor division |
| Different validators could build different URLs | **Fixed identifiers.** Coordinates are integers (degrees x1e4) formatted to exactly four decimals, dates are ISO, every query parameter is fixed (`models=era5`, `timezone=GMT`, `community=AG`). The test suite asserts the library builds byte-for-byte the URLs that were captured |
| A source answers, but for another window, place or unit | Parsers check the window in the header, the exact list of days, the units (`mm/day`, `mm`), the UTC offset, and the band name. Anything else is `None`, never an exception |
| A satellite product can be reprocessed | MODIS composites carry NASA's processing date (`proc_date`), and it is **part of the agreed result**: a reprocessed composite shows up as a disagreement, not a silent change |
| A leader could claim "unknown" to block a payout | Validators redo the whole read and compare the canonical dict with strict equality. A validator that can read the data disagrees with the leader's `{}` (tested) |

Three outcomes, never a guess: **yes** and **no** settle; **unknown** reverts with nothing changed,
and the contract's `void()` returns the premium if a policy can never be settled.

## API

| Function | Returns | Sources |
|---|---|---|
| `rain_season(lat_e4, lon_e4, start, end)` | `{"lat_e4", "lon_e4", "start", "end", "days", "power_mm_x100", "power_max_day_mm_x100", "era5_mm_x100", "era5_max_day_mm_x100", "era5_cell_e4", "index_mm_x100", "spread_bps"}` or `{}` | NASA POWER daily point API (`PRECTOTCORR`, MERRA-2) and the Open-Meteo archive API (`models=era5`) |
| `rain_outcome(reading, peril, threshold_mm_x100, max_spread_bps)` | `"yes"`, `"no"` or `"unknown"` (pure, no web) | |
| `ndvi_season(lat_e4, lon_e4, start, end)` | `{"lat_e4", "lon_e4", "start", "end", "product", "composites", "mean_ndvi_e4"}` or `{}` | ORNL DAAC MODIS web service, `MOD13Q1` (Terra, 250 m, 16-day), NDVI and pixel reliability |
| `station_rain(station, start, end)` | `{"station", "start", "end", "days", "days_reported", "total_mm_x10", "max_day_mm_x10"}` or `{}` | NOAA NCEI Access Data Service, GHCN-Daily `PRCP` |

* `lat_e4`, `lon_e4`: degrees x10000 as integers (`397000` = 39.7 N, `-893000` = 89.3 W).
* `start`, `end`: `YYYY-MM-DD`, inclusive, UTC days. Rain windows: up to 366 days, from 1981-01-01.
  NDVI windows: up to 160 days (the ORNL service serves at most 10 composites per request; a longer
  request is answered `400 ... exceeds maximum subset tiles support of 10`), from 2000-02-18.
  Every window must end at least 120 days before the transaction's date.
* `rain_outcome`: `peril` is `"drought"` (a source triggers when its total is below the threshold)
  or `"flood"` (at or above). Both trigger: yes. Neither: no. They straddle: the mean
  (`index_mm_x100`) decides if `spread_bps <= max_spread_bps`, else unknown.
  `spread_bps` is `|a-b| / max(a, b)` in basis points.
* `era5_cell_e4` is the ERA5 grid cell Open-Meteo used (0.25 degree grid). POWER reports the
  MERRA-2 value at the point (native grid 0.5 x 0.625 degrees).
* `ndvi_season`: for each composite, the lower median NDVI (x1e4) of the pixels in the ~3 x 3 km
  box (`kmAboveBelow=1`, `kmLeftRight=1`, 81 pixels) flagged good or marginal; cloudy and snow
  pixels are left out and counted: `[calendar_date, median_e4 or null, good_pixels, pixels, proc_date]`.
  `mean_ndvi_e4` is the floor of the mean of those medians.
* `station_rain`: days the station did not report are absent, not zero; `days_reported` says how many it did.
* `{}` means unknown. Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`.

Pure helpers you can reuse or test: `gs_dec`, `gs_json`, `gs_fmt_e4`, `gs_spread_bps`,
`gs_parse_power`, `gs_parse_era5`, `gs_parse_modis`, `gs_ndvi_combine`, `gs_parse_ghcn`, `gs_window`.

### Sources checked from GenVM

Every candidate was fetched from a studionet probe contract (`docs/live/probe_contract.py`, 7 probe
transactions listed in `tests/captured.json`) before it was used:

| Source | Key-free | From GenVM | Used |
|---|---|---|---|
| NASA POWER daily point API (`power.larc.nasa.gov`) | yes | 200, JSON | **yes**, rain source 1 |
| Open-Meteo historical archive, ERA5 (`archive-api.open-meteo.com`) | yes | 200, JSON | **yes**, rain source 2 |
| ORNL DAAC MODIS web service (`modis.ornl.gov`) | yes | 200, JSON | **yes**, `ndvi_season` |
| NOAA NCEI Access Data Service, GHCN-Daily (`ncei.noaa.gov`) | yes | 200, JSON | **yes**, `station_rain` |
| Open-Meteo flood API, GloFAS river discharge (`flood-api.open-meteo.com`) | yes | 200, JSON | not used: one source only; flood here is triggered on rainfall from two sources |
| NASA FIRMS active fire (`firms.modaps.eosdis.nasa.gov`) | **no** | `400 Invalid MAP_KEY.` | **dropped**: needs a key, so there is no fire peril |

## ParametricCropInsurance (example contract, `src/crop_insurance.py`)

* `create_policy(insured, peril, lat_e4, lon_e4, start, end, threshold_mm_x100, max_spread_bps, premium, sale_ends, void_after)`, payable: the insurer locks the GEN sent as the cover. Future seasons are allowed; `settles_from` (end + 120 days) is stored with the policy
* `pay_premium(policy_id)`, payable: only the insured, exactly the premium, until `sale_ends`
* `settle(policy_id)`: anyone, from `settles_from`. yes: cover to the insured, premium to the insurer. no: cover and premium to the insurer. unknown: reverts with both totals in the message. The reading and outcome are stored in the policy
* `cancel(policy_id)`: the insurer takes the cover back while no premium is paid
* `void(policy_id)`: after `void_after`, an active policy that was never settled returns the premium to the insured and the cover to the insurer
* `record_rain`, `record_ndvi`, `record_station`: readings stored once (two policies on the same window share one reading; the second settle needs no web request); `reading(key)` serves them
* GEN moves with external transfer messages through a `gl.evm.contract_interface`, the pattern [glevm](../glevm) found works on studionet after an internal-message attempt ended `NO_MAJORITY` there

A note on the demo: the live run replays **past** seasons, so its policies were sold after the
season (`sale_ends` in December 2026). No honest insurer would do that; a real deployment sets
`sale_ends` before the season starts. The contract does not force it, so the replay is possible.

## Tests (`tests/test_glsat.py`, 183)

* **Real answers:** 49 HTTP answers captured on 4 Dec 2026 through the studionet probe contract, in `tests/captured.json` (with URL, status, length, SHA-256 and probe transaction): both sources for all nine demo windows, MODIS NDVI and reliability for Illinois and Zambia, the Springfield gauge, 15-year histories for the four points (gzipped in `tests/fixtures/`), and the real refusals: POWER's `GEOSIT` month, ERA5's `null` days, POWER's 422, Open-Meteo's 400, ORNL's 10-composite 400, NCEI's empty answer for an unknown station, FIRMS' key refusal
* **Exact numbers and inputs (49):** decimal scaling and rounding, numbers kept as text, coordinate formatting, spread, window and lag rules, coordinate rules
* **Parsers (43):** the nine real seasons from each source; a 61-day request equals the same days of the 15-year request; 21 malformed variants refused (wrong source, fill value, negative, null, missing or extra day, units, offset, header window)
* **Trigger rule (25):** the nine real seasons, Kenya 2021 at two spread limits, a truth table for both perils including straddles
* **MODIS, GHCN and dropped sources (19):** Illinois corn greenness 2012 against 2014, cloudy pixels left out (Zambia 2023), processing dates kept, malformed variants, FIRMS' key refusal
* **Contract, readings (18, direct mode with the captured answers):** exact stored reading; a validator with the same data agrees; another number, either source down, or a leader's `{}` against a validator that can read all disagree; five kinds of unknown store nothing; a recent window is refused before any request; NDVI and gauge readings
* **Contract, policies (29):** the four triggers pay the insured and the premium goes to the insurer; the four normal seasons return cover and premium to the insurer; Kenya 2021 reverts then voids; a looser spread limit settles it on the mean; an outage reverts and a later settle pays; two policies share one reading; settle before the data is final; premium, cancel and input rules

```
python build.py && python -m pytest                   # 183 passed
genvm-lint check contracts/crop_insurance.py          # lint + validation passed
```

## Live evidence

ParametricCropInsurance was deployed to GenLayer studionet on 4 Dec 2026 and sent 33 transactions
from two throw-away accounts (insurer and insured), with the validators fetching NASA POWER, ERA5,
MODIS and GHCN themselves. All 33 were decided `MAJORITY_AGREE`, with no disagreeing vote. The eight policies ended exactly
as in the table above: four paid the insured, three returned cover and premium to the insurer, and
Kenya 2021 was refused because the sources disagree, then voided. The three rollbacks were all
intended (the Kenya settle, settling a paid policy again, and a window that is not final yet). The
rain, NDVI and gauge readings agreed on chain are equal to the answers captured independently
through the probe. Contract address, every transaction hash, returned values, reads and balances:
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); raw record `docs/live/run.json`.

## Limits

* **Index insurance has basis risk.** It pays on what the datasets recorded at a point, not on the farmer's actual loss. A field can fail with the index above the trigger, or the reverse. Reanalyses are smooth over 25-60 km cells; a local storm or dry patch can be missed.
* **The sources can disagree, and sometimes badly.** Kenya 2021 differs by 78%. The spread rule turns that into "unknown" rather than a coin-flip, but a policy in a place where the models disagree often may never settle; `void()` is the way out. Choosing `max_spread_bps` is a product decision.
* **Two sources agreeing is evidence, not proof.** Both are model reanalyses that assimilate many of the same observations; they are independent implementations, not independent measurements. The gauge and NDVI readings are there to cross-check, not to trigger.
* **Slow by design.** A season settles 120 days after it ends. That is what finality costs here. If NASA or ECMWF reprocess a dataset after that, validators reading at different times could disagree for a while (the transaction reverts; it does not settle on mixed data).
* **Public services, no service guarantee.** NASA POWER, Open-Meteo, ORNL and NCEI are free and rate-limited; Open-Meteo's free API is for non-commercial use. Heavy use will see `{}` and reverted calls. Readings are stored once to keep requests down.
* **Rain only triggers.** Fire was dropped (NASA FIRMS needs a key). Temperature, soil moisture and river discharge are not included. NDVI and gauge totals are recorded, not used as triggers.
* **Not exercised live:** source outages, a disagreeing validator, a leader returning `{}`, and the 120-day boundary itself ran only in the unit tests. Which endpoints each validator reached was not recorded. NDVI's 81-pixel box can include roads and farm buildings; the median limits but does not remove that.
* **Studionet only.** Not deployed on a testnet or mainnet. SDK: written and tested against the GenVM v0.2.16 Python SDK.

MIT licensed.
