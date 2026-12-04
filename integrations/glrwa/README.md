# glrwa: stablecoin and tokenised-fund reserve attestations, agreed on by GenLayer validators

**A lending market that accepts USDT, USTB or USYC as collateral is betting on a reserve report it
never reads. glrwa lets an Intelligent Contract read the issuer's own published reserve figures
(reporting date, total reserves, liabilities, supply, reserve composition, attestor) and agree on
them exactly, and ships ReserveCovenant, a watchdog that flags an asset as under-collateralised or
stale and exposes `is_healthy(id)` for other contracts. On studionet, validators agreed that
Tether's 30 September 2026 attested figures show reserves of 191,451,091,374 USD against
liabilities of 183,496,460,904 USD (10,434 bps, attestor BDO Deutsche Warentreuhand), the same
numbers that appear in BDO's signed report, and the same contract judged Superstate, Hashnote and
TrueUSD reserves from their own feeds in one run.**

```python
rw_latest("tether-usdt")
# {"found": True, "source": "tether-usdt", "issuer": "Tether International", "asset": "USDT", "unit": "USD",
#  "kind": "quarterly", "report_date": "2026-09-30",
#  "reserves_micro": 191451091374000000, "liabilities_micro": 183496460904000000, "equity_micro": 7954630470000000,
#  "coverage_bps": 10434, "attestor": "BDO Deutsche Warentreuhand",
#  "composition": [["Bitcoins", 8367170264000000], ["Precious Metals", 19084651736000000], ...],
#  "document": "https://assets.ctfassets.net/.../ISAE_3000R_-_Opinion_Tether_International_Financial_Figure_30-09-2026.pdf", ...}
rw_report("hashnote-usyc", "2026-11-16")
# {"found": True, "report_date": "2026-11-16", "round": 554, "reserves_micro": ..., "supply_micro": ...,
#  "coverage_bps": 10000, "onchain_tx": "0x...", ...}
rw_report("hashnote-usyc", "2026-11-26")    # US Thanksgiving: no round was published
# {"found": False}
rw_report("hashnote-usyc", "2026-09-01")    # older than the feed's rolling window
# {}   (unknown: the feed no longer shows it, which is not the same as "there was none")
```

