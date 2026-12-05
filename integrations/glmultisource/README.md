# glmultisource: independent evidence channels per validator, tested on 38 prediction markets

**In [research/prediction-market-resolution](../../research/prediction-market-resolution/) every validator read the same Wikipedia page, and HTTP 429 rate limits made the jury abstain on 17 of 38 markets. glmultisource gives each seat its own evidence channel instead. Every seat draws a private nonce, orders a pinned list of channels with it, walks that list under a fall-through rule fixed in advance, and votes only on what its own evidence says. Each fetch is pinned by its SHA-256, only material dated before the market deadline counts, and the leader's evidence is archived by hash for appeals. The pre-registered test ran the same 38 markets through the same contract twice, with one arm reading per-seat channels and a control arm reading Wikipedia only, on studionet at the same time. It failed its main hypothesis. The multi-source arm committed answers on 7 of 38 markets (18%) and the Wikipedia-only control on 17 of 38 (45%). The reason is measurable. Three of the four channels that studionet could reach (Wikipedia, Wikidata, Wikinews) sit behind one Wikimedia rate limiter. A multi-source seat makes up to four requests where a control seat makes one, so it ran into the limit more often: 429 on 59% of the multi arm's leader Wikipedia fetches against 34% for the control. In 69 of 130 multi-arm leader walks, every channel the seat tried returned 429. Channels that look independent did not fail independently. Both arms stayed precise: 7 of 7 committed multi-arm answers and 16 of 17 control answers matched the official resolution, and neither arm committed a wrong answer on the 13 contested markets.**

![Committed answers per arm, and the share of seats that walked and got no evidence](docs/results.png)

