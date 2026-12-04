# glfx: consensus-safe exchange rates and macro data for GenLayer Intelligent Contracts

A small, dependency-free library that lets any Intelligent Contract read **ECB euro reference
rates** (any pair, as a cross rate through the euro) and **World Bank indicators** (GDP, inflation,
population and the rest of the Bank's catalogue) from public, key-free APIs, in a way validators
agree on **exactly**. It ships with an example contract, **FxOracle**, that records settled
readings on chain for other contracts to read.

```python
r = fx_rate("USD", "JPY", "2026-11-27")
# {"base": "USD", "quote": "JPY", "day": "2026-11-27", "fixing_day": "2026-11-27",
#  "rate_micro": 159541845, "rate_e9": 159541845396}
g = wb_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)
# {"country": "DEU", "indicator": "FP.CPI.TOTL.ZG", "year": 2023, "value_micro": 5946437, "last_updated": "2026-11-11"}
```

Status: `genvm-lint check` passes (lint and validation, FxOracle: 6 methods). Tests: **103 passed**
(GenVM v0.2.16 SDK, genlayer-test 0.29.2). Deployed and exercised on studionet:
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

It complements [glfeeds](../glfeeds) (crypto prices and settled weather). glfeeds accepts a price
within a tolerance because markets move; glfx can ask for exact equality because it only reads
figures that are already published and fixed.

## Why this source is hard to agree on

A leader and several validators each fetch the data themselves, a little apart in time, possibly
from different networks. For FX and macro data that causes specific trouble:

| Problem | What glfx does |
|---|---|
| "Today's rate" is published around 16:00 CET. Before that, one validator may see it and another not | Only days **strictly before the transaction's UTC date** are accepted. The date comes from the transaction, so every validator applies the same cut-off |
| Weekends and holidays have no fixing. Some APIs quietly answer with the previous day's rate | A day with no fixing returns "no data". If you want "the last fixing on or before this day", say so with `lookback_days` (0 to 7); the result names the `fixing_day` actually used |
| JSON numbers become floats, and floats can differ in the last digit after arithmetic | **No floats.** JSON is parsed with numbers kept as text; decimal text is scaled to integers by hand; cross rates use integer division with one fixed rounding rule |
| One API is down, slow or returning an error page | FX is read from two places that carry the same ECB series: the **ECB Data API** and the **Frankfurter** mirror (`providers=ECB`). One good answer is enough |
| A mirror could be stale or wrong | If both answer they must match exactly. If the ECB says "no fixing in that window" and the mirror offers a number, the answer is "no data" |
| Validators that reached different sources would disagree about "which source" | The source is **not part of the result**. Whichever source a validator reached, the canonical dict is the same |
| A mirror's default feed is not the ECB series | Frankfurter v2 without a provider filter returns a blended rate (1.0967 instead of the ECB's 1.0957 on 27 Nov 2026). glfx always asks for `providers=ECB`; the blended payload is in the tests as a disagreement case |
| World Bank figures are revised | `last_updated` (the Bank's dataset date) is part of the agreed result, so a stored value says which vintage it is. A revision that lands between two validators' reads makes them disagree, and the transaction is retried rather than settled on mixed data |
| "No value" must not become zero | An empty World Bank answer, a `null` value, an error document, an HTTP error and an oversized body all become `{}`. Callers get a number only when there is one |
| Hostile or odd payloads | Every parser is pure and strict: wrong currency, wrong country, wrong year, duplicate rows, monthly instead of daily, negative or non-numeric rates all give `None`, never an exception |

The consensus rule is the same for both functions: the leader produces a small canonical dict,
each validator runs the same read and votes to agree only if its own dict is **equal**. Outage on
the leader's side gives `{}`; validators that can see the data then disagree with that `{}`, so a
leader cannot push "no data" through on its own.

## Use it

GenVM contracts deploy as one file, so the library is inlined. Put `# @@GLFX@@` in your contract
under `from genlayer import *`, `import json, re` and `from datetime import date, timedelta`,
then run `python build.py` (it writes `contracts/<name>.py` from `src/<name>.py`).

```python
@gl.public.write
def settle_invoice(self, invoice_id: int) -> None:
    inv = self.invoices[invoice_id]
    r = fx_rate("EUR", inv.currency, inv.due_day, 3)      # last ECB fixing on or before the due day
    if not r:
        raise gl.vm.UserError("[EXPECTED] no agreed fixing yet; try again later")
    inv.amount_local_micro = (inv.amount_eur_micro * r["rate_e9"] + 500_000_000) // 1_000_000_000
```

### API

| Function | Returns | Consensus rule |
|---|---|---|
| `fx_rate(base, quote, day, lookback_days=0)` | `{"base", "quote", "day", "fixing_day", "rate_micro", "rate_e9"}` or `{}` | exact match |
| `wb_indicator(country, indicator, year)` | `{"country", "indicator", "year", "value_micro", "last_updated"}` or `{}` | exact match |

* `rate_micro` and `rate_e9` are "units of `quote` for one unit of `base`", multiplied by 1e6 and
  1e9. Use `rate_e9` for pairs with a small rate.
* `day` is `YYYY-MM-DD`, from 1999-01-04, and must be before the transaction's UTC date.
* Currencies are 3-letter ISO codes the ECB publishes against the euro (about 30, including USD,
  JPY, GBP, CHF, CAD, AUD, CNY, INR, BRL, MXN, ZAR). EUR itself is allowed on either side.
* `country` is a 3-letter ISO code (`USA`, `DEU`, `NGA`); `indicator` is a World Bank code
  (`NY.GDP.MKTP.CD`, `FP.CPI.TOTL.ZG`, `SP.POP.TOTL`); `year` must be before the current year.
* `value_micro` is the value ×1e6, rounded half away from zero. It can be negative.
* `{}` means "no agreed data": no fixing or no value published, sources unreachable, or sources
  in conflict. The library does not tell these apart on purpose: all three mean "do not settle".
* Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`.

Pure helpers you can reuse or test: `glx_dec`, `glx_json`, `glx_parse_ecb`, `glx_parse_mirror`,
`glx_pick`, `glx_combine`, `glx_cross`, `glx_parse_wb`.

## FxOracle (example contract, `src/fx_oracle.py`)

* `record_rate(base, quote, day, lookback_days)`: reads by consensus, stores once, then serves from storage
* `rate(base, quote, day)`: the stored reading or `{}`
* `convert(base, quote, day, amount_micro)`: converts with the stored rate, integer maths
* `record_indicator(country, indicator, year)`: stores once
* `refresh_indicator(country, indicator, year)`: reads again, for when the Bank has revised a figure
* `indicator(country, indicator, year)`: the stored reading or `{}`

## Tests (`tests/test_glfx.py`, 103)

* **Real payloads:** ECB CSV, Frankfurter JSON and World Bank JSON bodies captured on 4 Dec 2026, including the real empty Saturday answer, the real carry-back answer from the mirror and the real blended-rate answer
* **Decimal maths:** 13 exact scaling cases (large values, exponents, rounding at the half) and 15 inputs that must be rejected
* **Bad payloads:** 11 malformed ECB documents and 10 malformed mirror documents return `None`; World Bank error, mismatch and garbage cases
* **Contract, FX (direct mode):** both sources agree; either source down (5 variants) gives the same rate; leader on one source and validator on the other still agree; both down refuses; sources disagree refuses; weekend refuses; a stale mirror cannot override the ECB; lookback picks Friday for a Sunday; a validator seeing another number or no data rejects; stored rate needs no web; conversion; day and input rules
* **Contract, World Bank:** exact value, 20-digit value, a validator seeing a revised value or only a new dataset date rejects, no value / error / outage refuses, stored then refreshed, input rules

```
pip install -r requirements-dev.txt
python build.py && python -m pytest        # 103 passed
genvm-lint check contracts/fx_oracle.py    # lint + validation passed
```

## Live evidence

FxOracle was deployed to GenLayer studionet on 4 Dec 2026 and sent 8 transactions against the
real APIs. All 8 were decided `MAJORITY_AGREE`: 6 stored a reading and 2 were refused as designed
(a Saturday with no fixing, an unknown country code). Contract address, every transaction hash,
the returned values and the reads are in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); the raw
record is `docs/live/run.json`. To repeat it: `python scripts/live_run.py` (needs `genlayer-py`
0.19 or newer; the throw-away key is kept outside the repository).

## Limits

* **Reference rates, not market prices.** ECB rates are one fixing per working day, for
  information. They suit invoicing, accounting and settlement on an agreed day. They are not a
  live price and are not meant for trading or liquidations.
* **The two FX sources are not independent.** Frankfurter republishes the ECB series, so the
  second source protects against an outage or a bad transfer, not against an error at the ECB.
* **The World Bank is a single source.** If its API is down, `wb_indicator` returns `{}` until it is back.
* **Revisions.** A stored indicator is the value as of `last_updated`. Use `refresh_indicator` if you need the newest vintage.
* **Aggregates.** Country codes were exercised live with `USA` and `DEU`. Aggregate codes such as `WLD` return the same shape in a probe but are not covered by a live transaction.
* **Public APIs can change or throttle.** A changed payload shape makes the strict parsers return "no data" (the safe direction) until the library is updated. Frankfurter says requests are rate-limited without publishing the numbers; storing each reading once, as FxOracle does, keeps the request count low.
* **Not exercised live:** the one-source-down and sources-disagree paths ran only in the unit tests, because both sources were up during the live run.
* SDK: written and tested against the GenVM v0.2.16 Python SDK, the version the test runner and studionet accepted. It has not been run against a later SDK.

MIT licensed.