Status: `genvm-lint check` passes (lint and validation, ReserveCovenant: 11 methods). Tests: **138 passed**
(GenVM v0.2.16 SDK, genlayer-test 0.29.2), on issuer payloads captured through studionet validators.
Deployed and exercised on studionet: [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

glrwa reports figures exactly as each issuer publishes them, in the issuer's own unit. It does not
price anything, convert currencies, rate issuers or give investment advice.

## The problem it solves

A reserve page is not a price. It is a small balance sheet that an issuer edits by hand or by a
pipeline, on its own schedule, and it has failure modes that a price feed does not:

| What goes wrong with reserve pages | What glrwa does |
|---|---|
| **A half-updated page.** The new quarter's date goes up before the new figures, or one category is edited before the total. A contract that reads it at the wrong minute would declare a healthy issuer insolvent | **Internal-consistency gate.** Every fact must pass the issuer's own arithmetic before validators may agree on it: Tether's top-level categories must add up to total assets *to the dollar*, assets minus liabilities must equal the stated equity, and the figures' date must have exactly one entry in the page's own report index; Superstate's AUM must equal shares x NAV within one cent per million shares; Hashnote's fund balance must equal supply x price within 0.1%; TrueUSD's per-chain supplies must add up to its total. A page that fails is **unknown**, never a breach |
| **A live attestation feed rewrites its timestamp every couple of minutes** (TrueUSD's real-time feed: `updatedAt` moved from 18:37:35 to 18:39:42 between two captures, with identical totals) | The agreed fact keeps the totals, the ripcord flag and the **UTC day** of `updatedAt`, not the second. Validators who see the same totals agree; validators who see different totals disagree and the call reverts |
| **Today's row is a placeholder.** Superstate's daily NAV feed printed a 4 Dec row identical to 3 Dec while the day was still running | A dated daily report must be at least **2 days** before the transaction's UTC date; `rw_latest` picks the newest row on or before that cut-off |
| **Rolling windows.** Hashnote's report feed only serves the newest 45 daily rounds | A date older than the oldest round served is **unknown**, not "no report". A date inside the window with no round (a US market holiday) is a real `{"found": False}` |
| **Figures only in a PDF.** Tether keeps every past quarter's figures only in the signed PDF | Not parsed. See "PDF decision" below: the PDFs are AES-256 encrypted. glrwa offers the issuer's own *index* of those reports instead (date, name, attestor, PDF link) |
| **Bot walls and dead endpoints** (First Digital's page served GenVM a Cloudflare challenge; the old TrueUSD host no longer resolves) | **Three outcomes, never two.** Only a well-formed answer that lacks the asked date is `{"found": False}`. Any non-200, bot wall, invalid JSON or oversized body is `{}`: a refused validator can never vote "no" |
| **JSON floats** (`"totalTrust": 501928900.88`) | Parsed as text and scaled to integers x1e6 by hand; prices x1e18. No float ever touches a figure |
| **A caller-chosen URL** would let anyone point a covenant at a page they control | Sources are fixed in `RW_SOURCES` and named by id. A contract cannot pass a URL |

The consensus rule is strict equality on a small canonical dict. No LLM is involved: every figure
glrwa agrees on is already structured data, so a model would only add a nondeterministic step.

## How this differs from existing kit work

* **[gledgar](../gledgar)** (SEC filings) and **[glfx](../glfx)** (ECB rates, World Bank) read
  documents that a regulator or central bank has *finalised*: the value is fixed once published,
  and the only question is which publication counts. glrwa reads documents that **issuers keep
  editing**: the new problem is telling a page that is mid-edit from a page that is wrong, which is
  why glrwa checks each issuer's own arithmetic before agreeing, a step none of the other readers
  needs. gledgar's "first vs latest" is about restatements of one filed number; glrwa's "latest vs
  dated" is about a moving window of reports, including feeds that forget their own history.
* **[glfeeds](../glfeeds)** reads prices with a tolerance. glrwa never needs a tolerance between
  validators (it compares exact integers) and never reads a market price: coverage is the
  issuer's reserves over the issuer's liabilities, both as published.
* No other kit item produces a **status other contracts can read** (`is_healthy`,
  `is_healthy_within`), or decides **PDF feasibility** with evidence captured through GenVM.

## Sources

Every source was fetched through a studionet contract (GenVM's own `gl.nondet.web.get`) on
4 Dec 2026; status, size, content type and SHA-256 of each answer are in
[docs/live/probe_results.json](docs/live/probe_results.json), the probe transactions in
[docs/live/probe.json](docs/live/probe.json).

**Supported** (key-free JSON, served to GenVM with `200`):

| Source id | Issuer | What it is | Endpoint | Figures used |
|---|---|---|---|---|
| `tether-usdt` | Tether International | Quarterly ISAE 3000R assurance figures shown on tether.to/en/transparency, as the site's own Gatsby page-data | `https://tether.to/page-data/en/transparency/page-data.json` | `ReportDate`, `ReportAssets`, `ReportLiabilities`, `ReportEquity`, the reserve breakdown (12 lines, 7 top-level), the report index (27 reports, 2017 to 2026) with each report's PDF and attestor logo |
| `superstate-ustb` | Superstate | USTB fund, daily NAV | `https://api.superstate.com/v1/funds/1/nav-daily?start_date=&end_date=` | `net_asset_value`, `assets_under_management`, `outstanding_shares` |
| `superstate-uscc` | Superstate | USCC fund, daily NAV | `https://api.superstate.com/v1/funds/2/nav-daily?...` | same |
| (holdings) | Superstate | Latest holdings file per fund | `https://api.superstate.com/v2/funds/{1,2}/holdings` | `as_of_date`, security / asset name, cost or notional value |
| `hashnote-usyc` | Hashnote | USYC daily price reports, each with the on-chain transaction that posted it | `https://usyc.hashnote.com/api/price-reports` | `roundId`, `timestamp`, `balance`, `totalSupply`, `price`, `txhash` |
| `trueusd-tusd` | TrueUSD | Real-time attestation feed (the API behind the TUSD proof-of-reserve adapter) | `https://api.real-time-reserves.verinumus.io/v1/chainlink/proof-of-reserves/TrueUSD` | `totalTrust`, `totalToken`, `updatedAt`, `ripcord`, per-chain supply |

Superstate's OpenAPI document (`https://api.superstate.com/api-docs/openapi.json`, fetched the
same way) marks `nav-daily` and `holdings` as `security: []`, that is, no credential.

**Checked and not supported**, with the reason seen through GenVM:

| Source | What GenVM got | Why not used |
|---|---|---|
| Tether quarterly PDFs (BDO ISAE 3000R) | `200 application/pdf`, 444 KB and 453 KB | AES-256 encrypted (see "PDF decision") |
| Circle (USDC, EURC) transparency page | `200 text/html`, 426 KB | Reserve figures are rendered by script, not in the HTML; the monthly reports are PDFs. Circle's `api.circle.com/v1/stablecoins` (`200`) gives live supply per chain, but supply alone is not a reserve fact |
| First Digital (FDUSD) transparency page | `403`, Cloudflare "Just a moment..." challenge | Bot wall |
| Paxos (USDP, PYUSD, USDG) | WordPress JSON route: `404` (the site is now Framer) | No key-free structured source found |
| Verinumus feed for FDUSD, AUSD, USD1 | `501 {"Error":"Not Implemented"}` | The feed carries TrueUSD only |
| `api.real-time-attest.trustexplorer.io` (old TrueUSD host) | request failed (`SENDING_REQUEST`) | Retired |
| Ethena `positions/current/collateral` | `200`, `{"collateral":[],"totalBackingAssetsInUsd":4730643309.4}` | Empty breakdown, one float, no date: nothing to date a report by |
| Tether `transparency.json` | `200`, live circulation by chain | Live supply only; the dated reserve figures come from the page-data above |

## PDF decision

The task allowed reading PDFs if GenVM can fetch them and parsing is deterministic. We checked
both, through GenVM, with a probe contract ([docs/live/pdf_probe_contract.py](docs/live/pdf_probe_contract.py),
transaction in [docs/live/pdf_probe.json](docs/live/pdf_probe.json)):

* **GenVM fetches them.** Both Tether reports (30 Sep 2026 and 30 Jun 2026) came back `200
  application/pdf`, complete, with stable SHA-256s (`65078231…` and `aa732247…`). `zlib` is
  importable inside GenVM.
* **But they are encrypted.** Both carry a `/Encrypt` dictionary: Standard security handler,
  revision 6, `AESV3` (AES-256), with an empty user password. Of 139 and 143 streams, 0 and 1
  inflated: the rest are ciphertext. The Python standard library in GenVM has no AES, so a
  contract would have to ship a pure-Python AES-256 and the R6 key derivation, then a PDF text
  layer. The second report also has no `/ToUnicode` maps, so its text depends on font encodings.
* **What the PDF says, checked offline.** Decrypted outside GenVM (pypdf), the 30 Sep 2026 report
  states "The Reserves for Tether tokens in circulation amount to US$ 191,451,091,374" and "The
  liabilities of the Company amount to US$ 183,496,460,904", and lists "Total Assets
  (1+2+3+4+5+6+7) 191,451,091,374": exactly the figures glrwa reads from the JSON page-data.

Decision: **no figure is read from a PDF.** The PDF route is deterministic in principle but
needs cryptography and layout code larger than the rest of glrwa, for one issuer. Past Tether
quarters are therefore marked unsupported for figures: `rw_report("tether-usdt", "2026-06-30")`
returns `{}` (unknown), and `rw_documents("tether-usdt")` returns the issuer's own index of the
27 reports with dates, report names, attestors and PDF links.

## Use it

GenVM contracts deploy as one file, so the library is inlined. Put `# @@GLRWA@@` in your contract
under `from genlayer import *`, `import json, re` and `from datetime import date, timedelta`, then
run `python build.py` (it writes `contracts/<name>.py` from `src/<name>.py`).

```python
f = rw_latest("superstate-ustb")
if not f:
    raise gl.vm.UserError("[EXPECTED] no agreed reserve report; try again later")   # unknown: never judge
if not f["found"]:
    ...                                         # the source published nothing in its window
elif f["coverage_bps"] < 10000 or rw_age_days(f["report_date"]) > 3:
    ...                                         # pause new borrowing against this asset
```

### API

| Function | Result when found |
|---|---|
| `rw_latest(source)` | the typed fact below, for the newest report validators can agree on |
| `rw_report(source, report_date)` | the typed fact for one dated report |
| `rw_documents(source)` | `{"found": True, "source", "reports": [{report_date, report_name, attestor, document}, ...]}` (Tether only) |
| `rw_holdings(source)` | `{"found": True, "source", "unit", "as_of", "composition", "total_micro"}` (Superstate funds) |

The typed fact, the same shape for every issuer:

* `report_date`: `YYYY-MM-DD`. Tether: the quarter end. Superstate: the NAV date. Hashnote: the
  UTC day of the round's timestamp. TrueUSD: the UTC day of `updatedAt`.
* `reserves_micro`: Tether total assets; fund AUM; Hashnote fund balance; TrueUSD `totalTrust`.
* `liabilities_micro`: what the tokens or shares are owed. Tether: reported liabilities. Funds:
  supply x price (shares x NAV). TrueUSD: `totalToken`.
* `supply_micro`: tokens or shares outstanding (`0` for Tether: its quarterly figures do not state it).
* `coverage_bps`: reserves / liabilities in basis points, rounded half up, so a fund whose AUM is a
  few micro-dollars below shares x NAV reads 10000, not 9999.
* `composition`: `[[category, amount_micro], ...]` sorted by name. Tether: its breakdown, sub-lines
  written `"Parent / Line"`. TrueUSD: supply per chain. Funds: empty here (see `rw_holdings`).
* `attestor`: the name on the report, where the source states one. Tether derives it from the
  attestor logo file it attaches to each report (`BDO_Deutsche_Warentreuhand_Logo.svg.png` gives
  `BDO Deutsche Warentreuhand`; a file not of the form `<Name>_Logo` gives `""`). The fund feeds and
  the TrueUSD feed do not name one: `""`.
* `document`: the signed report (Tether) or the feed URL.
* Extras: `equity_micro`, `report_name` (Tether); `nav_micro` (Superstate); `round`, `price_e18`,
  `onchain_tx` (Hashnote); `ripcord`, `ripcord_details` (TrueUSD).
* All amounts are integers x1e6 in the issuer's unit (`unit`: `USD` for every source here).
* `{"found": False}`: a well-formed answer without that date (a holiday, a future quarter, an empty
  range). `{}`: unknown. Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`.

## ReserveCovenant (example contract, `src/reserve_covenant.py`)

* `watch(source, min_coverage_bps, max_age_days)`: a rule, for example "USDT reserves cover
  liabilities 1:1, from a report no older than 120 days" (`"tether-usdt", 10000, 120`)
* `refresh(id)`: anyone can call it. Reads `rw_latest`, stores `state`: `ok`,
  `under_collateralised` (coverage below the rule, or the feed's ripcord raised) or `stale`
  (report too old); both flags are kept and under-collateralised wins. Unknown reverts and the
  previous status stays
* `audit(id, report_date)`: the same rule on one dated report, stored once
* `index_attestations(source)`: stores the issuer's report index
* For other contracts: `status(id)`, `is_healthy(id)`, and `is_healthy_within(id, today,
  max_status_age_days)`, which also refuses a status nobody has refreshed recently
* Views: `covenant(id)`, `audit_of(id, date)`, `attestation_index(source)`, `covenant_count()`

The example records a status; it does not move tokens.

## Tests (`tests/test_glrwa.py`, 138)

* **Real payloads:** 13 issuer responses captured on 4 Dec 2026 through a studionet contract,
  stored gzipped in `tests/fixtures/` with URL, status, SHA-256 and capture transaction in
  `MANIFEST.json`: Tether's page-data, Superstate USTB and USCC November NAV rows and holdings,
  Hashnote's 45 rounds, two TrueUSD snapshots two minutes apart, plus the Cloudflare wall, the 501
  and the 404 that real endpoints served
* **Pure:** decimal scaling (dollar strings, negative notional values, 18-decimal prices), dates in
  three formats, UTC epoch days, half-up coverage; Tether figures, composition sums, attestor rule
  and report index; every real Superstate row and Hashnote round passing its own arithmetic; 7
  Tether, 6 Hashnote and 5 TrueUSD malformed-payload cases; an unbalanced sheet, categories off by
  1 USD and a half-updated page all unknown
* **Contract (direct mode):** pass, fail and stale on the same Tether report; under-collateralised
  beats stale; settle window for daily rows; ripcord; a live feed going stale; 6 outage shapes on 4
  sources revert and keep the old status; a validator that sees other totals, a refused validator
  and a validator that sees the next quarter all reject; a moving timestamp with the same totals
  agrees; dated audits (pass, stale, stored once, too fresh, holiday, aged out, past Tether quarter
  unknown, future quarter not found); input rules

```
pip install -r requirements-dev.txt
python build.py && python -m pytest              # 138 passed
genvm-lint check contracts/reserve_covenant.py   # lint + validation passed
```

## Live evidence

See [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md) for the contract address, every transaction
hash, the votes, the returned values and the reads; the raw record is `docs/live/run.json`. To
repeat it: `python scripts/live_run.py` (needs `genlayer-py` 0.19 or newer; the throw-away key is
kept outside the repository), then `python scripts/make_evidence.py`.

ReserveCovenant was deployed to GenLayer studionet on 4 Dec 2026 and sent 25 transactions against
the issuers' real endpoints. All 25 were decided `MAJORITY_AGREE` with no validator disagreeing: 23
executed and 2 rolled back as designed (a past Tether quarter whose figures are PDF-only, and a
Hashnote date older than the feed's window). Results:

| Asset | Rule | Report agreed on | Coverage | State |
|---|---|---|---|---|
| USDT | 10000 bps, 120 days | 30 Sep 2026 quarter (BDO Deutsche Warentreuhand) | 10,434 bps | **ok** |
| USDT | 10500 bps, 120 days | same | 10,434 bps | **under_collateralised** |
| USDT | 10000 bps, 60 days | same (65 days old) | 10,434 bps | **stale** |
| USTB | 10000 bps, 3 days | 2 Dec 2026 NAV row | 10,000 bps | **ok** (30 Nov row: stale; 31 Dec 2025 row: stale) |
| USCC | 10000 bps, 7 days | 2 Dec 2026 NAV row | 10,000 bps | **ok** |
| USYC | 9990 bps, 3 days | round 565, 2 Dec 2026 | 10,000 bps | **ok** (round 554, 16 Nov: stale; 26 Nov holiday: no round; 1 Sep: unknown) |
| TUSD | 10000 bps, 1 day | live snapshot, 4 Dec 2026 | 10,150 bps | **ok** |
| TUSD | 10200 bps, 1 day | same | 10,150 bps | **under_collateralised** |

Tether's 27-report attestation index was stored on chain as well. The Tether figures match BDO's
signed PDF; the fund figures match the payloads captured through GenVM earlier the same day.

## Limits

* **Issuer-published, not independently verified.** glrwa proves that validators read the same
  figures from the issuer's own source and that those figures are internally consistent. It does
  not prove the reserves exist. Only Tether's figures here come from an attestation report; the
  fund feeds are the funds' own daily figures, and the TrueUSD feed is a real-time attestation
  service's API.
* **Coverage means different things.** For Tether it is assets over liabilities from a quarterly
  report; for the two Superstate funds and USYC it is assets over shares x NAV, which is about
  10,000 bps by construction, so for funds the useful signals are staleness, the consistency gate
  and the composition, not the ratio.
* **One snapshot per page.** Tether and TrueUSD show only their newest figures. During an issuer's
  update, validators can see different versions and the call reverts; it succeeds once the page is
  stable. Past Tether quarters are PDF-only (unsupported for figures).
* **Hashnote forgets.** Rounds older than the feed's window (45 rounds, about nine weeks) are
  unknown. Store what you read, as `audit` does.
* **Holdings are latest-only.** Superstate's holdings endpoint ignores a date parameter (the
  `as_of_date=2026-10-31` request returned the 30 Nov file), so composition cannot be audited for a
  past date.
* **Fixed list of five sources.** Adding an issuer means adding a parser with its own consistency
  check; that is by design.
* **Endpoints can change.** A changed schema gives `{}` (the safe direction) until the parser is updated.
* SDK: written and tested against the GenVM v0.2.16 Python SDK, the version the test runner and
  studionet accepted.

MIT licensed.
