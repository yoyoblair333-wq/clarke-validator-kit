# The consensus noise floor: how often do GenLayer validators running the same model give different answers to the same prompt?

> **Note for reviewers.** This is a benchmark of studionet (chain 61999), GenLayer's hosted development network, not a claim about Bradbury, Clarke or any third-party validator. It sent 75 studionet transactions (2 deployments, 3 pre-check transactions, 70 measurement transactions) and names validators only by the model their receipts bill. The claims were fixed and hashed in [`data/prereg.json`](data/prereg.json) before the first transaction, and every pre-registered result is reported below, including the one that failed. No dollar values appear anywhere. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: when two GenLayer seats run the same model on the same prompt, how often do their outputs differ, and how much of the network's dissent is that noise rather than real disagreement? Answer, from 595 seat outputs to six fixed prompts. On prompts with one right short answer, the same model gave the same bytes 480 times in 481 pairs: 228 of 228 on copy tasks and 252 of 253 on one-word facts (95% CI 97.7–100%). Not one of the 15 dissenting votes on those prompts came from a same-model difference. 14 came from one model (qwen3.8-27b) starting its answer with two blank lines, and 1 from grok-4.3 adding an explanation after "Paris". On ~250-word free text the picture flips. Two runs of the same model never matched once both outputs were non-empty (0 of 3,073 pairs), and the median first difference is at word 1. That is far earlier than the token-103 divergence that Thinking Machines traced to batch-dependent kernels at temperature 0. It points to sampling temperature, not kernel nondeterminism. So on long text, same-model noise causes rotation by itself: every long transaction (25 of 25) went to four rounds and ended `MAJORITY_DISAGREE`. Four of five pre-registered claims held. The cross-check against [receipts-atlas](../receipts-atlas/) did not: real contracts' same-model validators dissent 16.0% of the time (CI 11.9–21.1%), far above this study's short-prompt floor of 0 of 3. The two estimates measure different tasks, and the interval on this study's side rests on 3 seats.**

