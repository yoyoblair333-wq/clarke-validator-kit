# preflight report: headline-mood

**2 of 2 inputs will likely stall or fail to agree (2 UNRELIABLE).**

Network: studionet. Contract source SHA-256 `0a83ee79c8e3d3dd…`. Deployed at [`0x6870C40bB2E7AB94e04b1494456d5efeD9c6281a`](https://explorer-studio.genlayer.com/address/0x6870C40bB2E7AB94e04b1494456d5efeD9c6281a) in transaction [`0xfab7b7a7…`](https://explorer-studio.genlayer.com/tx/0xfab7b7a7d3278d84e1ba64c9e51ff28f7f4214904492542f9623c0063d5d52b1). 4 run(s) per input by default, 8 transactions in total, sent 2026-12-04T04:37:45Z to 2026-12-04T04:41:26Z (UTC).

## Summary

| Input | Method | Verdict | Agreed in round 1 | Accepted | Mean rounds | Idle seats | Distinct accepted outputs | Decided, median s | Fee, mean ×10¹² |
|---|---|---|---|---|---|---|---|---|---|
| mood: record harvest | `mood` | ✕ UNRELIABLE | 1/4 [5–70%] | 3/4 | 2.25 | 17% | 1 | 16.3 | 177.2 |
| mood: mixed earnings | `mood` | ✕ UNRELIABLE | 1/4 [5–70%] | 3/4 | 2.50 | 18% | 1 | 32.6 | 197.3 |

Brackets are 95% Wilson intervals: with a few runs per input they are wide, so read a clean result as "no problem seen", not as proof. Idle seats are validator seats that had not voted when the round was decided.

![Outcome of every run, per input](chart.svg)

## Static findings

| Line | Method | Principle | Rule | Severity | Finding |
|---|---|---|---|---|---|
| 26 | `mood` | `strict_eq` | PF110 | medium | strict_eq on a short LLM answer that is not normalised |

## ✕ mood: record harvest: UNRELIABLE

**Sometimes fails to reach agreement: 1 of 4 runs agreed in round 1, 1 ended UNDETERMINED after 4 rounds. Likely cause: outputs that differ only in case, spacing or punctuation.**

- Method `mood`, arguments `["Farmers celebrate record harvest as rains return after three dry years"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 3, undetermined 1; rounds used: mean 2.25, max 4
- Validator seats over all rounds: 9 agree, 21 disagree, 6 idle, 0 timeout (17% idle)
- Decided in a median 16.3 s (p90 28.7 s); finalized in a median 58.9 s; fee 177.2 ×10¹² base units on average (2.3 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 5× `"Positive"`
- 3× `"positive"`
- 1× `"本站仅限主流 Coding 客户端/CLI 使用，支持：Codex、Claude Code、OpenCode、Magpie、DeepSeek Harness、ZCode、Pi、Oh My Pi。当前客户端不支持。"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 0 | 2 | 0 | 0 |
| `gemini-3.5-flash-lite` | 3 | 2 | 2 | 0 |
| `glm-5.3` | 1 | 1 | 0 | 0 |
| `gpt-6.1-sol` | 3 | 9 | 3 | 0 |
| `gpt-oss-120b` | 1 | 3 | 0 | 0 |
| `grok-4.3` | 0 | 2 | 0 | 0 |
| `kimi-k2.7-code` | 0 | 0 | 1 | 0 |
| `mistral-large-2512` | 1 | 1 | 0 | 0 |
| `qwen3.8-27b` | 0 | 1 | 0 | 0 |

What to change:

1. PF110: Map the reply onto a fixed list before strict_eq compares it: lowercase it, strip punctuation and pick the allowed word it contains (return 'unknown' if none). Without that, 'Positive' and 'positive.' are different answers. The benchmark's label task did this and agreed 24 of 24.
2. 5 of 15 differing outputs were identical after lowercasing and removing punctuation: normalise the value inside the function before strict_eq compares it.
3. These runs cost on average 2.3 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0x332c011a…`](https://explorer-studio.genlayer.com/tx/0x332c011ad919b0098204c325d132974329ae55afb57afb8fc543d0cc067edc94), [`0x7dff92ea…`](https://explorer-studio.genlayer.com/tx/0x7dff92eac2fe2c89cb277b33282eeec61ab0a7c6da238f165af24cdbecf22df5), [`0x4804aa29…`](https://explorer-studio.genlayer.com/tx/0x4804aa29123c1ed96c2ae1bfff7a7dec4db7846cb657f4a3b0533fa8a789ff95), [`0xc9335309…`](https://explorer-studio.genlayer.com/tx/0xc93353092807edf23be8a722da95ce4c09e8ebb7fe96f33f64a9496dbca95a67)

## ✕ mood: mixed earnings: UNRELIABLE

**Sometimes fails to reach agreement: 1 of 4 runs agreed in round 1, 1 ended UNDETERMINED after 4 rounds. Likely cause: outputs that differ only in case, spacing or punctuation.**

- Method `mood`, arguments `["Retailer beats sales forecast but warns of weaker holiday season"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 3, undetermined 1; rounds used: mean 2.50, max 4
- Validator seats over all rounds: 9 agree, 24 disagree, 7 idle, 0 timeout (18% idle)
- Decided in a median 32.6 s (p90 44.0 s); finalized in a median 66.2 s; fee 197.3 ×10¹² base units on average (2.5 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 4× `"Neutral"`
- 3× `"neutral"`
- 1× `"Negative"`
- 1× `"negative\n\nThe headline juxtaposes two facts connected by the contrastive conjunction “but.” The first clause (“beats sales forecast”) carries positive senti…`
- 1× `"negative"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 3 | 5 | 0 | 0 |
| `deepseek-v4.1-flash-1017` | 1 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 2 | 2 | 0 | 0 |
| `glm-5.3` | 0 | 3 | 1 | 0 |
| `gpt-6.1-sol` | 0 | 6 | 1 | 0 |
| `gpt-oss-120b` | 2 | 3 | 0 | 0 |
| `grok-4.3` | 0 | 2 | 3 | 0 |
| `minimax-m3` | 0 | 1 | 0 | 0 |
| `qwen3.8-27b` | 1 | 2 | 2 | 0 |

What to change:

1. PF110: Map the reply onto a fixed list before strict_eq compares it: lowercase it, strip punctuation and pick the allowed word it contains (return 'unknown' if none). Without that, 'Positive' and 'positive.' are different answers. The benchmark's label task did this and agreed 24 of 24.
2. 4 of 18 differing outputs were identical after lowercasing and removing punctuation: normalise the value inside the function before strict_eq compares it.
3. These runs cost on average 2.5 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0xe835517b…`](https://explorer-studio.genlayer.com/tx/0xe835517b943e04a4a0fbdb9be4aa28e8383635dc02aa9d17ddc682ac3f97fc08), [`0x45a81178…`](https://explorer-studio.genlayer.com/tx/0x45a8117892e713e602dd9328149a8961b46aabd6dced2087e1f21b5a998e2b43), [`0x2963079d…`](https://explorer-studio.genlayer.com/tx/0x2963079d60fab47193fce2b280c0140665a635727c7f4f1bbcfecce7c0dec569), [`0x0be70618…`](https://explorer-studio.genlayer.com/tx/0x0be706185e49b98a0453481ffcaf9744ff74bfbac8ca0e3bd4cc0730abed6d4a)
