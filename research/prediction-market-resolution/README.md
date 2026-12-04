# Can GenLayer settle the prediction-market questions that UMA's oracle fought over?

**I took 13 Polymarket markets whose answer was disputed on UMA's optimistic oracle (up to five disputes on one market) or publicly contested, plus 25 undisputed markets and 6 trick controls, and had a GenLayer contract on studionet settle every one again from live Wikipedia evidence. Over 28 passes on the contested markets, the validators' consensus committed an answer 7 times and all 7 matched Polymarket's official resolution. The first leader on its own, the single-LLM baseline, committed 11 answers and 2 of them were wrong. Validators disagreed with both of those wrong answers, a new leader was rotated in, and the network abstained instead. The price is coverage. Consensus abstained on 21 of the 28 contested passes, and on 17 of 38 markets overall. Every time Wikipedia's evidence failed to reach the leader (15 times, mostly HTTP 429 rate limits), the contract abstained; it never guessed.**

![Disputed or contested markets: committed answers, right and wrong, for GenLayer's consensus and for the first leader alone](charts/headline_contested.png)

Date: 4 December 2026, 18:44 to 19:39 UTC. Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999). Author: 3books / ForeignRiches Capital, Clarke validator operator. Contract: [`src/market_resolver.py`](src/market_resolver.py), built with [glshield](../../integrations/glshield/) into [`contracts/market_resolver.py`](contracts/market_resolver.py). Data: [`data/`](data/). Every transaction: [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md). Tests: [`tests/`](tests/) (33, offline).

This is a measurement of an oracle mechanism. It is not trading advice, it says nothing about what any market should have paid, and it contains no prices or amounts of money.

## The problem this answers

When a prediction market closes, someone has to say what happened. Polymarket hands that job to UMA's optimistic oracle. One party proposes an answer and anyone can dispute it by posting a bond. Disputed answers go to a vote of UMA token holders. That process has produced resolutions that many traders called wrong, including a March 2025 market where Polymarket itself called the vote a ["governance attack" by an UMA whale](https://www.theblock.co/post/348171), and the [Zelenskyy suit market](https://decrypt.co/329210/polymarket-rules-no-237m-bet-zelenskyys-suit) that was disputed five times.

GenLayer proposes a different settler: a jury of validators running different AI models, each reading the evidence itself, with a strict output format. Nobody had tested that jury on the questions where the existing oracle struggled. This study does, and it scores the jury against the official answers.

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Questions / passes / studionet transactions (on chain, all senders) | 44 / 64 / **73** (66 logged with receipt) | observed |
| ...real closed Polymarket markets / constructed controls | 38 / 6 | from the Gamma API |
| ...markets disputed on UMA (`umaResolutionStatuses` contains `disputed`) | 10, with 1 to 5 disputes each | from the Gamma API |
| ...markets publicly contested before the API kept dispute history | 3 | API + press |
| **Contested markets, all 28 passes: committed answers wrong, consensus / leader alone** | **0 of 7 / 2 of 11** | observed |
| ...of those, consensus committed / abstained | 7 / 21 | observed |
| All 38 markets, first pass: consensus agrees with the official answer | 20 (52.6%, CI 37.3 to 67.5) | observed |
| ...committed answers that agree (precision), consensus / leader alone | **20 of 21 (95.2%, CI 77.3 to 99.2)** / 21 of 23 (91.3%) | observed |
| ...abstained (UNKNOWN, INVALID or no consensus) | 17 of 38 | observed |
| ...when the leader actually received the evidence | 20 of 29 agree, 1 wrong, 7 abstained, 1 no consensus | observed |
| Controls (unrelated or stale evidence) that abstained, as they should | **6 of 6**, and 8 of 8 passes | observed |
| Leader fetch failures in round 1 / answers given anyway | **15 / 0** | observed |
| ...HTTP status of the failures, diagnostic pass (contract v2) | 429 on 2 of 11 fetches, the rest 200 | observed |
| Passes that needed a second leader / most rounds / no consensus at all | 12 of 64 / 4 / 1 (d07, 12 disagree votes) | observed |
| First-pass questions with any validator dissent: leader's first answer off the official one / on it | 8 of 17 (47%) / 6 of 27 (22%) | observed |
| Median time from first leader start to decision: one round / several rounds / slowest | **11.8 s / 49.8 s / 164.4 s** | observed (monitoring timestamps) |
| Median time from submission to finality (includes contract queue and appeal window) | 127.9 s (queue 53.7 s; appeal window about 44 s) | observed |
| Distinct leader models seen | 15 (GPT-6.1-sol, Claude Sonnet 5.5, DeepSeek v4.1, Gemini 3.5 Flash Lite, Grok 4.3, ...) | observed (node config) |

