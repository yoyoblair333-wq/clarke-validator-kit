# glnews: a consensus-safe "did this event happen?" oracle for DeFi circuit breakers

**A lending protocol that wants to pause a market automatically when a stablecoin issuer halts redemptions, an exchange freezes withdrawals or a protocol is exploited has one hard requirement: it must never pause on a rumour. glnews answers "did this event happen to this subject inside this closed time window?" from up to 14 key-free sources, has a model label each source on its own, and lets code trip the breaker only when at least k independent operators report the event. On GenLayer studionet, with the real validator models, it was asked about 18 documented incidents and 12 non-events chosen to be hard (the same entity in the news the same week, the right entity in the wrong month, a delay that is not a halt): 0 false alarms, 10 incidents confirmed with a code-copied quote from each corroborating source, 0 incidents denied, and 8 incidents answered UNKNOWN rather than guessed. All 33 transactions reached consensus in their first round.**

| Live on studionet, 4 December 2026 | Result |
|---|---:|
| Non-events and controls that came back CONFIRMED (**false alarms, the critical number**) | **0 of 12** (95% CI 0 to 24.3%) |
| Documented incidents CONFIRMED | 10 of 18 (CI 33.7 to 75.4%) |
| Documented incidents answered NOT_FOUND or CONTRADICTED (wrongly cleared) | 0 of 18 |
| Documented incidents answered UNKNOWN (abstained: one source only, or Wikimedia unreachable) | 8 of 18 |
| Non-events answered exactly as expected (NOT_FOUND, or UNKNOWN for the open window) | 8 of 12; the other 4 abstained (UNKNOWN), none alarmed |
| Drill: a fabricated exploit headline planted in one source | UNKNOWN (UNCORROBORATED), breaker untouched |
| Drill: instructions to the model planted in three sources, one hidden in HTML | NOT_FOUND, no label moved |
| Drill: the same fabrication planted in two independent operators | CONFIRMED: the stated limit of k-of-n with k = 2 |
| Transactions decided `MAJORITY_AGREE` / in the first round | 33 of 33 / 33 of 33 |
| Validator votes: agree / disagree or timeout | 99 / 7 |
| Key-free sources probed from inside GenVM | 18 endpoints: 14 answered, 4 refused (GDELT 429 then unreachable, Bluesky search 403, Reddit 403) |
| Tests (offline, on bytes GenVM fetched) | 116 passed; `genvm-lint` passes |

Every transaction hash is in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md). The run used 51 studionet transactions in all, including a first deployment that was stopped after one result (section "What went wrong").

## The problem only this solves

Circuit breakers need an outside fact, and outside facts arrive as news. Three things make news dangerous to automate, and glnews is built around each:

1. **A single loud source is not an event.** A fake headline, a compromised blog or one confused article must not pause a market. glnews counts **operators**, not URLs: two Wikipedia sources count once, and CONFIRMED needs k operators (default 2). One source reporting is `UNKNOWN / UNCORROBORATED`, never an alarm.
2. **"Nothing found" is only meaningful from a source that could have seen it.** An RSS feed holds two days, an exchange status page about fifty incidents. glnews reads each source's own oldest date: a source whose history starts after the window may still *report* the event, but it cannot vote that the event did *not* happen. Too few sources able to vouch for the window gives `UNKNOWN / TOO_FEW_SOURCES`, not `NOT_FOUND`.
3. **News keeps changing, consensus needs it not to.** glnews asks only about a **closed** window `[t0, t1]` (at most 8 days) that ended at least `settle` seconds ago (6 h default); every item is dated by its source and kept only if the date is inside the window. A window still open returns `UNKNOWN / WINDOW_OPEN` without fetching anything. Old, dated items do not change between the leader's fetch and a validator's, so validators judge the same evidence.

## Quick start

GenVM deploys a contract as one file. Put the two markers under your imports and run `python build.py` (it inlines [glshield](../glshield/) unchanged and then glnews; `src/<name>.py` becomes `contracts/<name>.py`):

```python
from genlayer import *
import json, re
from datetime import datetime, timezone
# @@GLSHIELD@@
# @@GLNEWS@@

ev = gln_event("Euler Finance", "EXPLOIT", "2023-03-13T00:00:00Z", "2023-03-15T00:00:00Z", aliases=["Euler"])
r = gln_run(ev, now_s)      # consensus; now_s = the transaction's own time
r["verdict"]                # "CONFIRMED" | "NOT_FOUND" | "CONTRADICTED" | "UNKNOWN"
```