Date: 5 December 2026, 01:43 to 02:27 UTC (studionet, chain 61999). Author: 3books / ForeignRiches Capital, Clarke validator operator (Telegram @yoyofx333). Contract: [`src/multisource_resolver.py`](src/multisource_resolver.py), built with the vendored [glshield](../glshield/) and [glevidence](../glevidence/) into [`contracts/multisource_resolver.py`](contracts/multisource_resolver.py). Two deployments of byte-identical code: arm A (multi) [`0x87384F37…`](https://explorer-studio.genlayer.com/address/0x87384F3798E969B7070Acd95E0CdCa5C517A6Fb5), arm B (single) [`0x06445E13…`](https://explorer-studio.genlayer.com/address/0x06445E13Db25b1FF42A464B4e8D2af618B9BA296). Pre-registration: [`data/prereg.json`](data/prereg.json). Every transaction: [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md). One command: `python3 reproduce.py`. Independent verifier: [`verify.py`](verify.py), 29 of 29 checks pass ([`data/verify_report.json`](data/verify_report.json)). Tests: 43 offline (`pytest`). Hashes: [`MANIFEST.json`](MANIFEST.json).

This is a measurement of an oracle mechanism. It is not trading advice and contains no prices or amounts.

## Claims table (pre-registered)

| # | Claim | Pre-set pass rule | Observed | n | Verdict |
|---|---|---|---|---|---|
| E1 | Multi-arm committed coverage on 38 markets (baseline 55%, 21 of 38 in the earlier study) | ≥ 70% | **18.4%** (7 of 38; Wilson 9.2 to 33.4%) | 38 | **not met** |
| E2 | Multi-arm precision | ≥ 90% and Wilson low ≥ 75% | **100%** (7 of 7), Wilson low **64.6%** | 7 | **not met** (too few answers for the bound) |
| E3 | Wrong committed multi-arm answers on the 13 contested markets | ≤ 1 | **0** (2 committed) | 13 | met |
| E4 | Per-seat evidence-failure covariance lower in the multi arm, as registered (a seat that executed and made no model call) | single − multi > 0, bootstrap CI excludes 0 | **+0.071** (CI +0.004 to +0.134) | 422 / 319 seats | met as registered, **but see E4c** |
| E4c | Same, counting only seats that actually fetched (correction decided after seeing the data) | as E4 | +0.081 (CI −0.039 to +0.183) | 194 / 162 seats | not met |
| C1 | Control arm (Wikipedia only), same contract, same markets, same time | descriptive | 17 of 38 committed (44.7%), 16 correct, 1 wrong | 38 | — |
| C2 | Date-filter audit: leader-recorded timestamps after the market's cutoff | 0 | **0** of 51 timestamps in 230 leader records | 230 | met |

Machine-readable: [`data/claims.csv`](data/claims.csv), [`data/summary.json`](data/summary.json).

**Why E4 is reported as met but not supported.** As registered, a seat "fails" when it executed and made no model call. But a validator never fetches when the leader's record is rejected, and a leader with no evidence is always rejected. So in every such round the registered count marks all validators as failed, whatever their own channels would have done. That counts the leader's failure several times over. The multi arm had more of those rounds, so the artifact lowers its covariance. With only the seats that actually walked their list (E4c), the difference has the same sign but its CI includes 0. Both are in `summary.json`. The plain counts point the other way from the hypothesis: a multi-arm seat that walked came back with no evidence 54% of the time, against 31% for a control seat.

## Key numbers, each computed two ways

"Producer" is [`gms/analysis.py`](gms/analysis.py). "Verifier" is [`verify.py`](verify.py), which imports nothing from `gms/` and no GenLayer SDK. It has its own calldata decoder, cutoff arithmetic and Wilson interval, and it reads the raw receipts in [`data/tx/`](data/tx/) and the official answers in [`data/inputs/pmr_questions.json`](data/inputs/pmr_questions.json).

| What | Value | `summary.json` | Second way |
|---|---:|---|---|
| Studionet transactions (budget 89) | 81 | `transactions` | verifier recount: 81 |
| Multi arm: committed / correct / contested wrong | 7 / 7 / 0 | `arms.multi.*` | verifier: same |
| Control arm: committed / correct / contested wrong | 17 / 16 / 0 | `arms.single.*` | verifier: same |
| Precision Wilson lower bound, multi / control | 0.6457 / 0.7302 | `arms.*.precision_ci95` | verifier: within 1e-3 |
| Seats that walked and got no evidence, multi / control | 105 of 194 / 50 of 162 | `arms.*.E4_walked` | verifier recount: same |
| Leader timestamps after cutoff | 0 of 51 | `date_filter_audit` | verifier, own cutoff code: 0 |
| Archived snapshots re-read (hash = file name = receipt; supporting sentence present) | 10 of 10 | [`data/support_checks.json`](data/support_checks.json) | verifier: 10 of 10; 9 of 10 state the deciding fact (below) |

## The problem and the design

GenLayer's jury is meant to be independent judges. When every judge reads the same page through the same egress, one rate limit silences all of them together, and the earlier study's 17 abstentions came mostly from that. The obvious remedy is to give each seat different evidence. Doing that inside consensus raises three problems: how a seat chooses without anyone steering it, how the record stays checkable on appeal, and what a seat does when its source fails.

| Piece | What the contract does | Where |
|---|---|---|
| Seat draw | inside the non-deterministic block each seat draws 16 random bytes; GenVM's non-deterministic random source is a CSPRNG per node (`random_get`, `executor/src/wasi/preview1.rs`, genvm commit `abb71bf`). `order = channels sorted by sha256(sha256("glmultisource/1"‖qid‖arm‖nonce) ‖ channel)`. The leader publishes its nonce, so its order can be recomputed | `gms_order`, `gms_nonce` |
| Pinned list | per market, one URL per channel under a hard-coded host prefix; Wikipedia and Wikidata URLs must request the revision as of the cutoff (`rvdir=older&rvstart=cutoff`), checked in deterministic code. The list's SHA-256 is in every stored record and was recorded in the run log before the first resolve | `gms_check_sources`, [`data/sources.json`](data/sources.json) |
| Date filter | cutoff = end of the deadline day in US EST, `(deadline+1)T04:59:59Z`. Wikipedia and Wikidata: the revision timestamp; Wikinews: the article's `{{date}}`; ESPN: the event time. Anything later or undated is dropped | `gms_parse_*` |
| Fall-through | a source fails on non-2xx, unreadable body, nothing left after the date filter, a glshield status other than OK, or an UNKNOWN answer: next source. YES, NO or INVALID ends the walk. All fail: a leader returns NO_EVIDENCE, which no validator accepts; a validator votes disagree | `gms_seat` |
| Vote | agree iff the leader's record is self-consistent (evidence SHA-256 and CID match its text, every timestamp ≤ cutoff, source allowed for the arm, attempt trail = a prefix of the order its nonce gives, earlier attempts all failed) **and** this seat's own decisive outcome is the same | `gms_leader_ok`, `gms_agree` |
| Pinning | every fetch records its HTTP status, size and the SHA-256 of the raw body (glevidence's `gle_sha256`); the leader returns the exact evidence text the model read with its SHA-256 and IPFS CIDv1, and the stored record keeps the hashes. [`gms/analysis.py`](gms/analysis.py) files the text under [`evidence/sha256/`](evidence/sha256/). A Wikipedia or Wikidata revision id lets an appellant fetch the same bytes again | `gms_get`, `gms_seat` |
| Model call | glshield's `gls_ask`: sanitise, random fence, strict JSON reply `{"outcome": YES/NO/INVALID/UNKNOWN, "basis": ...}`; same task text as the earlier study plus the cutoff | `gms_ask_live` |

Reused code, credited: glshield and glevidence are vendored byte for byte (a test checks this). Passage selection is adapted from the earlier study's `pmr_select`. The ESPN URL form comes from [glsports](../glsports/). The paced, resumable runner and key handling follow [research/decorrelated-consensus](../../research/decorrelated-consensus/) and the earlier study.

## Which channels studionet's validators could reach (2 probe transactions)

Before anything else, a [`SourceProbe`](src/source_probe.py) contract fetched each candidate once from a studionet leader ([`data/probe/`](data/probe/)). The drop rule was fixed in the pre-registration.

| Channel | Probe result | Kept? |
|---|---|---|
| Wikipedia, MediaWiki Action API, revision as of the cutoff | 200 (406 KB for the largest article) | yes |
| Wikipedia REST API (`/page/summary`) | 200, but current content only, no revision as of a date | **dropped** (date filter cannot apply) |
| Wikidata, entity revision as of the cutoff + `wbgetentities` labels | 200 / 200 | yes |
| Wikinews, search with content | 200, but no 2025 or 2026 article found in either test query | kept (rule: 2xx and parseable); it decided 0 answers |
| GDELT DOC 2.0 API | **429** both times ("limit requests to one every 5 seconds"); studionet's shared egress is already over GDELT's limit | **dropped** |
| ESPN scoreboard (glsports' official results feed), 2 sports markets | 200 for single dates (a date-range URL returned 400) | yes, for k04 and k23 |
| glgov feeds (BLS, ECB, World Bank, StatCan) | not probed: none of them answers any of the 38 questions | — |

The 42 candidate Wikipedia titles were fixed in [`data/candidates.json`](data/candidates.json) before the probe, and the first one that existed was used.

## Results

| | Multi arm | Control (Wikipedia only) |
|---|---:|---:|
| Committed YES/NO (of 38) | **7** | **17** |
| ...matching the official resolution | 7 | 16 |
| ...on the 13 contested markets: committed / wrong | 2 / 0 | 3 / 0 |
| Ended `UNDETERMINED` (no majority after 3 rotations) | 30 | 19 |
| Mean rounds per market | 3.42 | 2.63 |
| Votes agree / disagree / timeout | 21 / 271 / 3 | 42 / 177 / 0 |
| Channel that decided the committed answers | Wikipedia 4, Wikidata 2, ESPN 1 | Wikipedia 17 |
| Leader fetches answered 429, Wikipedia | 74 of 126 (59%) | 34 of 100 (34%) |
| Leader fetches answered 429, Wikidata / Wikinews | 74 of 151 / 73 of 115 | — |
| Multi-arm leader walks where **every** channel returned 429 | 69 of 130 | — |

What the record shows:

1. **The channels share one failure point.** Wikipedia, Wikidata and Wikinews are separate hosts but one Wikimedia rate limiter, and every 429 was the same 274-byte rate-limit reply. In more than half of the multi-arm leader walks, all three answered 429 in the same walk. The seat draw made the choice of source independent. The failures were not.
2. **More requests per seat made it worse.** A multi-arm seat makes up to four requests: Wikipedia, Wikidata's entity, Wikidata's labels, and Wikinews. A control seat makes one. The arms ran at the same time through the same egress, so the multi arm's load also counts against the control. The 429 rate on the same Wikipedia URLs was 59% for multi-arm leaders and 34% for control leaders.
3. **Weak channels turn into disagreement.** When a seat's first working channel is Wikidata, the model often answers UNKNOWN, and the seat moves on. Where it does answer, a seat that landed on Wikipedia may answer differently or not at all, and the vote needs a majority of seats each to find a decisive source that agrees. On 2 markets Wikidata settled the answer (the 2025 conclave's "successful candidate: Leo XIV"; the minerals agreement "signed on April 30, 2025"). ESPN settled the 2026 World Cup final.
4. **Precision held in both arms.** The control's one wrong answer was k22, "MicroStrategy sells any Bitcoin by May 31, 2026?" (official NO). The archived 2026 revision says the company "sold 704 BTC" on 22 December 2022. The model read "any" without the market's own window, so this is a question-wording failure that one source cannot catch.
5. **The date filter cost coverage by design.** Markets settled after the deadline day, such as the 2024 election called on 6 November (k01, k02 cutoff 2024-11-06T04:59:59Z), cannot be answered from material published before the cutoff. Both arms abstained on them. No leader record carried a timestamp after its cutoff.

**Support re-read** ([`data/support_checks.json`](data/support_checks.json)). Ten archived evidence files were re-read: all 7 committed multi-arm answers and 3 control answers. Each file's SHA-256 equals its name and the receipt's `evidence_sha256`, and the quoted sentence is in it. Nine state the deciding fact. The tenth, k25 "US forces enter Iran by April 30?" (YES, matches official), describes a US–Israel war with Iran and US strikes, not US forces entering Iran, so that YES was inferred rather than read.

## How this differs from existing work

| Work | What it does | Delta here |
|---|---|---|
| Li et al., "Diverse Evidence, Better Forecasts: Multi-Agent Deliberation Under Information Asymmetry" (CMU, arXiv 2607.01661) | Splits a fixed document corpus into public and private subsets per agent and pools after deliberation. On 375 Polymarket questions it reports a Brier score of 0.178, 12 to 18% better than baselines | Here, evidence channels are independent **inside fault-tolerant consensus**, with live fetches, hash pinning for appeals, a date filter checked by every validator, and the single-source control in the same contract. Scored against official resolutions, not a Brier score |
| Kota 2026, "Design and Evaluation of Multi-Agent AI Oracle Systems for Prediction Market Resolution" (arXiv 2605.30802); Wen, Zhou and Huang 2026, "Can LLMs Help Decentralized Dispute Arbitration? A Case Study of UMA-Resolved Markets on Polymarket" (arXiv 2604.15674); Denisov-Blanch et al. 2026, "Consensus is Not Verification" (arXiv 2603.06612) | Related work on LLM oracles for prediction markets (Kota uses one shared evidence packet for all agents) | Titles and authors confirmed on arXiv; figures from them are not used here. |
| UMA's optimistic oracle, including its automated proposer (Optimistic Truth Bot) | One proposer submits an answer, and disputes go to a token vote | Every seat gathers evidence and votes itself. There is no proposer whose single source decides |
| Kit: [prediction-market-resolution](../../research/prediction-market-resolution/), [glevidence](../glevidence/), [web-dependencies](../../research/web-dependencies/), [decorrelated-consensus](../../research/decorrelated-consensus/) | Same markets with one shared source; evidence hashing and appeals; which sites studionet reaches; committee correlation | Combines them into a per-seat evidence rule and measures the failure correlation that web-dependencies predicted. It is correlation in the *evidence path*, which committee selection cannot remove |

## Limitations and strongest counter-argument

- **Strongest counter-argument: the experiment tested Wikimedia diversity, not source diversity.** Three of four channels share an operator and a rate limiter, GDELT was blocked before the run, and the official feeds cover only 2 of 38 markets. A list with truly separate operators, such as wire-service APIs or official gazettes, might behave differently. That is the main lesson, and it is untested here. Whether channels can fail independently depends on who operates them and on studionet's single shared egress, not only on how seats draw.
- **The two arms were not independent of each other.** They ran at the same time through the same egress, so the multi arm's extra requests probably raised the control's 429 rate too. Running them one after the other would remove that, but it would confound the comparison with time-of-day load.
- **Small n.** 7 committed multi-arm answers cannot reach the E2 bound even when all are right (Wilson low 64.6%). The E4 bootstrap resamples 38 markets.
- **E4's definition was flawed as registered** (see above). The correction was made after seeing the data, and it is reported as such.
- **Validators' own walks are invisible.** A studionet receipt keeps each validator's vote and LLM token counts but not its returned value. Per-seat failure is therefore inferred from the absence of a model call, and a validator's source choice is not observable. The leader's full trail is observable.
- **A leader can grind its nonce.** It can try nonces until it gets a favourable order. That only changes its own evidence, and validators still need their own decisive agreement, but the leader's draw is not verifiably random.
- **The pre-registration's `registered_at` field (01:45:00Z) was typed ahead of time.** The file was written at 01:41:55Z, before the first transaction at 01:43:37Z, and was not edited afterwards: its SHA-256 is in the run log, recorded before the first resolve.
- **Pilot.** The first market in the fixed order, k10, was sent for both arms before the rest of the run, as part of the same run. One submission was retried after a nonce collision between the two arm threads; no transaction was sent twice.
- **Title rule side effect.** For k14 the first existing candidate was a short "Project Liberty" page, which the rule fixed in advance.
- **Ground truth is the official answer** (see the earlier study on c01).

## Reproduce

```bash
pip install -r requirements.txt
python3 reproduce.py          # offline, from the saved receipts: build, sources (byte-identical), analysis, chart,
                              # LIVE_EVIDENCE, genvm-lint, 43 tests, verify (29 checks), leak scan, MANIFEST
python3 reproduce.py --live   # re-run on studionet (genlayer-py >= 0.19 at $GMS_LIVE_PY); resumable, <= 89 tx
```

The live runner spaces every HTTP request by 2.6 s or more (under 25 a minute), sends a custom User-Agent, and records each step before waiting on it. A restart therefore resumes from the recorded hash and never re-sends a transaction. The throw-away key is role `glmultisource` in `~/.config/glkit/keys.json` (override `GLKIT_KEYS`). It is written only under a lock on `keys.json.lock`, never printed, and never stored here. [`scripts/leak_scan.py`](scripts/leak_scan.py) and a test check this folder for it.

| Path | What |
|---|---|
| [`glmultisource.py`](glmultisource.py), [`vendor/`](vendor/), [`src/`](src/), [`build.py`](build.py), [`contracts/`](contracts/) | library, vendored glshield and glevidence, contracts and the built single-file versions |
| [`gms/live.py`](gms/live.py), [`gms/chain.py`](gms/chain.py) | probe, deploy, paced resumable run, refresh |
| [`gms/sources.py`](gms/sources.py) | the pinned per-market list from the inputs and the probe |
| [`gms/analysis.py`](gms/analysis.py) | results, seats, summary, claims, evidence archive |
| [`verify.py`](verify.py) | the independent cross-check |
| [`data/`](data/) | prereg, candidates, probe, sources, run log, raw receipts (`tx/`), results |
| [`evidence/sha256/`](evidence/sha256/) | every leader evidence text by SHA-256, with a JSON record (tx, trail, cutoff, CID) |
