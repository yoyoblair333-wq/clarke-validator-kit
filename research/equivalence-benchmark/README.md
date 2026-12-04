# Equivalence principles compared on the same tasks: 408 studionet transactions

**Author:** 3books (ForeignRiches Capital, Clarke validator operator) · **Date:** 4 Dec 2026 (UTC)

**Every GenLayer contract that reads the web or calls an LLM has to choose how validators decide that their result matches the leader's. This benchmark runs the same four jobs (a live BTC price, a support-ticket label, a 40-word summary, and a contract notice period with a verbatim quote) under every option the GenVM v0.2.16 Python SDK offers, 24 times each, on studionet. It records how often consensus is reached in the first round and in the end, how long acceptance and finality take, what the network charges, and whether the accepted output stays the same from run to run. The short version: exact comparison of LLM text failed every time (0 of 24), exact comparison of a well-chosen canonical value works as well as anything else and is the fastest, and LLM-judged principles accept output that the contract still has to check.**

All 408 transactions (plus 17 pilot runs and 6 deployments) are listed in [`data/tx_hashes.csv`](data/tx_hashes.csv). Trimmed raw transactions are in [`data/tx/`](data/tx/), metrics in [`data/metrics.jsonl`](data/metrics.jsonl), and the tables below come from [`data/summary.json`](data/summary.json).

---

## Key numbers

| | Result |
|---|---|
| Strict equality on free-text summaries | **0 of 24 accepted** [0–14%]. All 24 ended UNDETERMINED after 4 rounds, at 4× the fee of an accepted summary and a median of 92 s to the decision |
| Strict equality on a raw live price (cents) | 18/24 accepted in round 1 (75% [55–88]). Leader rotation rescued the other 6, so 24/24 in the end, with p90 decision time going from 5 s to 24 s |
| The same price, coarsened to 3 significant figures or compared in code with a 0.5% tolerance | 24/24 in round 1 for each (100% [86–100]). Fisher p = 0.022 against raw strict |
| Fastest decision (median, PENDING to ACCEPTED) | Code-only principles on the price: **4.1–4.5 s**. LLM-judged principles on the same read: 6.9 s (comparative), 10.0 s (non-comparative) |
| Fee charged per transaction | Flat per round: **78.7–79.7 ×10¹² base units** whatever the principle. Extra rounds are the only thing that raised the cost |
| Categorical label under strict equality | 24/24 accepted, 1 label per input across all 6 runs of each of 4 inputs |
| Same label under non-comparative | 24/24 accepted, but 2 of the 12 runs on the two ambiguous inputs returned a different label |
| LLM output the validators passed but the contract could not parse | 1 of 24 non-comparative extractions (the leader leaked its reasoning; validators voted 3–0 to agree) |
| Committee | 5 seats (leader + 4 validators). **39% of validator seats were idle** (634 of 1,632); 12 different leader/validator models were seen |

Brackets are 95% Wilson intervals. n = 24 per cell everywhere.

---

## 1. What was compared