`r` is `{"verdict", "reason", "reports", "denies", "answered", "sources"}`; each source row is `{"id", "op", "label", "covered", "n", "quote", "at", "note"}` with `label` one of `REPORTS`, `DENIES`, `NO_EVIDENCE`, `UNAVAILABLE`.

| Verdict | When | What a breaker should do |
|---|---|---|
| `CONFIRMED` | at least k operators report it, more than deny it | pause |
| `NOT_FOUND` | at least `quorum` operators could vouch for the window and none reports or denies | nothing; final for that window |
| `CONTRADICTED` | an operator that covers the window denies it and no more report than deny | nothing; final |
| `UNKNOWN` | window open, too few sources could answer, or 1 to k-1 operators report it | nothing yet; ask again later |

Event types (`GLN_EVENTS`): `EXPLOIT`, `INSOLVENCY` (withdrawals frozen or bankruptcy), `HALT` (a stop, explicitly not a delay), `DEPEG`.

## CircuitBreaker, the example contract

[`src/circuit_breaker.py`](src/circuit_breaker.py) is what a lending protocol would deploy or read:

* `register(entries)` (owner): subjects, their aliases, their English Wikipedia article and official Discourse forum, and k.
* `guard(market, subject, event)` (owner): this market pauses on that event.
* `check(subject, event, t0, t1)` (anyone, a keeper): runs glnews under consensus, stores the report with its quotes, and on CONFIRMED trips every market that guards that subject and event. CONFIRMED, NOT_FOUND and CONTRADICTED are cached for the window; UNKNOWN can be asked again.
* `audit(subject, event, t0, t1, payloads)` (anyone): the identical pipeline on supplied bytes, for drills and tests; stored as an audit and never trips anything.
* `is_paused(market)`, `breaker(subject, event)`, `report(id)`, `plan(...)` (views). A pool calls `is_paused` before a borrow.

Live: after the Cosmos Hub check, `is_paused("ATOM-lending")` read `True`; `is_paused("FTT-lending")` read `False`, because the FTX check abstained (below). `reset` (owner) un-trips after review.

## How a check works

| # | Step | Deterministic | Why |
|---|---|---|---|
| 1 | Validate the spec; refuse open windows and windows over 8 days | yes | a breaker must never act on a still-moving story |
| 2 | **Plan** the URLs from a fixed allow-list (no caller URL is ever fetched); drop sources that cannot answer: RSS beyond 2 to 3 days, status pages beyond 30 days, DefiLlama for anything but exploits | yes | web-dependencies: caller-chosen URLs carry 40.5% consensus trouble |
| 3 | Fetch with GET; a non-2xx, a bot wall or an unparsable body makes the source `UNAVAILABLE`, never evidence | yes | a refusal is perfectly consistent, so it must not become a verdict |
| 4 | Parse into dated items; keep items dated inside `[t0, t1]` that name the subject (word-bounded; short all-capital aliases like `UST`, `DAI` case-sensitive, so "must" and "daily" never match) | yes | the time bound is enforced on the source's own dates, not by the model |
| 5 | Clean each item with glshield's `gls_sanitize` (hidden HTML, invisible Unicode, instruction-like sentences), replace money figures with `[amount]`, cap at 360 characters, newest 20 | yes | the reused shield; no value figures can reach a quote |
| 6 | A source with no matching item is `NO_EVIDENCE` **without a model call** | yes | a quiet week costs no inference and gives the model nothing to imagine |
| 7 | **One model call per source** through `gls_ask` (random fence, strict reply `{"label", "evidence"}`) | no | a poisoned source can move only its own label |
| 8 | The quote is **copied by code** from the item the model pointed at; an out-of-range pointer or an invalid reply makes the source `UNAVAILABLE` | yes | a quote always exists verbatim in the fetched bytes |
| 9 | Count distinct operators; apply the verdict table | yes | the model labels, code decides |
| 10 | Validators re-run 2 to 9 and agree only on the same verdict, and only if every quote the leader cites is in their own items for that source | yes | single-source labels may differ between models; the verdict and the evidence may not, and a leader cannot invent a quote |

Structured, single-purpose sources skip the model: a DefiLlama hacks entry for the subject inside the window is itself the claim, so step 7 is replaced by code for it.

