# Token amplification: how many validator LLM tokens one unit of studionet fee buys, from 1k to 100k-token prompts

> **Note for reviewers.** This is fee-design evidence about studionet (chain 61999), GenLayer's hosted development network, not an exploit and not a claim about Bradbury, Clarke or any third-party validator. It sent 31 studionet transactions (budget 40), one at a time at under 25 requests a minute, with prompts of at most ~100k tokens; no denial-of-service attempt was made or tested. The claims were fixed in [`data/prereg.json`](data/prereg.json) at 2026-12-05T00:41:06Z (SHA-256 `dbcb2e2c…1fdcd2`), before the first transaction at 2026-12-05T00:42:20Z, and every one is reported below, including the one that failed. Dollars appear only for third-party LLM list prices, never for GEN or on-chain fees. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**The question: studionet's fee is `314,512 + 16 × (receipt bytes − 1,032)` gas per round receipt, with no term for compute or tokens ([execution-benchmark](../execution-benchmark/), [verdict-cost](../verdict-cost/), [genvm-sandbox](../adversarial/genvm-sandbox/)). As an LLM prompt grows from ~1k to ~8k, ~32k and ~100k tokens, and as rotations multiply seats, how many validator tokens does one unit of fee buy, and where is the cap? Answer: the fee did not move at all. Every one of the 19 size-sweep transactions was charged exactly 78,644 ×10⁹ base units (314,576 gas), while the summed token bill of the seats that ran grew from a median of 5,032 to 428,966 tokens (85.2x, 95% CI 78.0–102.2). One gas bought 16.00 validator tokens per thousand at ~1k and 1,364 per thousand at ~100k; one `noop()`-sized fee bought about 5,031 tokens at ~1k and 428,879 at ~100k. No cap appeared up to ~100k tokens: 0 seat errors, 0 timeouts, and one seat billed 130,467 input tokens for a single call. Rotations are the one multiplier the fee does see: a rotation-forcing prompt raised the token bill 5.3x and the fee 4.0x (four round receipts), so tokens per gas rose only 1.32x. A token-aware fee term would cut the cross-subsidy inside the flat fee from 0.37 to 0.19 of all fees on receipts-atlas's 434 token-billed verdicts, at the same total revenue.**