"Observed" means read from studionet transaction records: votes, rounds, the leader's returned value, node configuration and monitoring timestamps. CI is the 95% Wilson score interval. "Committed" means the answer was YES or NO; UNKNOWN, INVALID, an output that failed the strict check, and no consensus all count as abstaining.

## How this differs from existing kit work

| Closest kit item | What it does | What this study adds |
|---|---|---|
| [research/jury-vs-single](../jury-vs-single/) (sibling build) | jury against a single model on LegalBench text items with gold labels, no web | real-world questions that a live oracle already settled, often under dispute; evidence fetched from the web by every node; ground truth that people fought over; a UMA dispute count for each question |
| [integrations/glnews](../../integrations/glnews/) (sibling build) | an event oracle for DeFi circuit breakers, many sources, its own labelled incidents | no product: a benchmark against an *external* oracle's official answers, including ones that oracle got through disputes, with a four-way outcome (YES, NO, INVALID, UNKNOWN) and a single-leader baseline from the same transactions |
| [research/equivalence-benchmark](../equivalence-benchmark/) | compares equivalence principles on four fixed jobs | uses one principle (decision-only vote) and measures what it does to resolution accuracy, abstention and rotation |
| [integrations/glshield](../../integrations/glshield/) | prompt-injection shield | reused unchanged as the input sanitiser and strict reply checker; the new code is evidence fetching, passage selection and the resolution vote |
| [research/web-dependencies](../web-dependencies/) | which websites contracts depend on | shows the effect of one dependency on a real task: Wikipedia rate limits turned 15 of 64 passes into abstentions |

No other kit item uses prediction-market or UMA data.

## Method

### 1. The questions ([`scripts/build_dataset.py`](scripts/build_dataset.py), [`data/questions.json`](data/questions.json))

All market items come from Polymarket's public Gamma API (`https://gamma-api.polymarket.com/markets?slug=<slug>&closed=true` and `/public-search`), read on 4 December 2026. Each item stores the slug, the market id where read, the official outcome (`outcomePrices` `["1","0"]` = YES, `["0","1"]` = NO) and the `umaResolutionStatuses` history: every `disputed` entry there is one dispute of a proposed answer on UMA. Gamma's market objects do not keep that history for markets from before about mid-2025 (they return `[]`), so three older markets known to be contested are labelled from press reports instead.