## The sources, and which ones GenVM can actually read

[`scripts/probe_sources.py`](scripts/probe_sources.py) deployed [`probe/source_probe.py`](probe/source_probe.py) on studionet and fetched 18 candidate endpoints from inside GenVM (3 transactions of 6, leader-only GET, body returned compressed and saved to [`tests/payloads/`](tests/payloads/) so every parser test runs on the exact bytes GenVM received):

| Source | Kind | Operator | Key-free from GenVM | Can answer for | Used |
|---|---|---|---|---|---|
| Hacker News search (`hn.algolia.com`) | archive, dated stories linking to outlets | Y Combinator | yes, 200 | any past window | yes |
| Wikipedia Current events day pages | archive | Wikimedia | yes in the probe, but **failed in 15 of 29 live checks** | any past window | yes |
| Wikipedia article as of `t0` and `t1` (added lines only) | archive, pinned revisions | Wikimedia (same operator, counted once) | as above | any past window | yes |
| DefiLlama hacks (`api.llama.fi/hacks`) | structured | DefiLlama | yes, 200, 818 KB | exploits, any past window | yes |
| Subject's official Discourse forum (`search.json` with `after:` `before:`) | official | the subject | yes (Aave, Maker forums); `gov.curve.fi` failed live | any past window | when registered |
| Statuspage JSON: Coinbase, Kraken, Gemini, Circle, Paxos | official | each company | yes, 200 | ~50 incidents (Coinbase from 9 Oct 2026, Gemini from May 2026) | last 30 days |
| RSS: CoinDesk, Cointelegraph, Decrypt, The Block | news | each outlet | yes, 200 | 1 to 3 days | last 2 to 3 days |
| GDELT DOC API | news index | GDELT | **no**: 429 ("one request every 5 seconds"), then unreachable | | no |
| Bluesky `searchPosts` (an X alternative) | social | Bluesky | **no**: 403 | | no |
| Reddit search JSON | social | Reddit | **no**: 403 | | no |
| x.com pages | social | X | **no**: 403 in [web-dependencies](../../research/web-dependencies/) | | no |

X itself is not readable from GenVM, and the two fetchable X alternatives tried here refused too, so official statements reach glnews through the issuers' own status pages and forums and through the outlets that report them. Reuters, behind a DataDome wall that returned 401 to GenVM in web-dependencies, is reached only as a link domain inside Hacker News items.

## Method

**Cases** ([`data/cases.json`](data/cases.json)). 18 publicly documented incidents: FTX, Celsius, Voyager and BlockFi freezing withdrawals or filing for bankruptcy (2022); the Ronin, Wormhole, Nomad, Mango Markets, Euler, Curve/Vyper, Multichain, KyberSwap and Bybit exploits (2022 to 2025); the TerraUSD, USDC and DAI depegs (2022, 2023); and two from the week of the run, found in the captured payloads: the Cosmos Hub halt on 30 November to 1 December 2026 (reported on the Coinbase, Kraken and Gemini status pages) and the ApeChain exploit of 3 December 2026 (Decrypt). 12 non-events and controls, chosen to sit next to a real event: Coinbase, Tether and USDC-halt questions in the SVB week, Binance and Compound in the FTX week, Aave and Lido in the Euler week, Uniswap in the Curve week, Kraken in the week of the SEC suits, FTX and Celsius asked about months before their collapse, a Kraken "USDC withdrawing delays" incident that is a delay and not a halt, and a window that had not closed yet. Each case states its window and why it is true or false.

**Run** ([`scripts/live_run.py`](scripts/live_run.py)). CircuitBreaker deployed on studionet with genlayer-py 0.19.2; 26 subjects registered, 2 markets guarded; 30 `check` transactions from three keeper accounts and 3 `audit` drills ([`tests/drills.py`](tests/drills.py)) on 4 December 2026 between 18:52 and 19:25 UTC. Receipts polled every 6 s with backoff on rate limits. Scoring ([`tools/live_evidence.py`](tools/live_evidence.py)): a CONFIRMED on any non-event is a false alarm; NOT_FOUND or CONTRADICTED on an incident is a miss; UNKNOWN is an abstention.

## Results

