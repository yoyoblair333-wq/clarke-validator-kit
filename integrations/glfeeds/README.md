# glfeeds: consensus-safe price and weather feeds for GenLayer Intelligent Contracts

A small, dependency-free library that lets any Intelligent Contract read **crypto prices** and
**settled daily weather** from public APIs (no API keys needed) in a way validators can agree on.
It ships with an example contract, **FeedOracle**, that keeps a shared on-chain cache other contracts
can read.

```python
r = price_micro("BTC", "USD")                # {"micro": 59135265000, "sources": ["coinbase","coingecko","kraken"]}
w = weather_day(34.58, -118.12, "2026-11-01") # {"precip_mm_x10": 73, "tmax_c_x10": 160, "tmin_c_x10": 41, "wind_kmh_x10": 224}
```

`genvm-lint`: lint passed, validation passed (FeedOracle: 4 methods). Tests: **32 passed** (GenVM v0.2.16 SDK, genlayer-test 0.29.2).

## Why it's built this way

The hard part of external data on GenLayer isn't fetching. It's getting a leader and independent
validators, each fetching at slightly different moments, to agree without trusting any single API.

| Problem | glfeeds answer |
|---|---|
| One API is down, wrong or manipulated | Reads **Coinbase, Kraken and CoinGecko**, takes the median, drops any source more than 5% from it, and needs 2 agreeing sources |
| Prices move between the leader's read and a validator's read | Each validator re-reads all sources itself and accepts the leader's number if its own is within `tol_bps` (default 0.5%). The stored value is the leader's, so state stays deterministic |
| "No price" must not slip through as a number | If either side has fewer than 2 good sources, both must agree there's no price (`micro == 0`) |
| Weather forecasts differ by model and time | Uses the **Open-Meteo ERA5 archive** (settled history, not forecasts), rounded to fixed-point ints, so honest validators agree **exactly** |
| Unsettled archive days (`null` values) | Treated as "no data", never as zero rain |
| Floats in state | Prices are integer micro-units (×1e6); weather is ×10 ints |
| Hostile or odd payloads | Every parser is pure and strict: wrong asset, negative, NaN, ambiguous pair, wrong day or wrong shape → `None`, never an exception |
| Huge responses | Bodies over 200 KB are rejected |

## Use it

GenVM contracts deploy as one file, so the library is inlined: put `# @@GLFEEDS@@` in your
contract under `from genlayer import *` and `import json, math, re`, then run `python build.py`
(it writes `contracts/<name>.py` from `src/<name>.py`).

```python
@gl.public.write
def settle(self, policy_id: int) -> None:
    w = weather_day(self.lat, self.lon, self.day)      # consensus, exact
    if w and w["precip_mm_x10"] >= self.threshold_x10:
        ...pay out...
```

| Function | Returns | Consensus rule |
|---|---|---|
| `price_micro(base, quote, tol_bps=50, min_sources=2)` | `{"micro": int, "sources": [...]}` | validator's own median within `tol_bps` of the leader's |
| `weather_day(lat, lon, "YYYY-MM-DD")` | `{"precip_mm_x10", "tmax_c_x10", "tmin_c_x10", "wind_kmh_x10"}` or `{}` | exact match |
| `glf_parse`, `glf_combine`, `glf_within_bps`, `glf_parse_weather` | pure helpers | n/a |

Supported price pairs: anything Coinbase and Kraken quote (`BTC/USD`, `ETH/EUR`, …); CoinGecko is
added as a third source for BTC, ETH, SOL, USDC, LINK, AVAX and DOGE.

## FeedOracle (example contract, `src/feed_oracle.py`)

* `update_price(base, quote)`: consensus price, refreshed at most every 10 minutes per pair
* `price(base, quote)`: last stored reading `{micro, sources, at}`
* `record_weather(lat, lon, day)`: only for days at least 5 days old (archive lag); recorded once, then served from storage
* `weather(lat, lon, day)`: stored reading

## Tests (`tests/test_glfeeds.py`, 32)

* **Real payloads:** parsers run on actual Coinbase, Kraken, CoinGecko and Open-Meteo responses captured on 2 Dec 2026
* **Bad payloads:** 9 malformed or hostile shapes return `None`
* **Combining:** median, outlier drop, no-majority refusal, basis-point tolerance
* **Contract (direct mode):** 3-source median; one source manipulated +20% is ignored; one source down still works; two down refuses; a validator whose market moved 0.28% accepts; one 2.1% away rejects; rate limit; symbol validation
* **Weather:** exact settled reading, a validator seeing different data rejects, too-recent day refused, unsettled (`null`) refused, cached second read needs no web access, input validation

```
pip install -r requirements-dev.txt
python build.py && python -m pytest        # 32 passed
genvm-lint contracts/feed_oracle.py         # lint + validation passed
```

## Limits and next steps

* Public free APIs have rate limits; heavy use should add keyed sources (the parser table makes that one function).
* FX (e.g. ECB rates) and more weather fields are straightforward additions.
* Not yet deployed to a public network; the tests run the contract on the real GenVM SDK in-process.

MIT licensed.
