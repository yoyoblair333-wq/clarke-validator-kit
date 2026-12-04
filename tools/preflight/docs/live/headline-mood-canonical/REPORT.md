# preflight report: headline-mood-canonical

**All 2 inputs reached agreement (1 ROTATES, 1 PASSES).**

Network: studionet. Contract source SHA-256 `486479d6fc6eb4a3…`. Deployed at [`0x3Ee5fd0e5d431007484C709d2AEE7276014919aF`](https://explorer-studio.genlayer.com/address/0x3Ee5fd0e5d431007484C709d2AEE7276014919aF) in transaction [`0xae2bdace…`](https://explorer-studio.genlayer.com/tx/0xae2bdacef01bcd317b9c2b1e47394b8c80a64ee785f0e73d62252ba52f45e534). 4 run(s) per input by default, 8 transactions in total, sent 2026-12-04T04:44:01Z to 2026-12-04T04:47:57Z (UTC).

## Summary

| Input | Method | Verdict | Agreed in round 1 | Accepted | Mean rounds | Idle seats | Distinct accepted outputs | Decided, median s | Fee, mean ×10¹² |
|---|---|---|---|---|---|---|---|---|---|
| mood: record harvest | `mood_canonical` | ✓ PASSES | 4/4 [51–100%] | 4/4 | 1.00 | 44% | 1 | 9.3 | 78.7 |
| mood: mixed earnings | `mood_canonical` | ↻ ROTATES | 1/4 [5–70%] | 4/4 | 2.00 | 28% | 2 | 27.0 | 157.3 |

Brackets are 95% Wilson intervals: with a few runs per input they are wide, so read a clean result as "no problem seen", not as proof. Idle seats are validator seats that had not voted when the round was decided.

![Outcome of every run, per input](chart.svg)

## Static findings

No risky pattern found by `preflight lint`.

## ✓ mood: record harvest: PASSES

**Agrees in round 1: 4 of 4 runs agreed in round 1.**

- Method `mood_canonical`, arguments `["Farmers celebrate record harvest as rains return after three dry years"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 4; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 9 agree, 0 disagree, 7 idle, 0 timeout (44% idle)
- Decided in a median 9.3 s (p90 12.4 s); finalized in a median 45.6 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 4× `"positive"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 3 | 0 | 1 | 0 |
| `deepseek-v4.1-flash-1017` | 1 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 2 | 0 | 1 | 0 |
| `glm-5.3` | 0 | 0 | 1 | 0 |
| `gpt-6.1-sol` | 0 | 0 | 3 | 0 |
| `gpt-oss-120b` | 1 | 0 | 0 | 0 |
| `kimi-k2.7-code` | 0 | 0 | 1 | 0 |
| `mistral-large-2512` | 2 | 0 | 0 | 0 |

Transactions: [`0xd97df6c6…`](https://explorer-studio.genlayer.com/tx/0xd97df6c69e3d699b4cd7e893c34b6620783ef78833ac5cca05a40ed5f481e96d), [`0x61c8fc5a…`](https://explorer-studio.genlayer.com/tx/0x61c8fc5a3b4cdc65cfa5c6c1fa3d66a521fc6ccdcce2345b0a22eb3cf6e65f79), [`0x683699b0…`](https://explorer-studio.genlayer.com/tx/0x683699b03466bb62ec53073a090358ec2996bc306eedc57f3d0b034e5d9a639e), [`0x4ed49033…`](https://explorer-studio.genlayer.com/tx/0x4ed49033ba456108e0a09286d2f951f2f6da539dab7fe38cd73872defcf5b8dd)

## ↻ mood: mixed earnings: ROTATES

**Agrees, but sometimes needs a new leader: 1 of 4 runs agreed in round 1, the rest needed a new leader (mean 2.00 rounds). Likely cause: an input that more than one label fits (some validators' models chose another). Accepted output changed between runs (2 different values).**

- Method `mood_canonical`, arguments `["Retailer beats sales forecast but warns of weaker holiday season"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 4; rounds used: mean 2.00, max 3
- Validator seats over all rounds: 10 agree, 13 disagree, 9 idle, 0 timeout (28% idle)
- Decided in a median 27.0 s (p90 53.9 s); finalized in a median 82.2 s; fee 157.3 ×10¹² base units on average (2.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 4× `"neutral"`
- 4× `"negative"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 1 | 2 | 0 | 0 |
| `gemini-3.5-flash-lite` | 1 | 4 | 4 | 0 |
| `gemma-4-31b-it` | 1 | 1 | 1 | 0 |
| `gpt-6.1-sol` | 1 | 1 | 3 | 0 |
| `gpt-oss-120b` | 0 | 1 | 0 | 0 |
| `grok-4.3` | 1 | 1 | 0 | 0 |
| `kimi-k2.7-code` | 2 | 2 | 0 | 0 |
| `mistral-large-2512` | 1 | 0 | 0 | 0 |
| `qwen3.8-27b` | 2 | 1 | 1 | 0 |

What to change:

1. The labels are already canonical, so the split is about meaning: different models read this input differently. Settle ties in the prompt (an order of preference between labels, or a rule for mixed cases) so every model lands on one answer, or accept that such inputs cost extra rounds.
2. These runs cost on average 2.0 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0xf59e1ff1…`](https://explorer-studio.genlayer.com/tx/0xf59e1ff100e469c73788e4f034f8c3984be2c27ac26d7b93b90a2007f1620054), [`0x64da0b96…`](https://explorer-studio.genlayer.com/tx/0x64da0b96d745787f16d9a679b6cdee7673427a757eba9a795972871b1a6720d4), [`0x3440bb0e…`](https://explorer-studio.genlayer.com/tx/0x3440bb0e2e39b10ac92807643d4a754fc2858e53b0d89615fcc23054b01aa7e7), [`0x32d0f90a…`](https://explorer-studio.genlayer.com/tx/0x32d0f90a38048f4b99c369f857c7af0f7c58b9b3cf31205c265c866c514c77a9)
