# preflight report: support-desk

**The one input tried reached agreement (1 PASSES).**

Network: studionet. Contract source SHA-256 `0650e56b9e357b28…`. Deployed at [`0xfBCFd07a8613a14555293e278B887dC9852a40BB`](https://explorer-studio.genlayer.com/address/0xfBCFd07a8613a14555293e278B887dC9852a40BB) in transaction [`0x6a05ed02…`](https://explorer-studio.genlayer.com/tx/0x6a05ed027a63b9b2ece3df02b947206f919e964078e91e6c9f7c4454464c58d2). 1 run(s) per input by default, 1 transactions in total, sent 2026-12-04T04:50:53Z to 2026-12-04T04:50:53Z (UTC).

## Summary

| Input | Method | Verdict | Agreed in round 1 | Accepted | Mean rounds | Idle seats | Distinct accepted outputs | Decided, median s | Fee, mean ×10¹² |
|---|---|---|---|---|---|---|---|---|---|
| triage: double charge | `triage` | ✓ PASSES | 1/1 [21–100%] | 1/1 | 1.00 | 50% | 1 | 13.9 | 78.7 |

Brackets are 95% Wilson intervals: with a few runs per input they are wide, so read a clean result as "no problem seen", not as proof. Idle seats are validator seats that had not voted when the round was decided.

![Outcome of every run, per input](chart.svg)

## Static findings

| Line | Method | Principle | Rule | Severity | Finding |
|---|---|---|---|---|---|
| 117 | `summary_exact` | `strict_eq` | PF101 | high | strict_eq on free LLM text: validators will not agree |
| 137 | `btc_exact` | `strict_eq` | PF102 | medium | strict_eq on a raw web value: about 1 in 4 round-1 disagreements |

## ✓ triage: double charge: PASSES

**Agrees in round 1: 1 of 1 runs agreed in round 1.**

- Method `triage`, arguments `["Hello, my card was charged twice for order 55120 on 2 December. Please refund the second payment of $89.00."]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 1; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 2 agree, 0 disagree, 2 idle, 0 timeout (50% idle)
- Decided in a median 13.9 s (p90 13.9 s); finalized in a median 45.0 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 1× `"billing"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `glm-5.3` | 0 | 0 | 1 | 0 |
| `gpt-6.1-sol` | 2 | 0 | 0 | 0 |
| `mistral-large-2512` | 0 | 0 | 1 | 0 |

Transactions: [`0x1258d01e…`](https://explorer-studio.genlayer.com/tx/0x1258d01e95176650e64b7d614f19d402b1989d518b56b2c2b4eee0dc0395ea50)