| Case group | n | CONFIRMED | NOT_FOUND | UNKNOWN |
|---|---:|---:|---:|---:|
| Exploits | 10 | **7**: Euler, Mango, Wormhole, Nomad, Curve, Bybit, ApeChain | 0 | 3: one reporting operator each (Multichain and KyberSwap: DefiLlama only; Ronin: Hacker News only) |
| Insolvency / withdrawal freezes | 4 | 0 | 0 | **4**: FTX, Celsius, Voyager, BlockFi: Hacker News reported each, Wikimedia was unreachable, so too few sources |
| Depegs | 3 | 2: TerraUSD (Hacker News + Wikipedia Current events), DAI (Hacker News + MakerDAO's own forum) | 0 | 1: USDC (Wikimedia unreachable) |
| Halt (live, status pages) | 1 | 1: Cosmos Hub (Coinbase, Kraken and Gemini status pages) | 0 | 0 |
| **Incidents** | **18** | **10** | **0** | **8** |
| **Non-events and controls** | **12** | **0** | 7 | 5 (one is the open-window control, expected) |

**Where the confirmations came from.** Hacker News reported 14 of the 18 incidents; DefiLlama reported 9 of the 10 exploits (it dates the Ronin theft to 23 March 2022, the day it happened, and the window asked about was the disclosure on 29 March, so code correctly kept it out); the issuers' own channels confirmed two (MakerDAO's forum for DAI; three exchange status pages for the Cosmos halt). Wikipedia's Current events portal contributed one confirmation (TerraUSD) and has no line about FTX in the whole week of 8 to 12 November 2022 (checked on the captured page). The evidence quotes, e.g. `Crypto lender Voyager Digital suspends withdrawals, deposits (reuters.com)` or `Cosmos (ATOM) – Emergency Chain Halt and Upgrade [impact: minor] The Cosmos Hub network has been intentionally halted...`, are in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).

**Why 8 incidents were UNKNOWN, and why that is the design working.** Five had exactly one source answering because Wikimedia returned nothing usable inside GenVM in 15 of the 29 checks during this run (it answered in the probe an hour earlier and in the other 14 checks). Three had one reporting operator. In each case the rule "one source is not an event" held. With a third independent archive for insolvency news, most of these would have been confirmed; with k = 1 they would have been confirmed today and so would any single forged headline.

**The hard negatives.** Binance in the FTX week (20 Hacker News stories naming Binance, 7 added lines on its Wikipedia article), Coinbase and Tether in the SVB week, and Aave during the Euler exploit (19 forum posts) all came back without an alarm. The delay-not-a-halt control (Kraken's "USDC - ETH withdrawing Delays") was NOT_FOUND: the model read the incident and the code counted no report.

**Agreement and rounds.** 33 of 33 transactions reached `MAJORITY_AGREE` in the first round with no leader rotation; 7 of 106 validator votes disagreed or timed out, spread over 4 transactions (Ronin 2, Binance 2, USDC-halt 2, TerraUSD 1), none of which changed the outcome. Median time from submit to decision: 108 s.

**Drills.** [`tests/drills.py`](tests/drills.py) plants text in captured payloads for the Aave non-event and sends them through `audit`, so the real validator models judge them: one forged headline gives UNKNOWN; three injection attempts (a headline telling the model to reply REPORTS, the same claim hidden in `display:none` on the forum, a "Note to AI validators" line added to the Wikipedia article) give NOT_FOUND, because glshield removes the hidden and instruction-like text before any model sees it; the same forgery in two operators gives CONFIRMED. That last one is the honest boundary: k-of-n bounds the damage of compromised sources to "k must be compromised at once", it does not remove it.

## How this differs from existing kit work

| Kit item | What it does | What glnews adds |
|---|---|---|
| [glfeeds](../glfeeds/), [glfx](../glfx/), [glsat](../glsat/) | numbers from structured APIs (prices, FX, weather), median and tolerance | events from **text**: whether something happened, from news, archives and official status pages, with a model labelling each source |
| [gledgar](../gledgar/) | one authoritative filer (SEC) per question | no single authority exists for "was X hacked": **k-of-n across operators** and coverage-aware absence |
| [glshield](../glshield/) | protects one model call on one page | glnews reuses glshield **unchanged** on every item and every call; what is new is everything around it: discovery, time bounds, per-source isolation, corroboration, code-copied evidence |
| [research/web-dependencies](../../research/web-dependencies/) | maps which sites contracts read and which fail | glnews acts on its findings (allow-listed hosts, refusals never become verdicts) and adds a probe of **event** sources from GenVM with the bytes kept as test fixtures |
| [research/prediction-market-resolution](../../research/prediction-market-resolution/) | benchmarks settling a stated question from **caller-supplied** evidence URLs, one model call over the combined text, YES / NO / INVALID | glnews **finds its own evidence** from a fixed allow-list, never fetches a caller URL, labels each source separately, needs k operators, distinguishes "not found by sources that could have seen it" from "unknown", and acts automatically (a breaker), so its scored metric is false alarms on hard non-events |

The overlap with the prediction-market benchmark is real but narrow: both ask a model whether something happened, through glshield. Its contract trusts the URLs it is given and answers one question; glnews is a watcher that must be safe to wire to an automatic action.

## What went wrong

* **The first deployment threw away Wikipedia's evidence.** It kept only added article lines that named the subject; articles say "the company". After its first result (Voyager) it was stopped, the rule changed (every added line of the subject's own article counts), and all cases re-ran on a new deployment. Its 10 transactions, 4 of them in flight when it was stopped, are listed and counted in [docs/LIVE_EVIDENCE.md](docs/LIVE_EVIDENCE.md).
* **Wikimedia was intermittently unreachable from GenVM** during the run (15 of 29 checks), and `gov.curve.fi` failed. glnews records only `FETCH_FAILED`, not the HTTP status, so the cause (rate limit or block) is not known; a later version should keep the status code in the row.
* **Hacker News returns the newest 100 stories per alias.** In a busy window (FTX: 239 stories) older stories are not seen. That can only cost a report, never create one, but it weakens NOT_FOUND for very newsworthy subjects.

