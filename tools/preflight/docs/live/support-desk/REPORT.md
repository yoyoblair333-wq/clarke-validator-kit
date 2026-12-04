# preflight report: support-desk

**2 of 8 inputs will likely stall or fail to agree (2 STALLS, 2 ROTATES, 4 PASSES).**

Network: studionet. Contract source SHA-256 `0650e56b9e357b28…`. Deployed at [`0x0D71e31D3E7c8Be92C2A6a6CdA8598854F553579`](https://explorer-studio.genlayer.com/address/0x0D71e31D3E7c8Be92C2A6a6CdA8598854F553579) in transaction [`0x9b0d0c71…`](https://explorer-studio.genlayer.com/tx/0x9b0d0c71c0201c10d1228ea3ef0d48acb4efcabad032128f71ac0242fd9f0b1b). 3 run(s) per input by default, 28 transactions in total, sent 2026-12-04T04:23:52Z to 2026-12-04T04:34:47Z (UTC).

## Summary

| Input | Method | Verdict | Agreed in round 1 | Accepted | Mean rounds | Idle seats | Distinct accepted outputs | Decided, median s | Fee, mean ×10¹² |
|---|---|---|---|---|---|---|---|---|---|
| triage: double charge | `triage` | ✓ PASSES | 3/3 [44–100%] | 3/3 | 1.00 | 42% | 1 | 11.1 | 78.7 |
| triage: login loop | `triage` | ↻ ROTATES | 2/3 [21–94%] | 3/3 | 1.33 | 25% | 1 | 18.2 | 104.9 |
| summary_exact: late parcel | `summary_exact` | ✕ STALLS | 0/3 [0–56%] | 0/3 | 4.00 | 42% | 0 | 46.0 | 318.2 |
| summary_exact: plan change | `summary_exact` | ✕ STALLS | 0/3 [0–56%] | 0/3 | 4.00 | 40% | 0 | 49.0 | 317.5 |
| summary_checked: late parcel | `summary_checked` | ✓ PASSES | 3/3 [44–100%] | 3/3 | 1.00 | 17% | 3 | 6.2 | 79.6 |
| summary_checked: plan change | `summary_checked` | ✓ PASSES | 3/3 [44–100%] | 3/3 | 1.00 | 33% | 3 | 6.6 | 79.4 |
| btc_exact | `btc_exact` | ↻ ROTATES | 3/6 [19–81%] | 6/6 | 1.50 | 25% | 6 | 6.8 | 118.0 |
| btc_tolerant | `btc_tolerant` | ✓ PASSES | 4/4 [51–100%] | 4/4 | 1.00 | 38% | 4 | 3.7 | 78.7 |

Brackets are 95% Wilson intervals: with a few runs per input they are wide, so read a clean result as "no problem seen", not as proof. Idle seats are validator seats that had not voted when the round was decided.

![Outcome of every run, per input](chart.svg)

## Static findings

| Line | Method | Principle | Rule | Severity | Finding |
|---|---|---|---|---|---|
| 117 | `summary_exact` | `strict_eq` | PF101 | high | strict_eq on free LLM text: validators will not agree |
| 137 | `btc_exact` | `strict_eq` | PF102 | medium | strict_eq on a raw web value: about 1 in 4 round-1 disagreements |

## ✓ triage: double charge: PASSES

**Agrees in round 1: 3 of 3 runs agreed in round 1.**

- Method `triage`, arguments `["Hello, my card was charged twice for order 55120 on 2 December. Please refund the second payment of $89.00."]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 3; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 7 agree, 0 disagree, 5 idle, 0 timeout (42% idle)
- Decided in a median 11.1 s (p90 15.4 s); finalized in a median 81.8 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 3× `"billing"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 1 | 0 | 1 | 0 |
| `deepseek-v4.1-flash-1017` | 0 | 0 | 2 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 0 | 0 |
| `gpt-6.1-sol` | 1 | 0 | 0 | 0 |
| `gpt-oss-120b` | 2 | 0 | 0 | 0 |
| `grok-4.3` | 0 | 0 | 1 | 0 |
| `kimi-k2.7-code` | 2 | 0 | 0 | 0 |
| `mistral-large-2512` | 0 | 0 | 1 | 0 |

Transactions: [`0x14255bda…`](https://explorer-studio.genlayer.com/tx/0x14255bda2e019e7253cbf0a17a7a0274affc810b3b0d07bd60031cb088aa6be0), [`0xb7297549…`](https://explorer-studio.genlayer.com/tx/0xb7297549c7c93d0f0c4e294ca7f0b0bc0c46895ae3784956d6df04601245c797), [`0x2daeeda3…`](https://explorer-studio.genlayer.com/tx/0x2daeeda3e9dd623d0887580e7ac424f8f7822cbead063d1b9ce0a21422371873)

## ↻ triage: login loop: ROTATES

**Agrees, but sometimes needs a new leader: 2 of 3 runs agreed in round 1, the rest needed a new leader (mean 1.33 rounds). Likely cause: an input that more than one label fits (some validators' models chose another).**

- Method `triage`, arguments `["After resetting my password the app sends me back to the sign-in screen every time. I have cleared the cache and trie…`
- Principles in this method: `strict_eq`
- Outcomes: accepted 3; rounds used: mean 1.33, max 2
- Validator seats over all rounds: 7 agree, 5 disagree, 4 idle, 0 timeout (25% idle)
- Decided in a median 18.2 s (p90 20.9 s); finalized in a median 73.2 s; fee 104.9 ×10¹² base units on average (1.3 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 4× `"technical"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 1 | 1 | 0 | 0 |
| `gemini-3.5-flash-lite` | 1 | 0 | 0 | 0 |
| `glm-5.3` | 2 | 0 | 0 | 0 |
| `gpt-6.1-sol` | 0 | 0 | 1 | 0 |
| `gpt-oss-120b` | 1 | 1 | 0 | 0 |
| `grok-4.3` | 0 | 0 | 1 | 0 |
| `mistral-large-2512` | 2 | 1 | 1 | 0 |
| `qwen3.8-27b` | 0 | 2 | 1 | 0 |

What to change:

1. The labels are already canonical, so the split is about meaning: different models read this input differently. Settle ties in the prompt (an order of preference between labels, or a rule for mixed cases) so every model lands on one answer, or accept that such inputs cost extra rounds.

Transactions: [`0xc0566f97…`](https://explorer-studio.genlayer.com/tx/0xc0566f974be7e07e5ee88382d1bbbb94a6a0ff1e59f46226e6e6e4c8e2a195f0), [`0x9f08359d…`](https://explorer-studio.genlayer.com/tx/0x9f08359dca26a96be98c20a2f24ef473527c7b1689ab7ac9ea9f38e6f241eade), [`0x6fe327a0…`](https://explorer-studio.genlayer.com/tx/0x6fe327a06fa56b81fe2961cc308e7363c58c1bd341a14313fa3de367f02f8fc8)

## ✕ summary_exact: late parcel: STALLS

**Likely to stall: 0 of 3 runs agreed in round 1, 3 ended UNDETERMINED after 4 rounds. Likely cause: strict_eq on free text. Switch to a canonicalised value or a code validator.**

- Method `summary_exact`, arguments `["I ordered a standing desk (order 55871) on 18 November and was promised delivery within 5 working days. Tracking has …`
- Principles in this method: `strict_eq`
- Outcomes: undetermined 3; rounds used: mean 4.00, max 4
- Validator seats over all rounds: 0 agree, 28 disagree, 20 idle, 0 timeout (42% idle)
- Decided in a median 46.0 s (p90 53.7 s); finalized in a median 102.1 s; fee 318.2 ×10¹² base units on average (4.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `"A customer ordered a standing desk (order 55871) on 18 November, promised delivery within 5 working days. Tracking has shown only \"label created\" for 12 day…`
- 1× `"Customer ordered a standing desk (order 55871) on 18 November with promised 5-working-day delivery. Tracking shows 'label created' for 12 days; chat is unansw…`
- 1× `"Customer ordered a standing desk (order 55871) on 18 November with promised delivery within 5 working days. Tracking has shown \"label created\" for 12 days, …`
- 1× `"Customer ordered a standing desk (order 55871) on 18 November for $349. Delivery is delayed, tracking shows \"label created\" for 12 days, and chat is unrespo…`
- 1× `"Standing desk order 55871, placed 18 November, was promised within five working days. Tracking has shown “label created” for 12 days, and chat goes unanswered…`
- 1× `"Customer ordered a standing desk (order 55871) on 18 November, promised delivery within 5 working days. Tracking has shown \"label created\" for 12 days and c…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 0 | 9 | 0 | 0 |
| `deepseek-v4.1-flash-1017` | 0 | 3 | 3 | 0 |
| `gemini-3.5-flash-lite` | 0 | 3 | 8 | 0 |
| `gemma-4-31b-it` | 0 | 5 | 0 | 0 |
| `gpt-6.1-sol` | 0 | 1 | 5 | 0 |
| `gpt-oss-120b` | 0 | 2 | 1 | 0 |
| `kimi-k2.7-code` | 0 | 3 | 0 | 0 |
| `minimax-m3` | 0 | 1 | 3 | 0 |
| `mistral-large-2512` | 0 | 1 | 0 | 0 |

What to change:

1. PF101: Return a canonical value instead (a label from a fixed list, a number, a hash of normalised text), or keep the text and judge it with gl.vm.run_nondet and a validator written in code (length, allowed words, facts present in the source). Evidence: research/equivalence-benchmark/README.md, section 3, row summarize/strict.
2. These runs cost on average 4.0 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0x6eb52bf5…`](https://explorer-studio.genlayer.com/tx/0x6eb52bf59aad275883d0a87b9707f4fd0bd6b57c5c321fe63b95412d41b24fd6), [`0xd4ed0ee2…`](https://explorer-studio.genlayer.com/tx/0xd4ed0ee21a4a242ad908043d8ca9daf6d09e569f6c405122c1044c785d548e01), [`0x638080d4…`](https://explorer-studio.genlayer.com/tx/0x638080d426b904b2c7de3734548444921d3b69defc7cbbead28f888dea0d52d3)

## ✕ summary_exact: plan change: STALLS

**Likely to stall: 0 of 3 runs agreed in round 1, 3 ended UNDETERMINED after 4 rounds. Likely cause: strict_eq on free text. Switch to a canonicalised value or a code validator.**

- Method `summary_exact`, arguments `["We are a team of 14 on the Starter plan. We want to move to the Business plan from January, keep our 3 shared workspa…`
- Principles in this method: `strict_eq`
- Outcomes: undetermined 3; rounds used: mean 4.00, max 4
- Validator seats over all rounds: 0 agree, 29 disagree, 19 idle, 0 timeout (40% idle)
- Decided in a median 49.0 s (p90 69.2 s); finalized in a median 79.2 s; fee 317.5 ×10¹² base units on average (4.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `"A 14-person team on the Starter plan wants to switch to Business in January, retain its three shared workspaces, and confirm whether the 20% annual discount a…`
- 1× `"A team of 14 on the Starter plan wants to switch to Business from January, retain its 3 shared workspaces, and confirm whether the 20% annual discount applies…`
- 1× `"Team of 14 on Starter wants to move to Business in January, keep 3 shared workspaces, and asks if the 20% annual discount still applies when switching mid-con…`
- 1× `"A 14-person team on the Starter plan wants to upgrade to Business in January, retain its 3 shared workspaces, and confirm whether the 20% annual discount appl…`
- 1× `"A 14-person team on the Starter plan wants to upgrade to Business from January, retain its three shared workspaces, and confirm whether the 20% annual discoun…`
- 1× `"A 14-person team on Starter plan seeks to upgrade to Business from January while retaining 3 shared workspaces, inquiring if 20% annual discount applies for m…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 0 | 4 | 3 | 0 |
| `deepseek-v4.1-flash-1017` | 0 | 3 | 2 | 0 |
| `gemini-3.5-flash-lite` | 0 | 3 | 6 | 0 |
| `gemma-4-31b-it` | 0 | 4 | 0 | 0 |
| `gpt-6.1-sol` | 0 | 2 | 5 | 0 |
| `gpt-oss-120b` | 0 | 4 | 1 | 0 |
| `grok-4.3` | 0 | 0 | 1 | 0 |
| `mistral-large-2512` | 0 | 5 | 0 | 0 |
| `qwen3.8-27b` | 0 | 4 | 1 | 0 |

What to change:

1. PF101: Return a canonical value instead (a label from a fixed list, a number, a hash of normalised text), or keep the text and judge it with gl.vm.run_nondet and a validator written in code (length, allowed words, facts present in the source). Evidence: research/equivalence-benchmark/README.md, section 3, row summarize/strict.
2. These runs cost on average 4.0 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0x8ec2cb1b…`](https://explorer-studio.genlayer.com/tx/0x8ec2cb1b3ee266c683d70dfcd81bb78795bd2557b995d0dfda62850ff02e24fa), [`0x3a741fdb…`](https://explorer-studio.genlayer.com/tx/0x3a741fdb8b47d87bdb2b82a9c41d2f5a5d3aae6c9fd14bf47a9d72ef589de5cf), [`0x2bbdf1d5…`](https://explorer-studio.genlayer.com/tx/0x2bbdf1d50dfdace2edef96ee62ac05c5b67aa9b620599eddb775b0866388d6fc)

## ✓ summary_checked: late parcel: PASSES

**Agrees in round 1: 3 of 3 runs agreed in round 1.**

- Method `summary_checked`, arguments `["I ordered a standing desk (order 55871) on 18 November and was promised delivery within 5 working days. Tracking has …`
- Principles in this method: `run_nondet`
- Outcomes: accepted 3; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 10 agree, 0 disagree, 2 idle, 0 timeout (17% idle)
- Decided in a median 6.2 s (p90 7.5 s); finalized in a median 47.8 s; fee 79.6 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 1× `"Customer ordered a standing desk (order 55871) on 18 November with promised 5-day delivery. Tracking shows 'label created' for 12 days, chat support unrespons…`
- 1× `"Customer ordered standing desk (order 55871) on 18 November with promised delivery within 5 working days. Tracking has shown 'label created' for 12 days; chat…`
- 1× `"Customer ordered a standing desk (order 55871) on 18 November with promised 5-working-day delivery. Tracking has shown 'label created' for 12 days and chat su…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 2 | 0 | 1 | 0 |
| `gemini-3.5-flash-lite` | 3 | 0 | 0 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 0 | 0 |
| `glm-5.3` | 0 | 0 | 1 | 0 |
| `gpt-6.1-sol` | 4 | 0 | 0 | 0 |

Transactions: [`0xca079d49…`](https://explorer-studio.genlayer.com/tx/0xca079d49ffed77c56f9d62d200bd7cbe61fcabcd58cf04afbcb8d4ccb54bddae), [`0xd6917005…`](https://explorer-studio.genlayer.com/tx/0xd69170059887032146503958a11bb2d59f52d6cd22a9f5744f299d611a9a2bdb), [`0xc19c583f…`](https://explorer-studio.genlayer.com/tx/0xc19c583f6c6f0fa4912e19808eaea151bbc0f4df1a0962d98f98dc1eeba2d5c0)

## ✓ summary_checked: plan change: PASSES

**Agrees in round 1: 3 of 3 runs agreed in round 1.**

- Method `summary_checked`, arguments `["We are a team of 14 on the Starter plan. We want to move to the Business plan from January, keep our 3 shared workspa…`
- Principles in this method: `run_nondet`
- Outcomes: accepted 3; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 8 agree, 0 disagree, 4 idle, 0 timeout (33% idle)
- Decided in a median 6.6 s (p90 10.2 s); finalized in a median 46.0 s; fee 79.4 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 1× `"A 14-member team on the Starter plan wants to upgrade to the Business plan in January, keep their three shared workspaces, and check if the 20% annual discoun…`
- 1× `"A 14-person team on the Starter plan wants to switch to Business from January, retain its three shared workspaces, and confirm whether the 20% annual discount…`
- 1× `"A 14-person team on Starter wants to switch to Business in January, keep three shared workspaces, and confirm whether the 20% annual discount applies to a mid…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 1 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 1 | 0 | 0 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 0 | 0 |
| `glm-5.3` | 1 | 0 | 0 | 0 |
| `gpt-6.1-sol` | 3 | 0 | 2 | 0 |
| `gpt-oss-120b` | 1 | 0 | 0 | 0 |
| `minimax-m3` | 0 | 0 | 1 | 0 |
| `qwen3.8-27b` | 0 | 0 | 1 | 0 |

Transactions: [`0x5d6e1357…`](https://explorer-studio.genlayer.com/tx/0x5d6e1357eaa7d1277f278982545b351f415639afbd0fd83ab00861455ac334b1), [`0xe07f3207…`](https://explorer-studio.genlayer.com/tx/0xe07f3207447716a27feb1914417924c6f13751d9372867976af61f072fe06446), [`0x22fd7db6…`](https://explorer-studio.genlayer.com/tx/0x22fd7db61623950f6eb0f19fde6184b11b28682a502c52e5d43e524d0e6076db)

## ↻ btc_exact: ROTATES

**Agrees, but sometimes needs a new leader: 3 of 6 runs agreed in round 1, the rest needed a new leader (mean 1.50 rounds). Likely cause: strict_eq on a raw number that moves between reads. Accepted output changed between runs (6 different values).**

- Method `btc_exact`, arguments `[]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 6; rounds used: mean 1.50, max 2
- Validator seats over all rounds: 19 agree, 8 disagree, 9 idle, 0 timeout (25% idle)
- Decided in a median 6.8 s (p90 13.7 s); finalized in a median 40.0 s; fee 118.0 ×10¹² base units on average (1.5 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 1× `5193019`
- 1× `5194989`
- 1× `5203294`
- 1× `5191444`
- 1× `5189147`
- 1× `5186188`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 7 | 2 | 3 | 0 |
| `deepseek-v4.1-flash-1017` | 1 | 1 | 0 | 0 |
| `gemini-3.5-flash-lite` | 3 | 1 | 3 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 0 | 0 |
| `glm-5.3` | 1 | 1 | 0 | 0 |
| `gpt-6.1-sol` | 0 | 1 | 2 | 0 |
| `grok-4.3` | 2 | 0 | 0 | 0 |
| `kimi-k2.7-code` | 2 | 1 | 0 | 0 |
| `minimax-m3` | 1 | 1 | 0 | 0 |
| `qwen3.8-27b` | 1 | 0 | 1 | 0 |

What to change:

1. PF102: Coarsen the value before comparing (round to the precision you need), or use gl.vm.run_nondet with a validator that re-reads the value and accepts a tolerance, e.g. abs(leader - mine) * 10000 <= mine * 50 for 0.5%. Evidence: research/equivalence-benchmark/README.md, section 3, row price/strict; section 4, point 1.
2. The largest gap between two numbers honest nodes produced for the same transaction was 0.0442%. A tolerance of 9 basis points (twice that gap) would have accepted every pair seen here; leave more room for a faster-moving source (the benchmark's 50 basis points agreed 24 of 24). Evidence: research/equivalence-benchmark/README.md, section 3, rows price/strict_canonical and price/custom.

Transactions: [`0x007841e8…`](https://explorer-studio.genlayer.com/tx/0x007841e82ebac3ee3ef863fedd354921ed174c772a95de324581e2e29d5e9ca8), [`0xa6b25bd4…`](https://explorer-studio.genlayer.com/tx/0xa6b25bd49bdd1cd4b6740135ec471a8325e58f938ade233c16d6333c14728a0a), [`0x01e40262…`](https://explorer-studio.genlayer.com/tx/0x01e40262c1940560276386feb5c5b64c9d7a1f67a7b70e01bbcc31f65b9b536e), [`0x91098af4…`](https://explorer-studio.genlayer.com/tx/0x91098af4a9d42400be9cda257bf3b8ac3f29de61214e95a4e88df215b60253fe), [`0xd26c771c…`](https://explorer-studio.genlayer.com/tx/0xd26c771c1e206f345609d6a0838de273d776091bb55c5c5102e43ff1cc67535a), [`0x88362521…`](https://explorer-studio.genlayer.com/tx/0x88362521ddc57b7a2b439a0a3055a41c958ec5c28a4fbf8a424775b99bae19c2)

## ✓ btc_tolerant: PASSES

**Agrees in round 1: 4 of 4 runs agreed in round 1. Accepted output changed between runs (4 different values).**

- Method `btc_tolerant`, arguments `[]`
- Principles in this method: `run_nondet`
- Outcomes: accepted 4; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 10 agree, 0 disagree, 6 idle, 0 timeout (38% idle)
- Decided in a median 3.7 s (p90 4.3 s); finalized in a median 40.8 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 1× `5194989`
- 1× `5203294`
- 1× `5189147`
- 1× `5184380`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 1 | 0 | 2 | 0 |
| `deepseek-v4.1-flash-1017` | 1 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 2 | 0 | 0 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 0 | 0 |
| `glm-5.3` | 0 | 0 | 1 | 0 |
| `gpt-6.1-sol` | 2 | 0 | 1 | 0 |
| `gpt-oss-120b` | 0 | 0 | 1 | 0 |
| `kimi-k2.7-code` | 1 | 0 | 0 | 0 |
| `minimax-m3` | 1 | 0 | 1 | 0 |
| `qwen3.8-27b` | 1 | 0 | 0 | 0 |

Transactions: [`0x176f4fdb…`](https://explorer-studio.genlayer.com/tx/0x176f4fdba5e2a0d8eaef08a3e52b7bd9972af97f835c62c1f5bd7aae7699345d), [`0xaeb4120e…`](https://explorer-studio.genlayer.com/tx/0xaeb4120e34e4f94be22ad50255d8fa2a60464759c9c8affe00fa31b3d1d7d94d), [`0xb5b3cf63…`](https://explorer-studio.genlayer.com/tx/0xb5b3cf63218a0b1466eb23946f67e5d6e6ee8f99b78c8bf8880e66e30bb3dcff), [`0x305afb0c…`](https://explorer-studio.genlayer.com/tx/0x305afb0cb74877109cc971226697b1ae6b9a46698583fb2177abf615eaec450d)