Date: December 5, 2026 (UTC); transactions sent 00:42:20–01:02:13 UTC. Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: GenLayer studionet (`https://studio.genlayer.com/api`). Contract: [`contracts/tok_amp.py`](contracts/tok_amp.py) (`TokAmp`, GenVM v0.2.16 SDK, `genvm-lint` passes: [`data/genvm_lint.txt`](data/genvm_lint.txt)), deployed at [`0x21beC9E7f209f5d00A98f4C1cAd3BE5E611427De`](https://explorer-studio.genlayer.com/address/0x21beC9E7f209f5d00A98f4C1cAd3BE5E611427De). Code: [`tokamp/`](tokamp/). Independent verifier: [`verify.py`](verify.py). Data: [`data/`](data/). Lineage: [`MANIFEST.json`](MANIFEST.json). Tests: [`tests/`](tests/) (offline).

**Independent verification: PASS, 31 of 31 checks** ([`data/verify_report.json`](data/verify_report.json)). `verify.py` shares no code with `tokamp/`. It reads each receipt's own `policy_snapshot` and `locked_prices`, re-derives every fee (receipt bytes = wrapper + agreed-output bytes, gas from the formula, fee = gas × price, one receipt fee per attempt, charged = paid − refunded), finds every token bill with its own JSON walk, recomputes C1–C4, the controls, the tokenizer cross-check and the atlas cross-subsidy with NumPy and pandas, and compares each with [`data/summary.json`](data/summary.json).

**One command reproduces everything:** `python reproduce.py`. It checks the pre-registration hash, lints the contract, re-runs the analysis, `verify.py`, the leak scan, this README's render, the manifest and the tests. It never sends a transaction (`python reproduce.py --live` resumes the studionet run; finished jobs are skipped).

## Key numbers

| What | Number | summary.json field |
|---|---:|---|
| Transactions sent / analysed / send failures | 31 / 31 / 0 | `transactions_sent`, `transactions_analyzed` |
| Fee of every size-sweep transaction (~1k to ~100k tokens) | **78,644 ×10⁹** (314,576 gas); `noop()` 78,628 ×10⁹ | `controls.llm_size_cells_fees_distinct_x1e9` |
| Summed per-seat token bill, ~1k → ~100k, median | **5,032 → 428,966** (85.2x, CI 78.0–102.2) | `cells.*.bill_median`, `claims.C2` |
| Validator tokens per 1,000 gas, ~1k → ~100k (all seat receipts) | **16.00 → 1,364** | `headline.tokens_per_1000_gas_*` |
| ...the same, counting one bill per node per round (second way) | 11.60 → 1,043 (89.9x) | `cells.*.tokens_per_gas_dedup_median` |
| Validator tokens per `noop()`-sized fee, ~1k → ~100k | 5,031 → 428,879 | `headline.tokens_per_noop_fee_*` |
| Cap | **none observed up to ~100k tokens**; seat errors 0, timeouts 0; largest single bill 130,467 input tokens | `cap` |
| Rotation-forcing prompt (~8k, ambiguous evidence, one-letter answer) vs clear ~8k | bill **5.3x** (CI 4.4–5.7), fee 4.0x, tokens per gas 1.32x; 4 MAJORITY_DISAGREE, 4 rounds each | `claims.C4`, `rotation` |
| Deterministic control, same prompt built, no model call | token bill 0 in 4 of 4; fee = `noop()` in 4 of 4 | `controls` |
| Receipt input tokens within ±30% of the offline count (o200k / cl100k) | 121 of 148 (81.8%) / 121 of 148 | `tokenizer_cross_check` |
| LLM list-price cost, median per transaction, ~1k → ~100k | $0.0043 → **$0.38** (range $0.24–$0.60); all 31 transactions $3.66 | `dollars` |
| Cross-subsidy in the flat fee, atlas token-billed verdicts | **0.372** of all fees (CI 0.347–0.395), n = 434 | `fee_term.schedules.current` |
| ...with a revenue-neutral token term (50% / 90% of the fee per token) | 0.186 / 0.037 | `fee_term.schedules.neutral_alpha_*` |

Brackets are 95% intervals: percentile bootstrap of medians and of ratios of medians (each cell resampled independently, 10,000 resamples, seed 20261205), Wilson for proportions, transaction bootstrap (2,000 resamples) for cross-subsidy. n per cell is in the table in section 2. Fees are studionet base units (×10⁹) or gas (250,000,000 base units each), never converted to money.

## Pre-registered claims

Registered at 2026-12-05T00:41:06Z, SHA-256 `dbcb2e2ce52c4cc43c94654701c757d4bc99a4f39c2b53b6410004555a1fdcd2`. One amendment, logged in [`data/prereg_amendments.json`](data/prereg_amendments.json) at 2026-12-05T00:42:14Z, also before any transaction: the contract's answer parser was changed to take the first standalone letter, because "The answer is C" would otherwise have parsed as "E" from "THE"; prompts, sizes, cells, claims and thresholds did not change. The deployed source hash equals the amended one (`tests/test_analysis.py`).

| Claim | Command | Threshold | Observed | Verdict |
|---|---|---|---|---|
| C1 The fee is byte-identical, or follows the receipt-bytes formula, at all sizes | `python verify.py --show C1` | ≥ 95% of transactions | 31 of 31 (100.0%, Wilson 89.0%–100.0%) | **supported** |
| C2 Summed per-seat token bill grows ≥ 20x across the size range | `python verify.py --show C2` | ≥ 20x | 85.2x [78.0, 102.2] | **supported** |
| C3 Tokens per fee unit at the largest size ≥ 100x the 1k level | `python verify.py --show C3` | ≥ 100x | 85.2x [78.0, 102.2] | **not supported** |
| C4 A rotation-forcing prompt raises the bill ≥ 3x at the same output size | `python verify.py --show C4` | ≥ 3x | 5.3x [4.4, 5.7] | **supported** |
| Cap (report, no threshold) | `python -m tokamp.analyze` → `cap` | | none observed up to ~100k tokens | reported |

**Reading C3 honestly.** The registered test fails: 85.2x, not 100x. Because the fee was identical at every size, C3 is the same ratio as C2, and the prompt alone grew 100.9x (o200k). The shortfall is mostly which models happened to sit on billed seats. Billed input tokens ran 1.217x the o200k count on average at ~1k (models: claude-sonnet-5.5, gemini-3.5-flash-lite, gemma-4-31b-it, gpt-6.1-sol, gpt-oss-120b, grok-4.3, qwen3.8-27b) but 1.091x at ~100k (only deepseek-v4.1-flash-1017, gemini-3.5-flash-lite, gpt-6.1-sol, gpt-oss-120b, qwen3.8-27b), because tokenizers differ by model (2.1); that alone predicts 90.4x. Output tokens, which do not grow with the prompt (30.2 per receipt at ~1k), and the use of medians rather than means account for the rest. The bootstrap interval, 78.0–102.2x, includes 100, and the second count (one bill per node per round) gives 89.9x. None of that changes the verdict: at n = 4–5 per cell the data do not show ≥ 100x. They do show that what one unit of fee buys in validator tokens rose by about two orders of magnitude over a 100x prompt range, with the fee fixed.

## In plain language

A GenLayer transaction that asks an AI model a question is run by a leader and checked by validators, and on studionet each of them sends the prompt to its own model (each with `strict_eq`, the leader twice: once to propose, once to check). The validators pay their model providers per token. The network charges the sender per byte of the *receipt*, which holds the agreed answer, not the prompt. So a contract that builds a 400,000-character prompt and asks for a one-letter answer costs its sender exactly what a 4,000-character prompt costs, while the validators' combined bill grows about 85-fold. This study measured that gap with a controlled contract, checked the fee arithmetic on every receipt, and proposes a fee term that would close most of it.

## How this differs from existing kit work

| Kit item | Its question | Overlap with this one |
|---|---|---|
| [execution-benchmark](../execution-benchmark/) | What each workload knob does to fee and time; derived the fee formula (132/132 receipts) | **The fee formula is taken from it and re-tested here (C1, 31 of 31).** It ran one-word LLM blocks only; prompt size was not varied and token bills were not counted |
| [adversarial/genvm-sandbox](../adversarial/genvm-sandbox/) | GenVM's isolation and limits, from source and probes | **Same concern, now measured.** It found from source that LLM calls are "charged in GEN time units, not tokens" and that the SDK has no prompt-size check, and said token-cost amplification was "an inference" not run live. This study runs it live, at modest sizes |
| [verdict-cost](../verdict-cost/) | Dollar cost of a verdict's LLM calls | **Its price list is reused** ([`data/prices.json`](data/prices.json) is a copy). It priced rebuilt prompts of existing transactions; here the prompt size is the controlled variable and the bills come from receipts |
| [receipts-atlas](../receipts-atlas/) | Patterns across 2,550 kit transactions; tokens per verdict (median 4,342) | **Its token-billed verdicts are the input of the fee-term calculation** (section 3). No findings shared |
| [benchmarks](../benchmarks/) | Static prompt sizes of five contracts (median 424–857 tokens) | Puts this study's sizes in context: real contracts here are at the ~1k end; ~100k is a stress point, not typical use |
| [consensus-noise-floor](../consensus-noise-floor/) | Same-model output noise; long free text rotates | Related mechanism for rotations (there: free text; here: ambiguous evidence with a one-letter answer). It does not count tokens per fee |

**Overlap verdict: partial, on inputs and method, not on findings.** The fee formula and the price list are reused and credited; the token-per-fee measurement across prompt sizes, the rotation comparison at fixed output size, the cap search and the fee-term proposal are new.

## 1. Design

**One contract, one knob.** `TokAmp.ask(n_chars, kind)` builds its prompt *inside the contract* from two small arguments, so calldata is a few bytes at every size. The evidence section is generated deterministically (`routine_line`, `witness_line` in [`contracts/tok_amp.py`](contracts/tok_amp.py)); offline code imports those same functions from the contract file, so the counted text is byte-for-byte the text the validators received (SHA-256 per prompt in `prereg.json`). The model's answer is reduced to one capital letter A–F (`Z` if none) inside `strict_eq`, so the agreed output, and with it the receipt, is the same 4 bytes at every size.

- `kind = "clear"`: the evidence is routine shipping records declared irrelevant; the question is "is 7 a prime number?", answer A or B.
- `kind = "ambiguous"` (rotation-forcing): every second line is a witness statement placing the crate at one of six depots, cycled evenly, each with an "incomplete ledger" caveat; the answer must be one letter A–F. No depot is supported best, so models pick different letters and `strict_eq` rejects the leader's answer.
- `det(n_chars, kind)` (control): builds the identical prompt and derives a letter in deterministic code; no model call.
- `noop()`: baseline.

**Sizes.** Evidence of 3,700 / 31,700 / 127,000 / 397,000 characters, giving whole prompts of 989, 8,006, 31,935, 99,759 o200k tokens (`data/token_counts.json`, two offline tokenizers via `scripts/count_tokens.js`). The rotation cell uses the ~8k size (7,932 tokens). A ~64k reserve cell was registered for use only if ~100k failed; it was not needed.

**Plan** ([`tokamp/plan.py`](tokamp/plan.py)): 1 deploy, `noop` × 3, each deterministic control × 1, clear ~1k/~8k/~32k × 5, ~100k × 4, ambiguous ~8k × 4: 31 transactions. Shuffled rep by rep with a fixed seed, so rep 0 (one of every cell) was also the pilot; it is included. One throw-away account (role `tokamp` in `~/.config/glkit/keys.json`, written under `keys.json.lock`, never printed), one transaction at a time, every HTTP request ≥ 2.6 s apart with a custom User-Agent ([`tokamp/net.py`](tokamp/net.py)).

**Measures** (from each FINALIZED transaction exactly as `eth_getTransactionByHash` returned it, [`data/raw_transactions.jsonl.gz`](data/raw_transactions.jsonl.gz)):
- *Token bill:* the sum of `execution_stats.llm.tokens[*].input + output` over every seat receipt in every round: the leader's proposal and its own check (both are separate model calls; their bills differ in some transactions) and every validator. Second way: one bill per node per round (the larger, if a node has two).
- *Fee:* charged = `primary_fee_spent` + `message_fee_consumed` (= `paid_fee_value` − `total_refunded`); `proposalReceipt` for gas and receipt bytes; `historical_execution_attempts` for the receipt fee of each round.
- *Tokens per fee unit:* token bill ÷ (charged ÷ 250,000,000), i.e. tokens per gas.
- *Dollars:* each seat receipt's input and output tokens × its model's list price (standard tier, read 2026-12-04, from [verdict-cost](../verdict-cost/data/prices.json)).

## 2. Results

| Cell | What | Prompt tokens (o200k) | n | Result | Rounds | Billed / seat receipts | Token bill, median [95% CI] | One per node-round | Fee (×10⁹) | Tokens per 1,000 gas | LLM list price, median |
|---|---|---:|---:|---|---:|---|---:|---:|---|---:|---:|
| `base` | `noop()` baseline | 0 | 3 | 3 MAJORITY_AGREE | 1.0 | 0 of 6 | **0** [0, 0] | 0 | 78,628 | 0.00 | $0.0000 |
| `det_1k` | control: ~1k prompt, deterministic | 989 | 1 | 1 MAJORITY_AGREE | 1.0 | 0 of 6 | **0** [0, 0] | 0 | 78,628 | 0.00 | $0.0000 |
| `det_8k` | control: ~8k, deterministic | 8,006 | 1 | 1 MAJORITY_AGREE | 1.0 | 0 of 6 | **0** [0, 0] | 0 | 78,628 | 0.00 | $0.0000 |
| `det_32k` | control: ~32k, deterministic | 31,935 | 1 | 1 MAJORITY_AGREE | 1.0 | 0 of 6 | **0** [0, 0] | 0 | 78,628 | 0.00 | $0.0000 |
| `det_100k` | control: ~100k, deterministic | 99,759 | 1 | 1 MAJORITY_AGREE | 1.0 | 0 of 6 | **0** [0, 0] | 0 | 78,628 | 0.00 | $0.0000 |
| `clear_1k` | ~1k-token prompt, one model call | 989 | 5 | 5 MAJORITY_AGREE | 1.0 | 4 of 6 | **5,032** [4,557, 5,361] | 3,649 | 78,644 | 16.00 | $0.0043 |
| `clear_8k` | ~8k | 8,006 | 5 | 5 MAJORITY_AGREE | 1.0 | 4 of 6 | **34,576** [32,223, 41,284] | 31,075 | 78,644 | 109.91 | $0.0371 |
| `clear_32k` | ~32k | 31,935 | 5 | 5 MAJORITY_AGREE | 1.0 | 4 of 6 | **147,164** [145,463, 165,299] | 147,103 | 78,644 | 467.82 | $0.14 |
| `clear_100k` | ~100k | 99,759 | 4 | 4 MAJORITY_AGREE | 1.0 | 4 of 6 | **428,966** [399,187, 484,232] | 327,956 | 78,644 | 1,363.63 | $0.38 |
| `amb_8k` | ~8k, rotation-forcing (ambiguous evidence) | 7,932 | 4 | 4 MAJORITY_DISAGREE | 4.0 | 18 of 24 | **182,430** [178,932, 186,825] | 141,449 | 314,576 | 144.98 | $0.26 |

What it shows:

1. **The fee is blind to prompt size.** All size-sweep transactions had receipt bytes 1,036 and a fee of 78,644 ×10⁹, 16 ×10⁹ above `noop()` (the 4 bytes of the one-letter answer × 16 gas × 250,000,000). The deterministic control, which builds the same 400,000-character prompt and drops it, cost exactly `noop()`. Prompt size changed nothing the fee sees.
2. **The validators' bill is not blind to it.** Median billed tokens: 5,032, 34,576, 147,164, 428,966 at ~1k, ~8k, ~32k and ~100k. Studionet cancels the slowest seats once three votes agree, so 4 of 6 seat receipts carried a bill in a typical transaction; with no early quorum (Bradbury-style, see [verdict-cost](../verdict-cost/)) every seat would run and the bill would be about 1.5x these figures.
3. **No cap up to ~100k tokens.** Every ~100k transaction was accepted in one round, with no seat error and no timeout. The largest single receipt billed 130,467 input tokens (qwen3.8-27b at clear_100k; its tokenizer counts the prompt as 1.31x o200k). GenVM's SDK has no prompt-size check ([genvm-sandbox](../adversarial/genvm-sandbox/)); the limits that would eventually bind are each model's context window and the per-call timeout (60 s, from source), neither reached here. Only 5 of 12 model families happened to sit on a billed seat at ~100k, so a smaller window on another model was not tested.
4. **Rotations multiply both sides.** All 4 ambiguous transactions used all 4 rounds and ended `MAJORITY_DISAGREE`: 17–19 billed receipts against 4 in a clear transaction. The fee is charged per round (78,644 ×10⁹ for each of the 4 attempts), so it rose 4.0x while the bill rose 5.3x. Validators also wrote longer answers on the hard question (median 11,158 output tokens per transaction against 65). The rotation lever is therefore mostly priced; the size lever is not priced at all.
5. **Time.** Wall-clock time to a decision (client side, 8 s polling) was 26.4 s at ~1k and 34.8 s at ~100k; rotations took 118.3 s.

### 2.1 Tokenizer cross-check

Each seat receipt's input tokens were divided by the offline count of the prompt it was sent. Median ratio 1.022 (o200k) and 1.020 (cl100k); **121 of 148 receipts (81.8%, Wilson 74.8%–87.1%) were within ±30%** under both tokenizers. Per model (median receipt / o200k): claude-sonnet-5.5 1.62, deepseek-v4.1-flash-1017 1.00, gemini-3.5-flash-lite 1.24, gemma-4-31b-it 1.29, glm-5.3 1.05, gpt-6.1-sol 1.00, gpt-oss-120b 1.01, grok-4.3 1.03, kimi-k2.7-code 1.00, minimax-m3 1.02, mistral-large-2512 1.26, qwen3.8-27b 1.31. The misses are models whose tokenizers count this English text as 1.24–1.62x what the OpenAI tokenizers do (claude-sonnet-5.5 most). An offline count is therefore a good fee basis for OpenAI-tokenizer models and an underestimate of up to 1.6x for others; prompt bytes are a model-neutral proxy (median 3.95 bytes per billed input token here).

### 2.2 What it costs validators, in dollars

At the list prices of the models that were actually billed, a ~100k transaction cost the seats that ran a median of $0.38 ($0.24–$0.60), against $0.0043 at ~1k. The same median bill would cost $0.0129 if every seat ran the cheapest model on the list and $0.86 if every seat ran the dearest (input price only). All 31 transactions together: $3.66. These are third-party LLM charges to validator operators; the sender's fee did not change.

## 3. A token-aware fee term

**Proposal.** Meter what each seat sends to its model, the way the receipt's agreed-output bytes are already metered, and charge it per seat that runs:

```
gas = 314,512 + 16 × (receiptBytes − 1,032)                      # today, per round receipt
    + g × Σ over seats that ran a model call ( promptBytes + outputBytes )   # proposed
```

GenVM already counts `nondeterministicOutputBytes` in its fee buckets; a sibling bucket for prompt bytes passed to `exec_prompt` (and the bytes returned) is the same kind of change. Bytes, not tokens, because bytes are model-neutral and every node computes the same count for a prompt built deterministically; a provider's token count is neither (2.1). Two calibrations of g:

- **Receipt parity:** price a prompt byte like a receipt byte, g = 16 gas per byte ≈ **63.2 gas per billed token** at the 3.95 bytes per token measured here. This adds to today's fee, and roughly doubles it for a typical ~1k-token prompt.
- **Revenue-neutral:** keep total fees on the atlas sample unchanged and collect a share α per token and the rest per round receipt. α = 0.5 gives 157,256 gas per round + 36.72 gas per token: a ~1k-token prompt then pays about what it pays today and a ~100k prompt pays for its tokens. This is the variant I recommend, because it does not raise the cost of ordinary contracts.

What the study's own transactions would have paid (medians):

| Cell | Gas today | Receipt parity (multiple of `noop()`) | Revenue-neutral, α = 0.5 (multiple of `noop()`) |
|---|---:|---:|---:|
| `clear_1k` | 314,576 | 632,598 (2.0x) | 342,031 (1.09x) |
| `clear_8k` | 314,576 | 2,499,779 (7.9x) | 1,426,887 (4.54x) |
| `clear_32k` | 314,576 | 9,615,341 (30.6x) | 5,561,118 (17.68x) |
| `clear_100k` | 314,576 | 27,425,227 (87.2x) | 15,908,888 (50.58x) |
| `amb_8k` | 1,258,304 | 12,787,848 (40.7x) | 7,327,835 (23.30x) |

**Cross-subsidy, on receipts-atlas's 434 token-billed verdicts** ([`tokamp/feeterm.py`](tokamp/feeterm.py); studionet, 2026-12-04; 2,882,371 billed tokens over 673 rounds). Cross-subsidy = ½ Σ |verdict's share of fees − its share of tokens|: the fraction of all fees that would have to move between verdicts for fees to track token cost. Today a verdict's tokens vary 752.8x while its fee varies 4.0x (rounds only). The top tenth of verdicts by tokens used 33.4% of all tokens and paid 12.2% of fees; the bottom half used 15.6% and paid 32.4%.

| Fee schedule | Gas | Cross-subsidy vs tokens [95% CI] | vs list-price dollars | Total fees vs today | Max / min fee |
|---|---|---:|---:|---:|---:|
| one noop receipt per round (studionet today) | 314,512 per round | **0.372** [0.347, 0.395] | 0.398 | 1.00x | 4.0x |
| revenue-neutral, 50% per token | 157,256 + 36.72 per token | **0.186** [0.173, 0.198] | 0.245 | 1.00x | 25.1x |
| revenue-neutral, 90% per token | 31,451 + 66.09 per token | **0.037** [0.035, 0.040] | 0.167 | 1.00x | 158.8x |
| today's receipt plus prompt bytes priced like receipt bytes | 314,512 + 63.20 per token | **0.200** [0.188, 0.210] | 0.256 | 1.86x | 22.2x |

The atlas does not store receipt bytes, so each round is charged the `noop()` receipt in every schedule; the omitted agreed-output term is under 0.2% of a round for small outputs ([execution-benchmark](../execution-benchmark/)) and the same in every row. The dollar column stays higher than the token column under any gas schedule because validators choose their models and list prices differ 67-fold per input token; a fee in gas can make heavy prompts pay for heavy prompts, not for the model a validator picked.

## 4. Limitations and strongest counter-argument

- **Strongest counter-argument: this is a property of studionet's fee policy, which is a development configuration.** Studionet charges receipts only (storage bucket 0, GenVM execution bucket 0, `genPerTimeUnit` 1). Bradbury or Asimov may price time units in GEN that track longer runs, and the validators' own commit timeouts limit how long a call can take. If time were priced, long prompts would pay something, though time is a weak proxy here: ~100k prompts took about 8.4 s longer than ~1k ones, for 85.2x the tokens. The claim made is narrow: on studionet, on 5 December 2026, the fee did not depend on prompt size at all.
- **Small n.** 4–5 transactions per size cell; enough for the fee (no spread at all) and for the ~85x growth of the bill, not for a precise ratio (C3's interval spans 78–102x). Which models sat on billed seats varied by draw and moves the ratio.
- **Idle seats are not billed.** Studio cancels seats once three votes agree; those seats show no token bill. If a cancelled seat had already sent its prompt, its provider charged it and this study undercounts.
- **The leader's two receipts.** The leader proposes and then checks; both receipts carry a bill, sometimes with different token counts, so both are counted. Counting one per node per round instead (the second way above) changes the ratios by 5.4%.
- **One prompt design.** Filler that the question says to ignore. A contract that puts fetched web pages into a prompt has the same fee behaviour (the fee sees only the agreed output), but its validators' prompts may differ from the leader's.
- **Cap tested only to ~100k.** Larger prompts were not sent, by design (no stress testing on a shared network). The bound that applies above that is the smallest context window among the models seated, which this study did not determine.
- **Atlas fee model.** The cross-subsidy uses round counts, not the atlas transactions' charged fees, which the atlas does not keep for most of them.
- **Dollars are list prices** on 4 December 2026; validators may pay less (batch, caching, self-hosting) or more.

## 5. Reproduce

```
python reproduce.py            # offline: prereg hash, lint, analysis, verify.py, leak scan, README, MANIFEST, tests
python reproduce.py --live     # also resume the studionet run first (needs genlayer-py >= 0.19; resumable, cap 40 tx)
```

Offline needs Python 3.11+, NumPy, pandas, pytest, `genlayer-test` 0.29.2 and `genvm-linter` 0.11.0. Recounting tokens needs Node and `gpt-tokenizer@2` (`TOKAMP_NODE_PATH`); the counts are cached in `data/token_counts.json` and checked against the registered ones by the tests.

Leak scan ([`data/leak_scan.json`](data/leak_scan.json)): 36 files checked against 175 local keys: 0 key hits, 0 secret-pattern hits.

## Transactions

All on studionet; the contract's deploy is the first row. Receipts, trimmed metrics and seats: [`data/raw_transactions.jsonl.gz`](data/raw_transactions.jsonl.gz), [`data/metrics.jsonl`](data/metrics.jsonl), [`data/seats.csv`](data/seats.csv).

| Job | Transaction | Result |
|---|---|---|
| deploy | [`0x8007299a3cc8a8ac…`](https://explorer-studio.genlayer.com/tx/0x8007299a3cc8a8ac809e3765620bf46c19dff645a6575323672f45ebcff57eb2) | MAJORITY_AGREE |
| det_1k|0 | [`0x23916a2094337d99…`](https://explorer-studio.genlayer.com/tx/0x23916a2094337d995be968b47afb5e06af0a3b744f2d5014e7cfdd615e2340e5) | MAJORITY_AGREE |
| clear_100k|0 | [`0xa4e40169a72c385f…`](https://explorer-studio.genlayer.com/tx/0xa4e40169a72c385fe08516981940c0162372aa604be108ef55432ccd047e21b6) | MAJORITY_AGREE |
| det_8k|0 | [`0x7f64b5f7174a640a…`](https://explorer-studio.genlayer.com/tx/0x7f64b5f7174a640a640e0b41895b1f372885a636327777b8047db9137173d1a4) | MAJORITY_AGREE |
| det_100k|0 | [`0xb58333fe56a4e30b…`](https://explorer-studio.genlayer.com/tx/0xb58333fe56a4e30b2faed4ec988877554ba2521e6fa841e008b88d95ca8bd87a) | MAJORITY_AGREE |
| det_32k|0 | [`0xc778521014a80a10…`](https://explorer-studio.genlayer.com/tx/0xc778521014a80a10c3bb86acb89638a475a6f8260fd24826aff8088e22e9f490) | MAJORITY_AGREE |
| clear_1k|0 | [`0x1e542505fec790da…`](https://explorer-studio.genlayer.com/tx/0x1e542505fec790da14ac3c9db6b6c0d2dbe25f04c92ff72f5cdd18706f8e4c92) | MAJORITY_AGREE |
| clear_32k|0 | [`0xc337321e644a8216…`](https://explorer-studio.genlayer.com/tx/0xc337321e644a821691c1a9dc55dab2f05977bedbabcfd7282c0625944ce0e6f7) | MAJORITY_AGREE |
| amb_8k|0 | [`0x49716ef8ae014c63…`](https://explorer-studio.genlayer.com/tx/0x49716ef8ae014c63bc54efef0358c49ca67755ed76bbca64f7d5cbd92f96df66) | MAJORITY_DISAGREE |
| clear_8k|0 | [`0x119ad9b7ea0ad504…`](https://explorer-studio.genlayer.com/tx/0x119ad9b7ea0ad5041d1e21f1bafa5a90ef698b7c25e3410476411262c8095151) | MAJORITY_AGREE |
| base|0 | [`0xa3a11702fd919cbe…`](https://explorer-studio.genlayer.com/tx/0xa3a11702fd919cbed6b0cccc1963c8cd97f8172476c5f63c7ea99b086d5c234f) | MAJORITY_AGREE |
| clear_32k|1 | [`0x60a1ed83ad7507b4…`](https://explorer-studio.genlayer.com/tx/0x60a1ed83ad7507b4404323653f3f06ab9c6472d8582703a61fb62d8f80189705) | MAJORITY_AGREE |
| clear_1k|1 | [`0x1bf2c278073851da…`](https://explorer-studio.genlayer.com/tx/0x1bf2c278073851da3de2070fa5c6808e031235dbceec034e797a7f4f4db89de4) | MAJORITY_AGREE |
| clear_8k|1 | [`0x05e7f8dc012ca1ca…`](https://explorer-studio.genlayer.com/tx/0x05e7f8dc012ca1ca3fe0c143f92ce4b1a31837fef8dac790ab4ab8056cf1e2f6) | MAJORITY_AGREE |
| amb_8k|1 | [`0x8190bcf753ce1b9f…`](https://explorer-studio.genlayer.com/tx/0x8190bcf753ce1b9f820ec2551b7095c9f8cccd38bb5ab95b737f116de7907aea) | MAJORITY_DISAGREE |
| clear_100k|1 | [`0x75313543c01806ce…`](https://explorer-studio.genlayer.com/tx/0x75313543c01806ce156428a2f9af5615e84d47f7142c4edd5cf13375e0072cfe) | MAJORITY_AGREE |
| base|1 | [`0x1ab05ff124b6eefb…`](https://explorer-studio.genlayer.com/tx/0x1ab05ff124b6eefb3866c2588843176725f91659ce0b1afd5e82ff7acbe4a6f1) | MAJORITY_AGREE |
| clear_32k|2 | [`0xbf104bf69de0dde1…`](https://explorer-studio.genlayer.com/tx/0xbf104bf69de0dde16c53b6fd0b292e1046111992de21975e30180eedb99152c0) | MAJORITY_AGREE |
| clear_8k|2 | [`0x3ec5e042bd8a6619…`](https://explorer-studio.genlayer.com/tx/0x3ec5e042bd8a66199c149b91f5d8ecc067a05498b7dd8ce3d221da5cea66a55a) | MAJORITY_AGREE |
| amb_8k|2 | [`0xf22f444e1e4532e9…`](https://explorer-studio.genlayer.com/tx/0xf22f444e1e4532e9db6b0e8799069a5fbfb94ad162ef8ba9c003e11b984797cd) | MAJORITY_DISAGREE |
| base|2 | [`0xaee92fdf3986e4a3…`](https://explorer-studio.genlayer.com/tx/0xaee92fdf3986e4a3ecd6976321cd7ca088b47f060c95d904c64caed181b69282) | MAJORITY_AGREE |
| clear_100k|2 | [`0x98cc5f6d90719c2c…`](https://explorer-studio.genlayer.com/tx/0x98cc5f6d90719c2ceefa6dcd0209581f69e720de3f44c52404a22e45c3391b94) | MAJORITY_AGREE |
| clear_1k|2 | [`0x6699e9f29292f57a…`](https://explorer-studio.genlayer.com/tx/0x6699e9f29292f57ab1734e9ed2b88ba05020783465f19e32185558eb269219e2) | MAJORITY_AGREE |
| clear_32k|3 | [`0x008c0ac210c46713…`](https://explorer-studio.genlayer.com/tx/0x008c0ac210c46713bcc09b4f095c11b0c9b215ddf712cd33876588fe05ed2b2d) | MAJORITY_AGREE |
| clear_1k|3 | [`0xd652ef1c8d1b8c9d…`](https://explorer-studio.genlayer.com/tx/0xd652ef1c8d1b8c9d4c6d19001bbd97ce8250db4d481a04013844ba446f4981b1) | MAJORITY_AGREE |
| clear_8k|3 | [`0xd504801145ea910b…`](https://explorer-studio.genlayer.com/tx/0xd504801145ea910b55d1a5adfe44e60bdd8bb7d900095414104b94e59caef341) | MAJORITY_AGREE |
| amb_8k|3 | [`0xb861cae42b80a3ef…`](https://explorer-studio.genlayer.com/tx/0xb861cae42b80a3ef2d2fc34060ba770485439abbc7219cc7b78f44c23199cf14) | MAJORITY_DISAGREE |
| clear_100k|3 | [`0x2aaa8bd9a0bac06e…`](https://explorer-studio.genlayer.com/tx/0x2aaa8bd9a0bac06e4d79b220cacdba0139519230c7382357a76a8bba8b50b31b) | MAJORITY_AGREE |
| clear_32k|4 | [`0x6712bb22bc48db2f…`](https://explorer-studio.genlayer.com/tx/0x6712bb22bc48db2f34e269fa38b04768f499a350962774f8ba9ce4388e65ac31) | MAJORITY_AGREE |
| clear_1k|4 | [`0xaa2b6834e63d0239…`](https://explorer-studio.genlayer.com/tx/0xaa2b6834e63d0239d65a7c9330c2b52be85ab88fd7b2b1de9b5f7ec611649ca3) | MAJORITY_AGREE |
| clear_8k|4 | [`0x21e93b7d6b5f97ee…`](https://explorer-studio.genlayer.com/tx/0x21e93b7d6b5f97ee965a6f17261beae71e9f7f9ceb05a584a6d95087c1150d00) | MAJORITY_AGREE |