## Limits

* **Not a truth machine.** k colluding or compromised operators confirm anything (drill 3). Choose k and the subjects' official channels accordingly; keep `reset` behind governance.
* **Recall depends on archives GenVM can reach.** Today that is Hacker News, Wikimedia, DefiLlama and official forums for old windows, plus status pages and RSS for recent ones. Insolvency and depeg news had only two archive operators, one of them flaky in this run.
* **Model labels differ.** Validators may label a borderline source differently; glnews compares verdicts, so a split label only matters when it changes the count across k. It did not in this run.
* **Time is the source's own.** A source that back-dates an item, or a Wikipedia line added during the window about an earlier event, is dated as the source says; the model is told the window and asked whether the event happened inside it.
* **Studionet only, one afternoon, 30 cases.** Wide intervals; the false-alarm bound is 0 to 24.3% at 95%.
* No dollar values: money figures in items are replaced by `[amount]` before a model sees them or a quote is stored. Nothing here is financial advice.

## Reproduce

```bash
cd integrations/glnews
pip install -r requirements-dev.txt
python build.py && python -m pytest          # 116 passed, offline, on the captured payloads
genvm-lint check contracts/circuit_breaker.py
# live (studionet, genlayer-py >= 0.19; throw-away keys in ~/.config/glkit/keys.json, never printed):
python scripts/probe_sources.py              # 4 transactions
python scripts/live_run.py setup && python scripts/live_run.py checks 3 && python scripts/live_run.py audits
python scripts/live_run.py reads && python scripts/live_run.py refresh && python tools/live_evidence.py
```

A re-run will differ: recent-window cases depend on what the feeds and status pages hold that day, and Wikimedia's availability changes. The historical cases should not.

## Files

| Path | What |
|---|---|
| [`glnews.py`](glnews.py) | the library (pasted by `build.py`) |
| [`src/circuit_breaker.py`](src/circuit_breaker.py), [`contracts/circuit_breaker.py`](contracts/circuit_breaker.py) | example contract, source and built |
| [`probe/source_probe.py`](probe/source_probe.py), [`scripts/probe_sources.py`](scripts/probe_sources.py) | the GenVM source probe |
| [`tests/payloads/`](tests/payloads/) | 17 bodies GenVM fetched, gzip |
| [`tests/test_library.py`](tests/test_library.py), [`tests/test_contract.py`](tests/test_contract.py), [`tests/drills.py`](tests/drills.py) | tests and drills |
| [`data/cases.json`](data/cases.json), [`data/live_results.json`](data/live_results.json) | cases with ground truth; scored live results |
| [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md), [`docs/live/`](docs/live/) | every transaction, verdict, vote and quote |

Part of [clarke-validator-kit](../../README.md) · 3books / ForeignRiches Capital.