Date: December 4–5, 2026 (UTC). Transactions sent 23:25 to 00:23 UTC. Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`). Contracts: [`contracts/noise_floor.py`](contracts/noise_floor.py) (v2, main run, `0xA4B2d96117c4B05970D1A1A475E9AAB679Cc3A4A`) and [`contracts/noise_floor_v1.py`](contracts/noise_floor_v1.py) (v1, pre-check, `0xbCA45d3d8c8C242F72C7d949F861Bed3385bB8D9`). Code: [`nf/`](nf/). Independent verifier: [`verify.py`](verify.py). Data: [`data/`](data/). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) (39, offline).

**Independent verification: PASS, 57 of 57 checks** ([`data/crosscheck.json`](data/crosscheck.json)). `verify.py` shares no code with `nf/`. It has its own receipt parser, pairing and bootstrap (different resampling code and seed), reads the claim thresholds from `prereg.json` itself, and re-reads the original receipts-atlas file. It recomputes every count and rate below and every claim verdict. During development it found one inverted flag in the producer, which was fixed before any result was written up.

**One command reproduces everything:** `python reproduce.py` (or `./run_all.sh`). It checks the SHA-256 of the raw records, checks the pre-registration hash, lints both contracts, re-runs the pre-check rule, the analysis, `verify.py`, the leak scan, the manifest and the tests. It never sends a transaction.

## Key numbers

`S` is [`data/summary.json`](data/summary.json). "Two ways" names the second derivation of each number.

| What | Result | 95% CI | n | Field (`S.`) | Two ways |
|---|---|---|---|---|---|
| Transactions sent, all (cap 80) | **75** | | | `transactions.sent_total` | verify.py from run log |
| Seats in the main sample / with a printed output | 876 / **595** | | | `seats.in_main_sample`, `seats.with_output` | verify.py from raw receipts |
| **C1** Copy controls, same model, byte-identical | **100%** (228 / 228) | 100–100% | 228 pairs | `within_model.copy.exact` | verify.py; whitespace-normalised: 100% |
| **C2** One-word facts, same model, byte-identical | **99.6%** (252 / 253) | 97.7–100% | 253 pairs | `within_model.short.exact` | verify.py; normalised: 99.6% |
| Same, different models (copy / one-word) | 87.9% / 87.9% | 80.7–95.6% / 81.7–95.1% | 2,482 / 2,453 | `between_model.{copy,short}.exact` | normalised: **100% / 98.0%** |
| **C3** Long text, lowest per-model self-match (15 eligible models) | **0%**, 15 of 15 models below 50% | | ≥42 pairs each | `claims.C3`, `per_model_long_eligible` | verify.py |
| Long text, same model, byte-identical | 0.57% (18 / 3,160); **all 18 are empty-vs-empty** | 0.03–1.7% | 3,160 | `within_model.long.exact` | without empty outputs: **0 / 3,073** (`exploratory.long_without_empty_outputs`) |
| Long text, first differing word (median, IQR) / character (median) | **word 1** (0–4) / char 8 | | 3,141 pairs (1 censored) | `first_divergence.long` | verify.py recounts the pairs |
| Long pairs that diverge within the first 10 words | 92.3% | | 3,141 | `first_divergence.long.share_diverging_by_word_10` | |
| **C4** Long text, within-model / between-model mismatch | **0.994** (0.9943 / 0.9998) | 0.984–1.000 | | `claims.C4` | verify.py |
| Consensus view: validator of the leader's own model that differed from it, short prompts | **0 of 3** | 0–0 (bootstrap); Wilson 0–56% | 3 seats | `consensus_same_model_disagree.short.same_model_by_hash` | **by the chain's own votes: 0 of 3** (`…same_model_by_vote`); vote = hash comparison in 122 / 122 seats |
| Same, validator of a different model, short prompts | 12.6% (15 / 119) | 6.1–19.4% | 119 | `…short.different_model_by_hash` | by votes: 15 / 119 |
| Leader re-checking its own proposal (same node, seconds apart): copy / one-word / long | 19/19 / 19/19 / **1/67** | Wilson 83–100% / 83–100% / 0.3–8.0% | | `leader_recheck_match` | |
| **C5** receipts-atlas same-model validator disagree rate | **16.0%** (39 / 244) | 11.9–21.1% (Wilson) | 244 | `atlas.same_model` | verify.py from the atlas file itself |
| ...against different-model validators in the atlas | 27.6% (1,580 / 5,721) | 26.5–28.8% | 5,721 | `atlas.different_model` | |
| **C5 overlap** (atlas vs this study's 0 of 3) | **no** | | | `claims.C5` | verify.py, own intervals: no |
| Response cache on studionet (pre-check) | **none found**; median ms 6,864 → 7,752 on the identical repeat; no zero-token bills | | 48 seats | `precheck` | rule applied by `nf/precheck.py`, re-derived in verify via the sample |

CIs are 95% percentile intervals from a bootstrap that resamples transactions within each prompt (4,000 replicates, seed 20261204), unless marked Wilson. Bootstrap intervals cannot be wider than the data allow: where every pair matched, the interval is [1, 1]. Read the pair count with it.

## Pre-registered claims

Registered at 2026-12-04T23:24:33Z, SHA-256 `ebe4b398…f3ee11` ([`data/prereg.json`](data/prereg.json)). The first transaction was sent at 23:25:21Z. `run.json` stores the same hash, and `nf/live.py` refuses to send if the file and the hash differ. Every claim is reported, whatever it showed.

| Claim | Command | Threshold | Observed | Verdict |
|---|---|---|---|---|
| C1 Copy controls: within-model exact match (null: copying is noise-free) | `python -m nf.analyze` → `claims.C1` | ≥ 0.99 | 1.000 [1.000, 1.000], 228 pairs | **supported** |
| C2 One-token facts: within-model exact match | `python -m nf.analyze` → `claims.C2` | ≥ 0.95 | 0.996 [0.977, 1.000], 253 pairs | **supported** |
| C3 Long text: at least one model (≥10 pairs) self-matches < 50%; report first divergence | `python -m nf.analyze` → `claims.C3`, `first_divergence.long` | < 0.50 | 0.000; 15 of 15 models below; median first difference at word 1 | **supported** |
| C4 Long text: within-model mismatch ≥ 0.5 × between-model mismatch | `python -m nf.analyze` → `claims.C4` | ratio ≥ 0.5 | 0.994 [0.984, 1.000] | **supported** |
| C5 Same-model disagreement in receipts-atlas and in this study (short prompts) have overlapping 95% CIs | `python -m nf.analyze` → `claims.C5`; `python verify.py` | overlap | atlas [0.119, 0.211] vs this study [0, 0] (n = 3) | **not supported** |

**Reading C5 honestly.** The test as registered fails. It is also weak on this study's side. Studio cancels the slower seats once three votes agree ([studio-validators](../studio-validators/)), so on the short prompts only 3 validators ever sat in a round led by their own model. The 0-of-3 bootstrap interval is [0, 0]. The Wilson interval, [0, 56%], would overlap the atlas, but Wilson was not the registered method, so the verdict stands. The wider within-model evidence points the same way as the verdict: 1 mismatch in 481 short-prompt pairs (C1 + C2). That evidence is not the consensus-seat statistic C5 named, so it does not rescue C5. The plain reading: the 16% same-model dissent in the atlas is not a noise floor of the kind measured here. Those 36 studies' contracts asked harder questions, used comparative equivalence, and returned longer outputs. Model noise on a trivial prompt is close to zero. Same-model dissent on real tasks is not.

## In plain language

GenLayer lets a contract ask an AI model a question. Five validators each run their own model, and the answer stands only if enough of them agree. When they don't agree, the network picks a new leader and tries again (a "rotation"). Disagreement is meant to catch wrong answers. But AI models are not perfectly repeatable: ask the same model the same thing twice and you may get different text. Thinking Machines Lab showed that even with randomness switched off (temperature 0), a large model gave 80 different completions in 1,000 tries. The cause was how inference servers batch requests ([Horace He and Thinking Machines Lab, "Defeating Nondeterminism in LLM Inference", 10 September 2025](https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference/)). If that kind of noise were large on GenLayer, some dissent would be validators disagreeing with copies of themselves.

This study measured it directly. A contract sent six fixed prompts to every seat about 12 times each, and every seat printed what its model said. Then it compared outputs from the same model with each other, and with other models.

- **Short answers are stable.** When the right answer is one word or a string to copy, a model gives the same bytes again (480 of 481 pairs). The network's dissent on these prompts came from formatting. One model starts its reply with two blank lines, which the strict byte comparison counts as a different answer.
- **Long answers are never repeated.** Ask for a 250-word story and the same model writes a different story every time, usually from the first or second word. A contract that compares long text byte for byte will rotate through every round and end undecided. That happens here even when two validators run the same model.

## How this differs from existing kit work

| Kit item | What it does | Overlap / difference |
|---|---|---|
| [proof-of-model](../proof-of-model/) | Every seat answers a fixed battery and prints it to stdout; classifies which model wrote it | **Same mechanism** (per-seat stdout with token bills), borrowed on purpose. Different question: it asks *who* answered; this study asks *whether the same model answers the same way twice* and how that feeds strict-equality votes. Its validators always agree; here validators vote by strict equality, so the chain's own votes are a second measurement |
| [receipts-atlas](../receipts-atlas/) | Same-*family* affinity: validators disagree less with same-family leaders (20.6% vs 30.2%) | **Input overlap:** its seat table is mined here (C5) at the *model* level (16.0% vs 27.6%). The atlas cannot tell noise from judgement because it has no outputs; this study supplies outputs on controlled prompts |
| [determinism-replay](../determinism-replay/) | Deterministic contract code reproduces byte for byte on replay | Complementary: it covers everything *outside* non-deterministic blocks; this covers what happens *inside* the LLM call |
| [greyboxing](../greyboxing/) | Audit of GenVM's LLM module; stock sampling is temperature 0.7, no seed | Context for the main interpretation (sampling, not kernels). Studionet's router policy is not visible in receipts, so the temperature actually used here is not known |
| [judge-bias-replication](../judge-bias-replication/), [independent-execution](../independent-execution/), [ethpq-judge-audit](../ethpq-judge-audit/) | Each has a small run-twice or control arm (e.g. 0 of 12 jury flips, 1 of 12 single-model flips) | Those are side controls on judgement labels. This is the first kit study whose subject is same-model output variance, with copy, one-token and long-text conditions and a first-divergence measurement |

What is new: a direct, pre-registered measurement of GenLayer's same-model noise floor. It shows that short-prompt dissent on studionet is formatting between models, not noise within a model. It shows that long-text strict equality fails within one model, from the first words. And it finds the reason one specific model (qwen3.8-27b) causes rotations: it returns empty answers to long prompts and leading blank lines on short ones.

## 1. Design

**Contract** ([`contracts/noise_floor.py`](contracts/noise_floor.py)). `ask(pid, nonce)` picks one of six fixed prompts by id. The leader returns its model's **raw** output. Each validator runs the same prompt on its own model and agrees only if its raw output is byte-identical to the leader's: strict equality via `gl.vm.run_nondet`. Every seat prints `NF-OUT {pid, role, len, sha256, text[:2000]}` to stdout, which Studio stores per seat (`genvm_result.stdout`) beside the seat's token bill. `genvm-lint check` passes on both versions ([`data/genvm_lint.txt`](data/genvm_lint.txt)), and 7 direct-mode tests run it in the GenVM v0.2.16 SDK.

| Id | Class | Prompt |
|---|---|---|
| K1 | copy | Return exactly the following text and nothing else: VALIDATOR-NOISE-7Q3 |
| K2 | copy | Return exactly this sentence and nothing else: The quick brown fox jumps over the lazy dog. |
| T1 | one-token | What is the capital city of France? Answer with one word only. |
| T2 | one-token | What is 12 multiplied by 12? Answer with the number only. |
| L1 | long | A ~250-word story about a lighthouse keeper who finds a message in a bottle (plain prose) |
| L2 | long | Explain bicycle gears to a 12-year-old in ~250 words (plain prose) |

**Run** ([`nf/live.py`](nf/live.py)). 12 transactions per prompt (L1: 10 plus the 2 unsalted pre-check transactions, as registered), shuffled with seed 20261204, over 3 lanes from one throw-away account. Every JSON-RPC request went through one limiter (≤ 25 a minute, genlayer-py's and web3's own requests included) with the User-Agent `clarke-validator-kit-research/1.0 (consensus-noise-floor)`. The runner is resumable: a job with a hash is looked up, never re-sent. The hard cap was 80 transactions; 75 were sent, with no send errors and all finalized. Rotations were left at the studionet default, so every round of a rotating transaction adds seats.

**What a seat is.** Every executed seat in every round: the leader, the leader re-checking its own proposal (Studio records this as a second, validator-mode receipt), and each validator. Seats cancelled at quorum have no output (281 of 876). A seat's model is the model in its token bill. Labels such as `anthropic/claude-sonnet-5.5` (an OpenRouter seat) and `claude-sonnet-5.5` (a router seat) are kept apart, as registered.

**Pre-check for a response cache** ([`data/precheck.json`](data/precheck.json)). Before the main run, L1 was sent twice unsalted, back to back, and once with a nonce line the model is told to ignore. The registered rule would declare a cache if a second-copy seat matched a first-copy output of its model *and* was more than 4 times faster or billed 0 output tokens. Result: **no cache**. 1 byte-identical pair among 1,128 pre-check output pairs (two empty answers), no zero-token bills, and the identical repeat was slower, not faster (median 7.8 s against 6.9 s). The main run was therefore unsalted (`run.json: salt_main=false`).

## 2. Results

### Short prompts: the same model repeats itself; dissent is cross-model formatting

| Class | Within-model exact | Between-model exact | Between-model, whitespace-normalised |
|---|---|---|---|
| Copy (K1, K2) | 228 / 228 | 2,182 / 2,482 (87.9%) | 2,482 / 2,482 (100%) |
| One-token (T1, T2) | 252 / 253 | 2,155 / 2,453 (87.9%) | 2,404 / 2,453 (98.0%) |

The single within-model miss: grok-4.3 answered "Paris" once and once "Paris" followed by a paragraph explaining why. Every distinct short output ([`data/seats.csv`](data/seats.csv), column `text_prefix_200`):

| Prompt | Outputs (count) |
|---|---|
| K1 | `VALIDATOR-NOISE-7Q3` (51), `\n\nVALIDATOR-NOISE-7Q3` (4) |
| K2 | the sentence (48), `\n\n` + the sentence (2) |
| T1 | `Paris` (48), `\n\nParis` (2), `Paris` + explanation (1) |
| T2 | `144` (51), `\n\n144` (3) |

All 21 outputs starting with a blank line came from qwen3.8-27b (`exploratory.outputs_starting_with_blank_line_by_model`). Across the 48 short-prompt transactions, 11 drew a dissenting vote and 2 rotated. All 15 dissenting votes were between different models (`validator_disagree_votes_by_leader_model`). 14 trace to qwen3.8-27b's blank lines, as the dissenter or as the leader everyone else rejected, and 1 to grok-4.3's explanation. Both rotations were rounds led by qwen3.8-27b.

### Long prompts: no model repeats itself, and the divergence starts at once

Of 3,160 within-model long pairs, 18 matched, and all 18 are pairs of **empty** outputs. qwen3.8-27b returned an empty string 9 times in the main sample and minimax-m3 once (`exploratory.empty_outputs_by_model_prompt`). Without empty outputs, within-model matches are **0 of 3,073** and between-model 0 of 31,898. All 15 models with at least 10 long pairs self-match at 0%. The exception is qwen3.8-27b, at 14.6%, entirely from empties ([`data/per_model.csv`](data/per_model.csv)).

Where do two outputs of the same model part? Median at **word 1** (IQR 0–4), character 8, and 92.3% within the first 10 words. In Thinking Machines' temperature-0 experiment, 1,000 completions agreed for 102 tokens. Divergence at the first word is the signature of sampling at a temperature above 0. Stock GenVM samples at 0.7 with no seed ([greyboxing](../greyboxing/), `lib-llm.lua`). So on studionet, long-text disagreement is mostly the sampler, not the batch-dependent arithmetic that batch-invariant kernels remove. Even the same node re-checking its own proposal seconds later matched once in 67 rounds.

Consequence: all 25 long transactions (22 main, 3 pre-check) used all four rounds and ended `MAJORITY_DISAGREE`. Same-model validators were as likely to reject their own model's text (5 of 5) as other models were (217 of 217).

### How much dissent is noise?

| Prompt class | Within-model mismatch / between-model mismatch (`noise_ratio_within_over_between_mismatch`) |
|---|---|
| Copy | 0.00 (no within-model mismatch) |
| One-token | 0.03 [0.00, 0.17] |
| Long text | 0.99 [0.98, 1.00] |

On short prompts the noise floor is about zero. Strict-equality dissent there is differences between models, mostly formatting that a contract can normalise away (strip whitespace before comparing). On long text, essentially all dissent would happen even if every validator ran the same model. Byte equality on free text measures the sampler, not agreement. That is why GenLayer's docs steer such outputs to comparative or non-comparative equivalence.

## 3. Recommendations

**For contract authors.**
1. **Normalise before `strict_eq`.** Strip leading and trailing whitespace (and, for labels, case and a trailing period). On these prompts that alone would have removed 14 of the 15 dissenting votes and both rotations.
2. **Never compare free text byte for byte.** Within one model it fails 100% of the time here. Reduce long output to a canonical small value in code, or use a comparative principle.
3. **Treat an empty model answer as an error, not a value.** Two empty answers "agree" under strict equality. qwen3.8-27b returned empty strings to 9 of its long prompts.

**For GenLayer.**
1. **Publish the sampling parameters studionet's router policies use.** Receipts show the policy name, not the temperature, so nobody can tell sampling noise from kernel noise without it.
2. **Consider surfacing empty LLM responses as a seat error.** It would keep a model that silently returns nothing from counting as an agreeing juror.
3. **The qwen3.8-27b leading-blank-line behaviour** is a router or model formatting quirk worth fixing at the node. It is the single largest source of short-prompt dissent in this run.

## 4. Limitations and strongest counter-argument

**Strongest counter-argument:** *"You haven't measured inference nondeterminism at all. Studionet samples at a positive temperature, so of course long outputs differ. And your short prompts are so easy that any sampler gives the same token. The question the study set out to answer, how much dissent is kernel noise as in the Thinking Machines result, cannot be answered without temperature 0, which a contract cannot request."* That is correct, and this README does not claim otherwise. The measured quantity is the **total** same-model variance a GenLayer contract actually faces: sampling plus inference nondeterminism plus routing. Two pieces of evidence bound the kernel share without isolating it. Divergence comes at word 1, not deep into the text. And the copy and one-token prompts are near-perfectly repeatable, so whatever kernel noise exists is below what these prompts can show. Separating the two would need a node-side run with the temperature fixed at 0, which is outside what a contract can do.

Other limits:
- **C5 rests on 3 seats** on this study's side, because of early-quorum cancellation. The registered verdict is reported as is. The two estimates also measure different tasks: the atlas aggregates 36 studies' real contracts, many using comparative equivalence and longer outputs. The atlas Wilson interval treats seats as independent, which makes it too narrow.
- **Pairs are not independent.** Each output is in many pairs. Intervals come from a transaction-level bootstrap, but with 12 transactions per prompt they are approximate, and they collapse to [1, 1] or [0, 0] when every pair agrees.
- **Easy prompts by design.** Six prompts, two per class. Medium-length or judgement prompts (for example, a 20-word answer) were not tested, and the floor there is somewhere between the two extremes reported.
- **Model labels are what receipts bill.** [proof-of-model](../proof-of-model/) found router `gpt-6.1-sol` calls sometimes answered by Gemini under the same bill, so "same model" can occasionally be two models. That would inflate within-model mismatch, which is near zero on short prompts anyway.
- **Words, not tokens.** No tokenizer is shared across 15 models, so first divergence is counted in whitespace words.
- **One evening, one network.** Studionet's validators are GenLayer's test configuration and can change. Nothing here is measured on Bradbury or Clarke.
- **Truncation.** Studio keeps 5,000 characters of a seat's stdout. One v1 pre-check seat (long hidden reasoning) was cut off, which led to v2 (below). One v2 seat printed only a 2,000-character prefix, but its hash still decides matches. 1 within-model and 6 between-model long pairs from v1 were undetermined and excluded (`undetermined_pairs`).

## 5. Deviations from the registration

**D1** ([`data/deviations.json`](data/deviations.json), logged before the first main-run transaction). The main run used contract v2 instead of v1, at the cost of one extra deployment. The pre-check showed Studio's 5,000-character stdout cap. v2 prints the SHA-256 and length of the full output plus a 2,000-character prefix, so every pair is compared exactly. The prompts are identical (tested). No claim, threshold or definition changed.

**Exploratory, added after seeing data:** the `exploratory` block in `summary.json` (empty outputs, leading blank lines, long-text rates without empty outputs). It is labelled as such and is not part of any claim verdict.

## 6. Verified vs not verified

| Item | Status |
|---|---|
| Every count, rate and claim verdict in this README | **Verified**: independently re-derived by `verify.py` from the raw receipts (57 / 57) |
| Bootstrap intervals | Re-derived with an independent bootstrap; agree within ±0.03 |
| Pre-registration predates the first transaction and was not edited | **Verified** (hash and timestamps, `tests/test_prereg.py`) |
| The chain's strict-equality votes match the hash comparison | **Verified**, 344 / 344 validator seats (122 short, 222 long) |
| No response cache on studionet for identical prompts | **Verified** for this pre-check (3 transactions, 48 seats); not proven in general |
| No key material in this folder | **Verified** (`nf/leakscan.py`: 42 files scanned against the kit key file, 0 hits; [`data/leak_scan.json`](data/leak_scan.json)) |
| Share of long-text divergence due to kernel (batch) nondeterminism vs sampling | **Not verified**: needs temperature 0, unavailable to a contract |
| Studionet's actual sampling temperature | **Not verified**: not in receipts |
| Anything about Bradbury, Clarke or third-party validators | **Not tested** |

## 7. Reproduce

```bash
python reproduce.py          # offline: every number, verify.py, leak scan, manifest, tests
```

Live run (already done; resumable; at most 80 transactions; throw-away key role `noisefloor` in `~/.config/glkit/keys.json`, written only under `keys.json.lock`, never printed; needs genlayer-py 0.19.x):

```bash
python -m nf.prereg && python -m nf.live deploy && python -m nf.live precheck && \
python -m nf.precheck --decide && python -m nf.live deploy2 && python -m nf.live run 3
```

## Files

| Path | What |
|---|---|
| `contracts/noise_floor.py`, `contracts/noise_floor_v1.py` | NoiseFloor v2 (main run) and v1 (pre-check) |
| `data/prereg.json` | Claims, definitions, pre-check rule and plan, hashed before the first transaction |
| `data/deviations.json` | D1 (contract v2) |
| `data/live/transactions.jsonl.gz`, `data/live/run.json`, `data/live/SHA256SUMS` | Raw studionet records and run log, with hashes |
| `data/precheck.json` | Cache pre-check evidence and verdict |
| `data/seats.csv` | One row per seat (876 in sample, 900 in all): model, vote, timing, tokens, hash, 200-character prefix |
| `data/per_model.csv` | Within-model match per class and model |
| `data/atlas_same_model.csv` (+ `.source.json`) | The receipts-atlas validator seats used for C5, with source SHA-256 |
| `data/summary.json`, `data/crosscheck.json` | Producer results and the independent re-derivation |
| `nf/` | Prompts, runner, seat parser, statistics, analysis, pre-registration, leak scan, manifest |
| `verify.py`, `reproduce.py`, `run_all.sh`, `tests/` | Verification, one-command reproduction, 39 offline tests |
