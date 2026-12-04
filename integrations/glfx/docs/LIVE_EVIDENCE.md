# glfx live evidence: FxOracle on GenLayer studionet

Network: GenLayer studionet. Contract (FxOracle): [`0xBC290ccae1e78107E8FDC10F07E241145056A82d`](https://explorer-studio.genlayer.com/address/0xBC290ccae1e78107E8FDC10F07E241145056A82d). Sender: `0x914B9306cE952da3bAEf170728232ecB5F0FcE71`.
Run on 2026-12-04 (UTC) with `scripts/live_run.py`, first transaction at 2026-12-04T02:12:52Z, last at 2026-12-04T02:15:27Z. Raw record: [live/run.json](live/run.json).
SHA-256 of the deployed source, equal to `contracts/fx_oracle.py` in this folder: `cdae30d2551a795eba7fbee3cc6fe745fe89bb4c46d6a22f821e2e30ac669a15`.

8 transactions. Every one was decided `MAJORITY_AGREE`. 6 executed successfully and 2 rolled back with the library's own "no data" error, which is the intended result for those 2 (see the table).
During these transactions each validator fetched the public endpoints itself; nothing was mocked.

## Transactions

| # | What was asked | Method and arguments | Consensus | Outcome | Transaction |
|---|---|---|---|---|---|
| 1 | Deploy `contracts/fx_oracle.py` | deploy | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | deployed | [`0x682767b7…`](https://explorer-studio.genlayer.com/tx/0x682767b7ae4379c563e7ea5e4d753fa5db07fc0ce8e80845ab5a7ea047444e45) |
| 2 | USD/JPY on Friday 27 Nov 2026 (a cross rate through the euro) | `record_rate("USD", "JPY", "2026-11-27", 0)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"base":"USD","day":"2026-11-27","fixing_day":"2026-11-27","quote":"JPY","rate_e9":159541845396,"rate_micro":159541845}` | [`0xd334f8ee…`](https://explorer-studio.genlayer.com/tx/0xd334f8eee89b94211a68c42c2c69d8627da3675aa5e4a42896309e721a4dfdb4) |
| 3 | EUR/USD on Saturday 28 Nov, no lookback. There is no fixing, so the call must be refused | `record_rate("EUR", "USD", "2026-11-28", 0)` | MAJORITY_AGREE (5 agree, 0 disagree, 0 idle) | rolled back: `[EXPECTED] no agreed ECB fixing for that day (weekend or holiday, unknown currency, or sources unavailable)` | [`0x33e92ca9…`](https://explorer-studio.genlayer.com/tx/0x33e92ca92f89878e854d97dc79dc34a9b2c4c1b3abd93a5b5247a963e6a70ef9) |
| 4 | EUR/USD on Sunday 29 Nov with a 3-day lookback. Must resolve to Friday's fixing | `record_rate("EUR", "USD", "2026-11-29", 3)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"base":"EUR","day":"2026-11-29","fixing_day":"2026-11-27","quote":"USD","rate_e9":1095700000,"rate_micro":1095700}` | [`0x60cc0fb5…`](https://explorer-studio.genlayer.com/tx/0x60cc0fb530e546cddaace986deeda75be6dd610217cd1a173bc77e1894f04b29) |
| 5 | GBP/CHF on Monday 30 Nov | `record_rate("GBP", "CHF", "2026-11-30", 0)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `{"base":"GBP","day":"2026-11-30","fixing_day":"2026-11-30","quote":"CHF","rate_e9":1096298958,"rate_micro":1096299}` | [`0xd8bd78cb…`](https://explorer-studio.genlayer.com/tx/0xd8bd78cb442404cf54519a2996db6ea3e1e6228bbc8d1de661b1151a686506e5) |
| 6 | World Bank: Germany, consumer price inflation, 2023 | `record_indicator("DEU", "FP.CPI.TOTL.ZG", 2023)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"country":"DEU","indicator":"FP.CPI.TOTL.ZG","last_updated":"2026-11-11","value_micro":5946437,"year":2023}` | [`0x23ee1360…`](https://explorer-studio.genlayer.com/tx/0x23ee1360a351b4beba2e83af58e205511a1c0611c44c17f37d7cdd589f5af958) |
| 7 | World Bank: United States, GDP in current US$, 2020 | `record_indicator("USA", "NY.GDP.MKTP.CD", 2020)` | MAJORITY_AGREE (5 agree, 0 disagree, 0 idle) | returned `{"country":"USA","indicator":"NY.GDP.MKTP.CD","last_updated":"2026-11-11","value_micro":21375281000000000000,"year":2020}` | [`0x748d1242…`](https://explorer-studio.genlayer.com/tx/0x748d124256a069c0e7e259dd4fe3a3dfd05db070f81c89d204165392c07d6b7b) |
| 8 | World Bank: country code `XXQ` does not exist, so the call must be refused | `record_indicator("XXQ", "NY.GDP.MKTP.CD", 2020)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | rolled back: `[EXPECTED] the World Bank has no agreed value for that country, indicator and year` | [`0x4bee19d8…`](https://explorer-studio.genlayer.com/tx/0x4bee19d8392c8803f4c2eb53a7da55caf16f91afb43af72418828c45ae8d3de4) |

"Idle" is the vote label the network reported for the remaining validators; we read it as "had not voted when the transaction was decided", which is our interpretation and not something the receipt states. No validator voted to disagree in this run.

## Reads after the writes

| Read | Value |
|---|---|
| `rate("USD", "JPY", "2026-11-27")` | `{"base": "USD", "day": "2026-11-27", "fixing_day": "2026-11-27", "quote": "JPY", "rate_e9": 159541845396, "rate_micro": 159541845}` |
| `convert("USD", "JPY", "2026-11-27", 2500000)` | `398854613` |
| `rate("EUR", "USD", "2026-11-28")` | `{}` |
| `rate("EUR", "USD", "2026-11-29")` | `{"base": "EUR", "day": "2026-11-29", "fixing_day": "2026-11-27", "quote": "USD", "rate_e9": 1095700000, "rate_micro": 1095700}` |
| `rate("GBP", "CHF", "2026-11-30")` | `{"base": "GBP", "day": "2026-11-30", "fixing_day": "2026-11-30", "quote": "CHF", "rate_e9": 1096298958, "rate_micro": 1096299}` |
| `indicator("DEU", "FP.CPI.TOTL.ZG", 2023)` | `{"country": "DEU", "indicator": "FP.CPI.TOTL.ZG", "last_updated": "2026-11-11", "value_micro": 5946437, "year": 2023}` |
| `indicator("USA", "NY.GDP.MKTP.CD", 2020)` | `{"country": "USA", "indicator": "NY.GDP.MKTP.CD", "last_updated": "2026-11-11", "value_micro": 21375281000000000000, "year": 2020}` |
| `indicator("XXQ", "NY.GDP.MKTP.CD", 2020)` | `{}` |

## Full transaction hashes

1. `0x682767b7ae4379c563e7ea5e4d753fa5db07fc0ce8e80845ab5a7ea047444e45`
2. `0xd334f8eee89b94211a68c42c2c69d8627da3675aa5e4a42896309e721a4dfdb4`
3. `0x33e92ca92f89878e854d97dc79dc34a9b2c4c1b3abd93a5b5247a963e6a70ef9`
4. `0x60cc0fb530e546cddaace986deeda75be6dd610217cd1a173bc77e1894f04b29`
5. `0xd8bd78cb442404cf54519a2996db6ea3e1e6228bbc8d1de661b1151a686506e5`
6. `0x23ee1360a351b4beba2e83af58e205511a1c0611c44c17f37d7cdd589f5af958`
7. `0x748d124256a069c0e7e259dd4fe3a3dfd05db070f81c89d204165392c07d6b7b`
8. `0x4bee19d8392c8803f4c2eb53a7da55caf16f91afb43af72418828c45ae8d3de4`

## What this run shows, and what it does not

* The numbers can be checked by hand. The ECB fixing for 27 Nov 2026 was 1 EUR = 1.0957 USD and 174.81 JPY, so 1 USD = 174.81 / 1.0957 = 159.541845… JPY. The contract stored `rate_micro` 159541845.
* The Saturday request rolled back and the later read of that key is `{}`: nothing was stored for a day without a fixing.
* The Sunday request with a 3-day lookback stored `fixing_day` 2026-11-27, the Friday.
* The World Bank values match the API answers captured the same day: 5.94643667725823 became 5946437 (×1e6, rounded) and 21375281000000 kept every digit.
* Not shown live: the one-source-down and two-sources-disagree paths. Both sources were up and in agreement during the run, so those paths are covered by the unit tests only (`tests/test_glfx.py`, mocked HTTP).
* The log does not say which of the two FX sources each validator reached. The agreed result is the same either way, by design.
* Studionet is a test network run by GenLayer. This is not a mainnet or Bradbury/Asimov testnet deployment.