The SDK in `genlayer/gl/eq_principle.py` and `genlayer/gl/vm.py` (GenVM v0.2.16, the version studionet ran and the one the contract's `Depends` header pins) offers three ready-made equivalence principles and one generic one:

| Name in this study | SDK call | How a validator decides |
|---|---|---|
| `strict` | `gl.eq_principle.strict_eq(fn)` | Re-runs `fn` in a sandbox; the result must be `==` the leader's |
| `strict_canonical` | `strict_eq` on a coarsened value | As above, but `fn` returns a canonical form: the price rounded to 3 significant figures, or only the day count (and only if its quote checks out) |
| `custom` | `gl.vm.run_nondet(leader_fn, validator_fn)` | Ordinary contract code: price within 0.5% of the validator's own read; summary checked by length and "every number appears in the source" without any LLM call; extraction must have the same day count and a quote found verbatim in the source |
| `comparative` | `gl.eq_principle.prompt_comparative(fn, principle=...)` | Re-runs `fn`, then asks its LLM whether the two results are equivalent under the stated principle |
| `noncomparative` | `gl.eq_principle.prompt_non_comparative(fn, task=..., criteria=...)` | Leader's LLM performs the task on the input; each validator's LLM checks the leader's output against the input and the criteria (no re-run of the task) |

There are no other principle functions in this SDK version. `run_nondet_unsafe` is the same as `run_nondet` without the sandbox around the validator, so it was not run separately.

### The four tasks

| Task | Input | Principles run |
|---|---|---|
| **price**: numeric web read | Coinbase `v2/prices/BTC-USD/spot`, parsed to integer cents | strict, strict_canonical, custom, comparative, noncomparative |
| **classify**: categorical LLM | 4 written support messages (2 clear, 2 deliberately ambiguous), 5 labels | strict, comparative, noncomparative |
| **summarize**: free-text LLM | 3 written news-style paragraphs, summary of 40 words or fewer | strict, custom, comparative, noncomparative |
| **extract**: extraction with verbatim quote | 3 written contract clauses (30, "sixty (60)", and 90 days, the last surrounded by other numbers) | strict, strict_canonical, custom, comparative, noncomparative |

17 cells × 24 runs = 408 transactions. The texts are in [`scripts/corpus.py`](scripts/corpus.py). The contract is [`contracts/eq_bench.py`](contracts/eq_bench.py). Its methods only return a result, so the result recorded in the receipt is what was measured.

## 2. Method

- **Network:** studionet, 4 Dec 2026, 02:34 to 03:57 UTC. Six lanes ran in parallel, each with its own throw-away account and its own deployment of the same contract (source SHA-256 `a3c91d1e…`, identical on all six).
- **Order:** jobs were shuffled with a fixed seed and the two repetitions ran one after the other, so every cell was sampled across the whole 83-minute window rather than in one block. LLM inputs were spread evenly: each classification text ran 6 times per principle, and each summary and extraction text 8 times.
- **Measures:** everything comes from the transaction itself as studionet returns it after finalization ([`scripts/collect.py`](scripts/collect.py)).
  - *Accepted in round 1:* round 0's `consensus_round` is `Accepted`.
  - *Accepted finally:* `lifecycle.outcome` is `accepted`. The alternative seen was `undetermined`.
  - *Rounds:* entries in `consensus_history.consensus_results` (1 + leader rotations).
  - *Decided:* the `PENDING` monitoring timestamp of round 0 to the `ACCEPTED`/`UNDETERMINED` timestamp of the last round. *Finalized:* the same start to `FINALIZED`. These are the node's own timestamps, not my client's.
  - *Fee:* `fees.consumed.executionConsumed`. Time units (`leaderTimeunitsUsed`, `validatorTimeunitsUsed`) are reported too.
  - *Stability:* among accepted transactions, the number of distinct leader outputs per input and the share taken by the most common one.
- **Statistics:** 95% Wilson score intervals for every proportion; two-sided Fisher exact tests for the comparisons named in the text ([`scripts/analyze.py`](scripts/analyze.py)).
- **Pilot:** one run of each cell before the main run, to check the contract on chain. Those 17 transactions are listed and kept in `data/pilot_*.jsonl` but are not in the tables.

## 3. Results: consensus, time, fee

| Task | Principle | n | Accepted in round 1 | Accepted finally | Mean rounds | Decided median / p90 (s) | Finalized median / p90 (s) | Fee mean (×10¹²) |
|---|---|---|---|---|---|---|---|---|
| price | strict | 24 | 18 = 75% [55–88] | 24 = 100% [86–100] | 1.29 | 4.5 / 23.6 | 40.5 / 59.7 | 101.6 |
| price | strict_canonical | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 4.1 / 5.0 | 35.6 / 49.5 | 78.7 |
| price | custom (0.5%) | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 4.3 / 5.3 | 36.1 / 64.1 | 78.7 |
| price | comparative | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 6.9 / 9.7 | 43.5 / 115.9 | 78.7 |
| price | noncomparative | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 10.0 / 16.5 | 49.3 / 99.9 | 78.7 |
| classify | strict | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 8.6 / 15.4 | 42.5 / 55.8 | 78.7 |
| classify | comparative | 24 | 22 = 92% [74–98] | 24 = 100% [86–100] | 1.08 | 13.5 / 25.4 | 53.5 / 69.1 | 85.2 |
| classify | noncomparative | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 10.2 / 16.0 | 46.7 / 69.5 | 78.7 |
| summarize | strict | 24 | **0 = 0% [0–14]** | **0 = 0% [0–14]** | 4.00 | 92.4 / 144.4 | 131.8 / 222.8 | **318.6** |
| summarize | custom | 24 | 19 = 79% [60–91] | 24 = 100% [86–100] | 1.25 | 8.6 / 38.8 | 45.1 / 104.2 | 102.0 |
| summarize | comparative | 24 | 19 = 79% [60–91] | 23 = 96% [80–99] | 1.50 | 27.5 / 118.6 | 60.6 / 149.4 | 119.5 |
| summarize | noncomparative | 24 | 20 = 83% [64–93] | 24 = 100% [86–100] | 1.17 | 18.7 / 47.8 | 53.9 / 94.6 | 92.8 |
| extract | strict | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 8.9 / 13.4 | 44.8 / 61.5 | 79.2 |
| extract | strict_canonical | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 7.9 / 9.6 | 41.4 / 69.9 | 78.7 |
| extract | custom | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 8.7 / 15.0 | 46.6 / 76.7 | 79.2 |
| extract | comparative | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 11.5 / 15.6 | 43.6 / 65.2 | 79.2 |
| extract | noncomparative | 24 | 24 = 100% [86–100] | 24 = 100% [86–100] | 1.00 | 9.3 / 18.7 | 41.0 / 60.3 | 79.2 |

The fee is in the base units studionet reports, for a whole transaction. What decides it is the number of rounds: every round cost 78.7–79.7 ×10¹² whether validators ran code or an LLM judgement, even though validator time units varied from a median of 6 (price, custom) to 47.5 (summarize, comparative). So in this data, the LLM-judged principles cost more only because they needed more rounds.

**Comparisons with a test** (two-sided Fisher exact):

| Comparison | A | B | p |
|---|---|---|---|
| price, round-1 acceptance: strict vs strict_canonical | 18/24 | 24/24 | 0.022 |
| price, round-1 acceptance: strict vs custom tolerance | 18/24 | 24/24 | 0.022 |
| classify, round-1 acceptance: comparative vs strict | 22/24 | 24/24 | 0.49 (no evidence of a difference) |
| summarize, final acceptance: strict vs comparative | 0/24 | 23/24 | < 0.0001 |
| summarize, round-1 acceptance: comparative vs noncomparative | 19/24 | 20/24 | 1.0 (no evidence of a difference) |

At n = 24 a cell can only separate large effects. Everything that shows 100% here is consistent with a true rate as low as 86%.

## 4. Results: what got accepted, and how stable it was

| Task / principle | Distinct accepted outputs | Most common output's share, per input | Correct |
|---|---|---|---|
| price / strict | 22 of 24 | n/a (the price moves) | n/a |
| price / strict_canonical | 8 of 24 | n/a (buckets of $100 at this price level) | n/a |
| price / custom, comparative, noncomparative | 23, 23, 24 of 24 | n/a | n/a |
| classify / strict | 1 label per input | 100% on all 4 inputs | 24/24 |
| classify / comparative | 1 label per input | 100% on all 4 inputs | 24/24 |
| classify / noncomparative | 2 labels on each ambiguous input | 100%, 100%, 83%, 83% | 24/24 * |
| summarize / custom | 23 of 24 | 12–25% | not scored |
| summarize / comparative | 22 of 23 | 13–25% | not scored |
| summarize / noncomparative | 24 of 24 | 13% | not scored |
| extract / strict, strict_canonical, custom, comparative | 1 output per input | 100% | 24/24 each |
| extract / noncomparative | 2 outputs on the 90-day clause | 100%, 100%, 88% | 23/24 [80–99] |

\* "Correct" for the ambiguous messages counts any defensible label (see `expected` in the corpus). The two off-mode labels were `technical` for a payment that timed out at checkout and `shipping` for a change-of-address request.

Things the outcome tables do not show:

1. **Leader rotation hides disagreement, but you pay for it.** The 6 raw-price transactions that failed round 1 (validators read a different cent value: 16 disagree votes against 50 agree across the cell) were all accepted in round 2 with a new leader. The cost was one extra round's fee and a p90 decision time of 24 s instead of 5 s. Strict summaries got 57 disagree votes and 0 agree votes in round 1, then used all 3 rotations and ended UNDETERMINED every time.
2. **The code-only validator caught bad leader output that an LLM-judged principle could have let through.** The 5 custom-summary transactions that rotated had 6 rejected leader outputs: a 2,180-word dump of the model's own reasoning (`<think>…`, model `minimax-m3`), an empty string, and four summaries that turned words into digits (three times "Q3" for "third-quarter", once "7-8 hours" for "seven and eight hours"). In each of those 6 rounds every validator that voted (not idle) voted disagree, and the next leader was accepted. The four rewrites are false rejections: the rule "every number in the summary appears in the source" is stricter than intended.
3. **LLM-judged validators passed output that the contract could not use.** One non-comparative extraction was accepted 3–0 although the leader's text began with leaked reasoning (`…</think> 90 | Either party may…`). The validators judged the content correct. The contract's own parser then read `days = -1`. Comparative also accepted summaries of up to 52 words when 40 were asked for (the criteria allowed 50). Comparative and non-comparative accepted 7 of the word→digit rewrites that the code check rejects.
4. **Non-comparative let the label drift on ambiguous input.** The criteria allow any "reasonable category", so a different leader's choice passes. Strict and comparative returned one label per input.
5. **Rotations under the comparative principle on clear-cut tasks.** 2 of 24 classifications needed a second round (7 disagree votes in the cell), and 1 of 24 summaries ended UNDETERMINED. This is the LLM judge disagreeing with itself across models. Twelve models were seen, from `gpt-6.1-sol` and `claude-sonnet-5.5` to `gemma-4-31b-it` and `qwen3.8-27b`.

## 5. Which principle to use when (guidance for contract authors)

1. **If you can say what the answer is as a small value, compare that value strictly.** Coarsen it until honest validators agree: a rounded number, a day count, a label from a fixed list, a hash of normalised text. It was the fastest option in every task (price 4.1 s median, extraction 7.9 s), costs no LLM call in the validator beyond re-running the task, and gives one output per input. Choose the coarsening on purpose. A fixed bucket still splits at its edges (two readings $1 apart can round differently), so prefer a tolerance in code when the value moves continuously.
2. **For live numbers, write the tolerance in code with `gl.vm.run_nondet`.** 24/24 in round 1 and as fast as strict. Raw strict equality on a moving price failed round 1 a quarter of the time, and comparative or non-comparative judging of the same number took 1.6 to 2.3 times as long for no gain.
3. **Never use `strict_eq` on free LLM text.** It cannot pass: 0 of 24, every one using 4 rounds and 4× the fee.
4. **For free text, check what you can in code, and use an LLM judge only for what code cannot check.** A code validator that checks the leader's output (length, allowed vocabulary, numbers or quotes present in the source) decided in a median of 8.6 s, half the time of non-comparative (18.7 s) and a third of comparative (27.5 s). It rejected the reasoning dump and the empty output. Write its rules carefully: here they also rejected two acceptable rewrites. Of the two LLM principles, non-comparative was faster than comparative here and needed fewer rotations, but the difference was not statistically significant (p = 1.0 for round-1 acceptance).
5. **Whatever an LLM judge accepts, validate it again in deterministic code before you store it.** Judges check meaning, not format. The accepted leaked-reasoning output and the over-length summaries show that "consensus reached" does not mean "the output fits your schema".
6. **For extraction with evidence, return the fact and verify the evidence in code.** Asking for a verbatim quote and checking `quote in source` (after normalising whitespace and quote marks) is cheap and deterministic. Strict comparison of the whole `{days, quote}` object also passed 24/24 on these short clauses, but only because every model copied the same sentence. Longer sources will give different but valid quotes, so compare the fact and check the quote rather than comparing the quote.
7. **Use non-comparative for subjective tasks only if output drift is acceptable.** It agreed often, but on ambiguous input it accepted different answers from different leaders.

## 6. Reproduce

```bash
./run_all.sh                # lint, 43 unit tests, then collect + analyze from the shipped data
LIVE=1 ./run_all.sh         # also sends a fresh sample to studionet (adds to data/runs.jsonl)
```

`scripts/run_bench.py` sends the transactions (resumable; keys are created in `~/.config/glkit/keys.json` and never printed or committed), `scripts/collect.py` fetches each finalized transaction, and `scripts/analyze.py` prints the tables. Tests ([`tests/test_eq_bench.py`](tests/test_eq_bench.py)) run the contract under every principle in genlayer-test 0.29.2 direct mode with the web and LLM mocked, including leader/validator disagreement cases. Direct mode does not implement the SDK's prompt templates or `spawn_sandbox`, so the tests supply both (see the fixture). `genvm-lint check contracts/eq_bench.py` passes.

## 7. Limits and what could not be measured

- **One network, one window.** Studionet only, 83 minutes on 4 Dec 2026, under a load where the RPC sometimes took 60 s per call and rate-limited at 300 requests per minute. Studionet's committee, models, idle rate (39% of seats) and fee policy are not Bradbury's or Asimov's. Nothing here was run on those testnets.
- **n = 24 per cell.** Only large differences are detectable. A 100% cell means "at least 86% with 95% confidence".
- **Fees are studionet's accounting.** `gas_used` was 0 in every leader and validator receipt I inspected during the pilot, so it carries no information here. The execution fee was flat per round. I could not measure what an LLM judgement costs the validator operator in tokens or money: receipts do not report it.
- **Agreement is not correctness.** Classification and extraction are scored against labels I wrote. Summaries are not scored for quality; only length, distinctness and a "numbers present in the source" heuristic are reported, and every hit of that heuristic was a word→digit rewrite on manual inspection, not an invented fact.
- **The price result depends on the source.** Coinbase's spot endpoint often returned the same cent value to leader and validators a few seconds apart. A source that updates faster, or one that differs per region, will make raw strict equality fail more often than 25%.
- **Idle and timed-out validators** (634 idle and 5 timeout of 1,632 seats) mean many rounds were decided by 2 or 3 votes. I did not control or vary committee composition, and votes cannot be traced to a particular judgement prompt.
- **Not tested:** appeals; `run_nondet_unsafe` separately from `run_nondet`; images; long source pages; adversarial input (see [`../greyboxing/`](../greyboxing/) and [`../adversarial/`](../adversarial/)).
- **Local wait errors:** 5 transactions hit the RPC rate limit while my client waited for them. All 5 were fetched afterwards, were final, and are included.

## Files

| Path | What |
|---|---|
| `contracts/eq_bench.py` | The benchmark contract (4 tasks × their principles) |
| `scripts/corpus.py` | Classification, summary and extraction inputs with expected answers |
| `scripts/run_bench.py` | Sends the transactions on studionet |
| `scripts/collect.py` | Fetches finalized transactions; writes `data/tx/` and `data/metrics.jsonl` |
| `scripts/analyze.py` | Tables, Wilson intervals, Fisher tests → `data/summary.json` |
| `tests/` | Direct-mode tests of the contract and the statistics helpers |
| `data/runs.jsonl`, `data/pilot_runs.jsonl` | Every sent transaction with its job and hash |
| `data/tx_hashes.csv` | All 431 hashes (408 measured, 17 pilot, 6 deployments) with outcome |
| `data/deployments.json` | The six contract addresses and deploy transactions |
| `data/tx/` | Trimmed raw transactions: every round's leader and validator results, votes, models, timestamps, fees |
| `run_all.sh` | Reproduces everything |