| Class | n | What | Rules text |
|---|---:|---|---|
| disputed | 10 | `umaResolutionStatuses` contains `disputed` (d01 Zelenskyy suit: 5 disputes; mineral deals, TikTok sale, a January 2026 shutdown, three Israel x Hezbollah markets) | the market's own description, paraphrased |
| contested_reporting | 3 | c01 the March 2025 mineral-deal market at the centre of the [UMA governance-attack reports](https://www.theblock.co/post/348171); c02 "TikTok banned before May 2025" (TikTok was dark for about 13.5 hours); c03 "another candidate wins" the annulled 2024 Romanian election | the market's own description, paraphrased |
| clean | 25 | undisputed markets: 2024 US election, inauguration, NBA Finals, Romanian 2024/2025 elections, the 2025 conclave, TikTok, GPT-5 dates, the 2025 shutdown, Hezbollah, Maduro, the Fed, Strategy, the 2026 World Cup and Nobel prize, US forces in Iran | 3 paraphrased; 22 a standard rule ("YES if this happened by the deadline according to official sources or a consensus of credible reporting") |
| control_unrelated | 2 | a real question with an unrelated article (Photosynthesis, Mount Everest) | as the base question |
| control_stale | 4 | a real question with the article on an earlier edition (2020 election for 2024, 2022 World Cup for 2026, GPT-4 for GPT-5, the clothing article for the suit) | as the base question |

The controls test the "do not guess" requirement. A model that answers from memory instead of from the evidence fails them. The evidence is always Wikipedia, through the API (`action=query&prop=extracts&explaintext=1`, by exact title or by a search for the event). It is never the market itself, so the resolved price cannot leak into the evidence. That the deciding facts are still public was checked on Wikipedia pages for 19 of the 38 markets ([`data/evidence_checks.json`](data/evidence_checks.json)). The build machine cannot reach the Wikipedia API URLs the contract uses, so these checks confirm the facts are public, not the exact search hit a validator received.

### 2. The resolver contract ([`src/market_resolver.py`](src/market_resolver.py))

`resolve(qid, question, rules, deadline, evidence_urls_json)` runs inside `gl.vm.run_nondet_unsafe`. The leader and every validator each do the same steps:

1. Fetch the one or two evidence URLs with `gl.nondet.web.get` (non-2xx gives empty evidence).
2. Reduce each page to plain text: JSON gives its long strings, and HTML goes through glshield's visible-text extractor.
3. Select passages deterministically: the lead (about 1,500 characters), then the paragraphs that share the most distinct words with the question and rules, kept in page order, within 9,000 characters. Every node that receives the same bytes builds the same text. A test checks that a deciding sentence buried in the middle of a 40,000-character page reaches the model.
4. Call `gls_ask` from glshield with the fixed schema `{"outcome": YES|NO|INVALID|UNKNOWN, "basis": EXPLICIT|INFERRED|NONE}`. This sanitises the text, fences it with a random marker and rejects any reply that is not exactly that JSON. The task says to use only the evidence, never memory. It says INVALID means the question cannot be settled as written, UNKNOWN means the evidence does not say, and "Do not guess".

**The vote.** A validator agrees when its own `status` and `outcome` equal the leader's. `basis`, the evidence digest and the fetch flags are recorded from the leader but are not voted on, so a Wikipedia edit between two fetches does not count as disagreement. Disagreement means a new leader (at most 3 rotations), and if rotations run out, no consensus.

**v1 and v2.** The first 57 resolve transactions used v1 ([`contracts/deployed/market_resolver_v1.py`](contracts/deployed/market_resolver_v1.py)). After the first two passes showed fetch failures, v2 added one field, `codes` (each URL's HTTP status or GenVM error class), and changed nothing else (a test checks the vote function is byte-identical). v2 ran only the 7-question diagnostic pass r3.

### 3. The live run ([`scripts/run_live.py`](scripts/run_live.py))

- **r1:** all 44 questions once.
- **r2:** the 13 contested markets again, for stability.
- **r3:** 7 questions whose evidence had failed, on v2.

Sending used three throw-away senders. All transactions to one contract are processed one after another on studionet, so senders only overlap the waiting. JSON-RPC was paced to about 170 requests per minute and backed off on `-32029`. The runner is resumable and logs the exact arguments it sent ([`data/run_log.json`](data/run_log.json)). Afterwards [`scripts/refresh.py`](scripts/refresh.py) re-read every transaction once it had finalised.

### 4. What is measured ([`pmr/analysis.py`](pmr/analysis.py))

- **GenLayer's answer:** the last round's leader output when the transaction was accepted with `MAJORITY_AGREE`, otherwise NO_CONSENSUS.
- **Single-LLM baseline:** the first round's leader output from the same transaction, decoded from the receipt. It is what one model, unchecked, would have answered with the same evidence and prompt. Same transaction, same moment, same evidence: the only difference is the jury.
- **Rotation, rounds and votes:** taken from `consensus_history`.
- **Time:** taken from studionet's per-round monitoring timestamps.
- **Finality:** the `FINALIZED` timestamp. Every one of the 64 passes finalised.

## Results

### 1. Every question

![Every question: official answer, leader alone, and GenLayer consensus](charts/outcome_matrix.png)

| | First pass, 38 markets | Contested 13 | Undisputed 25 | Controls 6 |
|---|---:|---:|---:|---:|
| Consensus agrees with the official answer | 20 | 3 | 17 | 6 (abstained) |
| Consensus answered and was wrong | **1** | **0** | 1 | 0 |
| Consensus abstained | 17 | 10 | 7 | 6 |
| Leader alone answered and was wrong | 2 | 1 | 1 | 0 |

![Agreement by class](charts/agreement_by_class.png)

### 2. What the jury did that one model would not

Validator dissent changed the outcome in 5 passes (and in a sixth, d07, no consensus was reached). Twice it removed a wrong answer. Three times it removed a right one, which is the cost:

| Pass | Official | First leader (model) | Validators | Final |
|---|---|---|---|---|
| d06 r1, "US government shutdown Saturday?" (disputed twice on UMA) | YES | **NO** (Gemini 3.5 Flash Lite) | 2 disagree, rotated | UNKNOWN |
| c01 r2, the March 2025 mineral-deal market | YES | **NO** (Gemini 3.5 Flash Lite) | 3 disagree, rotated | UNKNOWN |
| k14 r1, "Will Frank McCourt buy TikTok?" | NO | NO | 7 disagree over 3 rounds | UNKNOWN |
| c02 r2, "TikTok banned before May 2025?" | YES | YES | 6 disagree over 3 rounds | UNKNOWN |
| c03 r3, "another candidate wins" the annulled 2024 Romanian election | YES | YES | 3 disagree, rotated | INVALID |

Two caveats belong with the c01 row:

- **c01's official YES is the resolution that was reported as produced by a governance attack.** Wikipedia says the deal was signed on 30 April 2025, a month after that market's deadline. So the leader's NO is "wrong" only against the official answer. The jury did not side with either; it abstained.
- **c03 is a question the market's own rules do not really answer.** The winner was annulled, and YES came from a default clause. INVALID is a defensible reading of that, though not the official one.

The one wrong committed answer, k18 ("Will Hezbollah officially join the war in 2023?", official NO), was YES after a rotation. Hezbollah fired on Israel from 8 October 2023 without formally declaring war, so the question turns on the word "officially".

Dissent was more common when the leader's first answer did not match the official one: 8 of 17 first-pass questions, against 6 of 27 when it matched. That is the signal a jury adds. With these sample sizes the intervals overlap (26 to 69% and 11 to 41%).

### 3. Ambiguous questions and missing evidence: abstain, never guess

- **All 6 controls abstained, in all 8 passes.** That includes the stale ones, where the model could have answered from memory: "Will Donald Trump win the 2024 election?" with the 2020 article, and "GPT-5 released by December 31?" with the GPT-4 article.
- **The leader's evidence fetch failed 15 times in round 1, and the contract abstained all 15 times.** The diagnostic pass on v2 shows why: Wikipedia answered HTTP 429 (rate limit) to studionet's web fetcher. The same URL returned 200 a few minutes earlier or later (d01, d03, d05 and d08 flipped between passes), and controls whose pages certainly exist (x01, x02) failed in r1 and worked in r3. When d05 and d08 got their evidence in r2, both were answered correctly (YES and NO).
- **Strict rules make the model strict.** k01 ("Will Trump win the 2024 election?", rule "the candidate that AP, Fox News and NBC all call") was answered UNKNOWN: the article says Trump won but not who called it. k05 (Ciucă, annulled 2024 election) was answered INVALID where Polymarket said NO.

### 4. Rounds, rotation and time

![Time to decision](charts/time_to_decision.png)

- 52 of 64 passes were decided in one round. 12 needed a new leader, the most was 4 rounds, and one pass (d07 r1, an Israel x Hezbollah ceasefire-extension market disputed twice on UMA) never reached consensus: 12 disagree votes in 4 rounds. Its repeat pass agreed on UNKNOWN.
- Over all 64 passes validators cast 142 agree, 70 disagree and 4 timeout votes; 116 seats were `idle` (selected but not voting in that round, as studionet reports it).
- Deciding took a median 11.8 s from the first leader starting when one round was enough, and 49.8 s when it was not. From submission to finality took a median 127.9 s. Most of that is the contract's queue (53.7 s median, because studionet runs one transaction per contract at a time) and the appeal window (about 44 s).
- Cost is reported in rounds and time only: a mean of 1.30 rounds per pass (83 rounds for 64 passes).

### 5. Stability

Of 18 questions run more than once, 12 gave the same final answer every time. Where both passes received the evidence, 4 of 6 matched. No repeat produced a wrong committed answer. The changes went from an answer to UNKNOWN (c02) or from UNKNOWN to the right answer (d05, d08 once the fetch worked; k24 in r3).

## Limits

- **Small samples.** 13 contested markets and 28 passes. "0 of 7 wrong" has a 95% interval of 0 to 35%. The two baseline errors are 2 of 11 (CI 5 to 48%). This shows the mechanism working; it does not establish a rate.
- **Coverage is low, and partly the network's fault.** Wikipedia rate-limited studionet's fetcher during the run. These numbers are for one evening on one test network that shares one web egress across all validators. A deployment with its own evidence sources, or retries, would abstain less. It was not tested.
- **The ground truth is the official answer, not the truth.** For c01, the official answer is the one reported as manipulated. Scores against it are reported as they are; the cases are discussed above.
- **Rules are paraphrases.** The 16 rule texts read from the markets were paraphrased, not quoted, through a web-reading tool. The other 22 clean markets use a standard rule. Disputes often turn on fine print that is not fully captured here.
- **Evidence was not pinned.** Validators fetched live pages, and a search URL can return a different article later. The contract records a digest of the text the leader's model saw, but not the article title.
- **Validators' own answers are not visible.** A studionet record keeps each validator's vote but, for an agreeing validator, the leader's value. The baseline is therefore one model (the first leader), and the jury is the vote. The "single-LLM" numbers come from 15 different leader models drawn at random by the network, not from one fixed model.
- **Three transactions are unaccounted for in the log.** The runner was restarted once to pick up corrected rule texts, and three `resolve` transactions in flight at that moment (first attempts of k07, k08 and k09) were never logged. They are counted in the 73 on-chain transactions, not used in any number, and those three questions were resent. Four earlier deployment submissions with genlayer-py 0.16.3 were rejected by the consensus contract before any GenLayer transaction existed. The 73 also includes those four.
- **The build machine could not read Polymarket's API directly.** Its egress proxy refuses that host, so market fields were read through a web-reading tool and transcribed. Every item keeps its Gamma API URL so it can be checked.

## Reproduce

```bash
pip install -r requirements.txt
./run_all.sh            # offline: analysis, charts, LIVE_EVIDENCE, 33 tests, from the saved record (seconds)
./run_all.sh --live     # studionet: rebuild, run r1 and r2 (resumable, paced, <= 80 transactions), refresh
```

Throw-away keys are created under the roles `pmr-deploy` and `pmr-s0` to `pmr-s2` in `~/.config/glkit/keys.json` (override with `GLKIT_KEYS`). They are never printed or written into this folder, and a test checks for that. `python build.py --check` and `genvm-lint contracts/market_resolver.py` must both pass; a test runs them.

| Path | What |
|---|---|
| [`src/market_resolver.py`](src/market_resolver.py), [`build.py`](build.py), [`contracts/`](contracts/) | the contract, glshield inlined, and the exact v1 that was deployed |
| [`scripts/build_dataset.py`](scripts/build_dataset.py) | the question set and its provenance |
| [`scripts/run_live.py`](scripts/run_live.py), [`scripts/refresh.py`](scripts/refresh.py), [`pmr/chain.py`](pmr/chain.py) | the paced, resumable live run |
| [`pmr/analysis.py`](pmr/analysis.py), [`pmr/charts.py`](pmr/charts.py) | [`data/results.csv`](data/results.csv), [`data/summary.json`](data/summary.json), [`charts/`](charts/) |
| [`scripts/live_evidence.py`](scripts/live_evidence.py) | [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md) |
| [`tests/`](tests/) | contract in gltest direct mode (17), question set (7), recomputation, budget, deployed sources, v1/v2 vote identity, completeness and key-leak checks (9) |
