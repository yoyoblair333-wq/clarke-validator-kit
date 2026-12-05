# Difficulty-aware finality: one page

**Question.** GenLayer validators share one item-difficulty factor: when an item is hard, almost every model gets it wrong together. So more validators and more appeals cannot push wrong finals toward zero. Can a contract instead *detect* hard items **before finality**, finalize the easy ones fast with a guaranteed error rate, and send the rest to UNKNOWN, a longer window or escalation?

**What was built.** A GenVM contract, [`contracts/difficulty_finality.py`](contracts/difficulty_finality.py), deployed on studionet. It does two things:

- **Score.** It scores each accepted verdict from receipt signals: vote split, agreement of independent re-runs, UNKNOWN/INVALID proposals, and earlier rejected rounds.
- **Calibrate and decide.** It calibrates its own threshold on a hash-pinned set of gold-labelled canaries, with an exact big-integer binomial test (Learn-then-Test). If canaries and live traffic are exchangeable, then with 90% confidence fewer than α of the verdicts it finalizes fast are wrong.

The contract matched the offline code on all 891 decisions (12 transactions).

**What the data say** (340 accepted, gold-labelled studionet verdicts; 7 pre-registered tests; 4 failed):

| Finding | Number |
|---|---|
| A 5% fast path could not be certified: too few calibration rounds in the safest bucket | 15 rounds held; at least 45 error-free rounds needed |
| Correlated rounds of one item inflate the evidence | 11.6% wrong at a 10% target (500 grouped splits) |
| Task shift breaks the guarantee | **20.2%** wrong (17/84) at a 5% target |
| The cause: wrong verdicts that look safe on **every** signal (unanimous, re-runs agree) | **14 of 68 (21%)** |
| Inside the time split, the score does rank risk | AUROC 0.96 vs 0.52 for the vote split alone |
| Per-contract calibration fails safe under shift | 0 fast-path errors (nothing finalized) vs 17 pooled |

**What this means for GenLayer.**

1. **Unanimity is not a safety signal for hard items.** Re-running does not help either: the same difficulty that makes validators agree on a wrong answer makes re-runs agree on it.
2. **A certified fast path is possible, but expensive.** Each contract or task type needs its own canaries: at least 45 independent items for 5% (77 if one is wrong), counted per item, not per round. Pooling canaries across contracts is what failed.
3. **Getting below the shared-difficulty floor needs a signal that is not agreement.** Candidates are evidence coverage, perturbation probes, or human review. The contract's guarantee holds for any score, so it can carry whichever signal comes next.

**Not claimed.** Any certified gain on today's data, validity under clustering or task shift, Bradbury/Clarke/mainnet behaviour, or any cost effect. Every number is in [`data/summary.json`](data/summary.json), re-derived independently by [`verify.py`](verify.py) (54/54). Author: Blair White (3books / ForeignRiches Capital, Clarke validator operator). Telegram @yoyofx333.
