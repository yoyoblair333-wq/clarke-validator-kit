# gledgar: consensus-safe SEC EDGAR facts for GenLayer Intelligent Contracts

A small, dependency-free library that lets any Intelligent Contract ask the US SEC's EDGAR system
three kinds of question through its public, key-free JSON APIs, and get an answer validators agree
on **exactly**:

```python
edgar_filing("320193", "0000320193-26-000026")
# {"found": True, "cik": "0000320193", "accession": "0000320193-26-000026", "form": "10-K",
#  "filing_date": "2026-11-03", "report_date": "2026-09-26", "accepted": "2026-11-03T13:05:15Z", "items": ""}
edgar_first_filing("320193", "8-K", "2026-10-01", "2026-11-30", "2.02")
# {"found": True, "accession": "0000320193-26-000024", "filing_date": "2026-11-02", "items": "2.02,9.01", "count": 1, ...}
xbrl_fact("716634", "us-gaap", "Revenues", "USD", "2011-01-01", "2011-12-31", "2026-11-30")
# {"found": True, "filings": 4,
#  "first":  {"value_micro": 245805000000000, "accession": "0000716634-12-000005", "form": "10-K", "filed": "2012-03-15"},
#  "latest": {"value_micro": 254430000000000, "accession": "0001562762-15-000083", "form": "10-K", "filed": "2015-03-17"}, ...}
```

It ships with an example contract, **EdgarCovenants**: covenants and milestones that settle on
EDGAR facts ("release the escrow if the company files its 10-K by 25 November", "refund if fiscal
2026 revenue as first reported is below 450 billion USD").

Status: `genvm-lint check` passes (lint and validation, EdgarCovenants: 7 methods). Tests: **120 passed**
(GenVM v0.2.16 SDK, genlayer-test 0.29.2), on SEC payloads captured through studionet validators.
Deployed and exercised on studionet: [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

It complements [glfeeds](../glfeeds) (prices, weather), [glfx](../glfx) (ECB rates, World Bank
data) and [glgit](../glgit) (GitHub facts). Like glfx and glgit it asks for exact equality,
because it only reads records that are already filed and fixed.

## Why this source is hard to agree on

| Problem | What gledgar does |
|---|---|
| A filing accepted a minute ago may be in the index one validator reads and not in the next one's | Every date window must close at least **2 days before the transaction's UTC date**, and only filings whose EDGAR filing date is inside the window count. The cut-off comes from the transaction, so every validator applies the same one |
| Company names, tickers and addresses change; tickers are even reused | Companies are identified only by their **CIK**, filings only by their **accession number**. Neither ever changes. Ticker lookup is deliberately not offered |
| The filing index carries fields that describe SEC's processing rather than the filing (document size, XBRL flags, descriptions; on 4 Dec 2026 `isXBRLNumeric` was `null` on Apple's older rows and `1` on newer ones) | The agreed result keeps only fields fixed at acceptance: accession, form, filing date, report date, acceptance time, 8-K items |
| The XBRL API's `frame` label sits on only one row per period, and which row depends on the latest filing: on 4 Dec 2026 Apple's `CY2024` revenue frame was on the row from the 2026 10-K, not the 2024 10-K that first reported the figure | `frame`, `fy`, `fp`, labels and entity names are never read. A fact is selected by its exact period (start, end), unit and filing |
| The same number appears in many filings, and is sometimes restated (Reading International's 2011 revenue: 245,805,000 in the 2012 10-K, 254,430,000 in the 2015 10-K) | `xbrl_fact` returns **both** the value as first reported and as last reported on or before `as_of`, each with its accession number. The contract chooses which one counts. Nothing filed after `as_of` can change the answer |
| Amendments | A form must match **exactly**. `10-K` is the original annual report; a `10-K/A` amendment or an `NT 10-K` late notice does not satisfy it. Ask for `10-K/A` if an amendment is what counts. XBRL values from amendments (`10-K/A`, `10-Q/A`) do count as reported values, and are visible as such in `form` |
| JSON numbers become floats | **No floats.** JSON is parsed with numbers kept as text; values are scaled to integers ×1e6 by hand (`value_micro`) |
| SEC refuses traffic it considers an undeclared automated tool, with an HTML `403` | **Three outcomes, never two.** Only the SEC's own clean `404` (an S3 `NoSuchKey` answer that names the exact key requested) means "does not exist". A 403, 429, 5xx, a redirect, a 404 without that body, invalid JSON or an oversized body is **unknown** (`{}`). A refused validator can never vote "not filed" |
| Old windows are not in the main index | The index holds the newest 1,000 or so filings; older ones are on extra pages that the index lists with their date range. gledgar reads only the pages whose range overlaps the question (at most 3), so the answer does not depend on where the split falls |
| A leader could claim "not filed" or "unknown" to force a breach or block a payout | Validators repeat the read. One that finds the filing disagrees with "not found"; one that gets an answer disagrees with `{}`. An outage reverts the settlement and leaves the covenant open |

The consensus rule is strict equality: the leader produces a small canonical dict, each validator
runs the same read and agrees only if its own dict is **equal**. No LLM is involved: EDGAR serves
everything gledgar answers as structured JSON, so a model would only add a nondeterministic step.

## SEC access policy and the User-Agent

SEC asks automated clients to declare themselves in the `User-Agent` header with a contact address,
and to stay under 10 requests a second. Every request gledgar makes sends:

```
User-Agent: gledgar/1 clarke-validator-kit info@foreignriches.com
Accept: application/json
```

What we checked on 4 Dec 2026, through a studionet probe contract (transaction hashes in
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md)):

* `gl.nondet.web.get(url, headers={...})` does forward custom headers: an echo service received
  exactly the `User-Agent` and `Accept` the contract set. Without them GenVM sends `User-Agent: reqwest`.
* SEC answered **403 "Your Request Originates from an Undeclared Automated Tool"** to every
  User-Agent we tried that contained a URL (`https://github.com/...`, and also `github.com/...`
  without the scheme), on repeated attempts. Name plus email (`gledgar info@...`,
  `ForeignRiches info@...`, `gledgar/1 clarke-validator-kit info@...`) got `200`. So the project
  is named in the header rather than linked: the repository is
  https://github.com/yoyoblair333-wq/clarke-validator-kit.
* SEC also answered `200` to GenVM's default `User-Agent: reqwest`. gledgar declares itself anyway,
  because that is what the policy asks for and because undeclared traffic is what SEC says it
  limits first.
* A call reads 1 URL (`edgar_filing` and `edgar_first_filing` read up to 1 + 3 pages for windows
  older than the main index). With 5 validators that is about 5 to 20 requests per transaction,
  spread over seconds, from different machines. Contracts should store what they read, as
  EdgarCovenants does.

## Use it

GenVM contracts deploy as one file, so the library is inlined. Put `# @@GLEDGAR@@` in your contract
under `from genlayer import *`, `import json, re` and `from datetime import date, timedelta`, then
run `python build.py` (it writes `contracts/<name>.py` from `src/<name>.py`).

```python
@gl.public.write
def release_on_10k(self, deal_id: int) -> None:
    d = self.deals[deal_id]
    r = edgar_first_filing(d.cik, "10-K", d.window_start, d.deadline)   # deadline >= 2 days ago
    if not r:
        raise gl.vm.UserError("[EXPECTED] EDGAR gave no agreed answer; try again later")
    if r["found"]:
        ...pay d.beneficiary, record r["accession"]...
    else:
        ...refund d.creator...
```

Always handle all three outcomes: a dict with `found: True`, a dict with `found: False`, and `{}`.

### API

| Function | Result when found | Endpoint |
|---|---|---|
| `edgar_filing(cik, accession)` | `{"found": True, "cik", "accession", "form", "filing_date", "report_date", "accepted", "items"}` | `data.sec.gov/submissions/CIK##########.json` (+ older pages if the accession year needs them) |
| `edgar_first_filing(cik, form, from_day, to_day, item="")` | same fields plus `"count"`: matching filings in the window | same |
| `xbrl_fact(cik, taxonomy, concept, unit, start, end, as_of)` | `{"found": True, "cik", "taxonomy", "concept", "unit", "start", "end", "as_of", "filings", "first", "latest"}` | `data.sec.gov/api/xbrl/companyconcept/CIK##########/<taxonomy>/<concept>.json` |

* `cik` is the company's SEC Central Index Key, as digits (`"320193"` or `"0000320193"`); results
  carry the 10-digit form.
* `accession` is `0000320193-26-000026` (the 18 digits without dashes are also accepted). Its first
  part is whoever submitted it, which can be a filing agent, so it is looked up in the company's own index.
* `form` is an EDGAR form type: `10-K`, `10-Q`, `8-K`, `20-F`, `10-K/A`, `NT 10-K`, `DEF 14A` and so on, matched exactly.
* `item` (optional) is an 8-K item number such as `2.02` (results of operations) or `5.02`
  (officer changes); 8-Ks before August 2004 used single numbers such as `12`. Items are as EDGAR lists them.
* `from_day` / `to_day` / `as_of` are `YYYY-MM-DD` EDGAR filing dates (US Eastern business days).
  `to_day` and `as_of` must be at least 2 days before the transaction's UTC date.
* "First filing" is the earliest filing date in the window; ties go to the lower accession number.
* `accepted` is EDGAR's acceptance timestamp as the API publishes it (with a `Z`); gledgar reports
  it but does not use it in any rule. The filing date is the legally relevant date.
* `taxonomy` is `us-gaap`, `ifrs-full`, `dei` or `srt`; `concept` is the element name, case-sensitive
  (`Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax`, `EarningsPerShareDiluted`,
  `Assets`); `unit` is as SEC lists it (`USD`, `USD/shares`, `shares`, `EUR`).
* `start` and `end` are the tagged period. Leave `start` empty for a point-in-time value
  (`Assets` at a balance-sheet date). Use the company's own fiscal dates: Apple's fiscal 2026 runs
  2025-09-28 to 2026-09-26.
* `first` / `latest` are `{"value_micro", "accession", "form", "filed"}`. Only periodic reports
  count: `10-K`, `10-Q`, `20-F`, `40-F`, `10-KT`, `10-QT` and their `/A` amendments.
  `filings` is how many such filings reported that period by `as_of`. If one filing reports two
  different values for the same period and unit, the answer is unknown.
* `value_micro` is the value ×1e6, rounded half away from zero. EPS 7.46 is `7460000`.
* `{"found": False}`: no such filing in the window / accession not in the company's index / not
  reported for that unit and period by `as_of` / CIK or concept unknown to SEC.
* `{}`: unknown. Do not settle on it.
* Bad arguments raise `gl.vm.UserError` starting with `[EXPECTED]`.

Pure helpers you can reuse or test: `ge_dec`, `ge_json`, `ge_classify`, `ge_parse_rows`,
`ge_parse_index`, `ge_parse_concept`, `ge_cik`, `ge_form`, `ge_accession`, `ge_fact_args`.

## EdgarCovenants (example contract, `src/edgar_covenants.py`)

* `add_filing_covenant(cik, form, window_start, deadline, item, beneficiary)`: "a filing of this form (with this 8-K item) appears between these dates"
* `add_metric_covenant(cik, taxonomy, concept, unit, start, end, as_of, op, threshold_micro, basis, beneficiary)`: "the reported value is `>=` or `<=` the threshold", on the value as `first` reported or as `latest` reported by `as_of`
* `settle(id)`: from 2 days after the deadline, anyone can settle. `met` gives outcome `release`, `breached` gives `refund`; the evidence (accession, filing date, value, both first and latest values) is stored. Unknown reverts and the covenant stays open. A settled covenant is final
* `verify_filing(cik, accession)`: stores a filing that exists, once; "not found" is returned but not stored
* `covenant(id)`, `covenant_count()`, `filing(cik, accession)`: views

The example records outcomes; it does not move tokens. A payment contract reads `covenant(id)`.
Note the policy choice in `settle`: a metric that the company never reported for that period by
`as_of` counts as breached, and so does an unknown CIK. Change that if your agreement says otherwise.

## Tests (`tests/test_gledgar.py`, 120)

* **Real payloads:** nine SEC response bodies captured on 4 Dec 2026 through a studionet contract,
  stored gzipped in `tests/fixtures/` with their SHA-256 and the capture transaction in
  `MANIFEST.json`: Apple's filing index and its older page (1,001 + 1,287 filings), Reading
  International's index (a real 10-K followed by two 10-K/A amendments), three companyconcept
  answers (Apple revenue and diluted EPS, Reading International revenue with restatements and
  10-Q/A amendments), both kinds of SEC 404 and the SEC 403 refusal page
* **Pure:** decimal scaling, User-Agent rules, CIK / form / accession checks, the 404/403 classifier
  (7 unknown shapes), index parsing (mutable fields ignored, 9 malformed-row cases, ragged tables,
  bad page lists), concept parsing (first vs latest on a real restatement, real 10-Q/A, unit /
  period / as_of not reported, moving `frame` ignored, non-periodic forms ignored, one filing with
  two values, 9 bad payloads)
* **Contract, filing covenants (direct mode):** 10-K by deadline met; 8-K item; `10-K/A` and `8-K/A`
  not counted as originals; a real late 10-K breached and met with a later deadline; older page read
  for 2004 and 2014 windows and not read for recent ones; older page down and too many pages unknown;
  unknown CIK; 6 outage and refusal shapes revert and stay open; a refused validator does not confirm
  a breach; a validator seeing another index rejects; settled is final; too early; 8 input rules
* **Contract, metric covenants:** revenue met, EPS breached and the reverse operator, first vs latest
  on the real restatement, concept never reported, not reported by `as_of`, outages revert, a validator
  seeing a restated value rejects, input rules
* **Contract, verify_filing:** found, stored and served from storage; agent-filed accession; 2014 accession
  via the older page; not found not stored; a filing inside the settle window is unknown; refusal reverts

```
pip install -r requirements-dev.txt
python build.py && python -m pytest              # 120 passed
genvm-lint check contracts/edgar_covenants.py    # lint + validation passed
```

## Live evidence

EdgarCovenants was deployed to GenLayer studionet on 4 Dec 2026 and sent 24 transactions against
the real SEC endpoints. All 24 were decided `MAJORITY_AGREE` with no validator disagreeing: 23
executed and 1 was refused as designed (a deadline inside the 2-day settle window). Nine covenants
settled: 5 met (Apple's fiscal 2026 10-K by 25 Nov, its results 8-K with item 2.02, Reading
International's 10-K by 15 Apr, Apple's fiscal 2026 revenue above 450 billion USD, Reading
International's restated 2011 revenue on the `latest` basis) and 4 breached (an Apple 10-K/A that
was never filed, Reading International's 10-K by 16 Mar, Apple's fiscal 2025 diluted EPS of 7.46
below 8.00, and the same 2011 revenue on the `first` basis). Contract address, every transaction
hash, the returned values, the reads and the earlier capture and User-Agent probe are in
[docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md); the raw records are `docs/live/run.json` and
`docs/live/probe.json`. To repeat it: `python scripts/live_run.py` (needs `genlayer-py` 0.19 or
newer; the throw-away key is kept outside the repository).

## Limits

* **US SEC filers only**, and only what EDGAR's JSON APIs expose: the filing index and XBRL facts
  that SEC extracts (no dimensional facts, no text of the filing). A covenant on wording in a filing
  would need an LLM step with verbatim-quote checks; gledgar does not offer one.
* **Filing date, not "on time".** gledgar says when EDGAR dated a filing. Whether that was within a
  company's legal deadline (which depends on filer status, holidays and Rule 12b-25 extensions) is for
  the contract to encode in its window. SEC can, rarely, adjust a filing date after the fact (for
  example on a hardship exemption); the 2-day settle window does not protect against that.
* **The 2-day settle window is a judgement call.** It covers EDGAR's dissemination delay and the
  evening filings that receive the next business day's date. An XBRL processing delay longer than
  that, or SEC reprocessing a filing's XBRL, would make validators disagree (safe: the call reverts)
  or change a later answer.
* **"Not found" can change** for `edgar_filing` (a filing accepted later) and for a CIK or concept SEC
  has not published yet. EdgarCovenants stores only positive filing facts; for covenants, "not found"
  is final only because the window has closed.
* **XBRL is as tagged by the company.** The same economic figure can sit under different concepts
  (Apple tags revenue as `RevenueFromContractWithCustomerExcludingAssessedTax`, Reading International
  as `Revenues`), and a company can switch concepts between years. Check the company's own tags first.
* **One source.** SEC is the only publisher. If data.sec.gov is down or refuses validators, calls
  return `{}` and covenants stay open until it answers.
* **Page limits.** Up to 3 older index pages per question; larger histories give `{}`. Responses over
  4 MB give `{}`. The largest body read in testing was 208 KB.
* **SEC policy can change.** If SEC tightens its User-Agent rules, the answers become 403s, which
  gledgar treats as unknown (the safe direction) until the header is updated.
* SDK: written and tested against the GenVM v0.2.16 Python SDK, the version the test runner and
  studionet accepted. It has not been run against a later SDK.

MIT licensed.
