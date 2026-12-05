# Decorrelated consensus: one page

**Prepared by** Blair White (3books / ForeignRiches Capital, Clarke validator operator), 5 December 2026. Full study: [README.md](README.md). Every figure is in [`data/summary.json`](data/summary.json) and is re-derived independently by [`verify.py`](verify.py) (31 of 31 checks agree).

## The issue

Optimistic Democracy's security assumes independent judges. On studionet, validators' errors are strongly correlated: when an item is hard, most models fail on it together. Pair correlation measured here is 0.45 on legal yes/no items and 0.65 across all 380 gold-labelled rounds. At the second level, P(wrong final) is 27.3% with no appeal and still 20.0% after 12 N+2 appeals. **No number of appeals reaches 1%.** A unanimous 5-0 verdict is still wrong about 21% of the time, where independence math says under 1%.

## What was built

1. **A correlation ledger** in contract state. It needs gold labels only for blind canaries. Pairwise disagreement counts from ordinary votes, plus canary error rates, give each validator pair's error correlation, in integer arithmetic.
2. **A committee draw** (local pivotal method, SHA-256 randomness) that keeps every validator's stake-derived seat probability *exactly* and seats correlated validators together less often.
3. **A sizing function** that returns the number of appeals needed to reach a target, or "unreachable". It also returns the chance that an appeal overturns a wrong result (an input for bonds) and the probability that a verdict is wrong given its vote split.

The contract was deployed on studionet. All 20 outputs matched the offline computation byte for byte (22 transactions).

## What the evidence shows

| Question | Answer |
|---|---|
| Does decorrelated selection reduce honest errors on real receipts? | **No.** −0.2% and −0.1%, with confidence intervals spanning zero. Correlation on studionet comes from one shared difficulty factor, and the pair-level structure did not replicate out of sample. |
| Does it hurt? | No: +0.8% (within noise) when errors are independent. |
| Is stake fairness preserved? | Yes, exactly by construction. Tested on Bradbury's stake table: χ² p = 0.82 linear, 0.70 √stake. |
| Does it resist clones and sybils? | In simulation, yes. 5 cloned validators capture a 5-seat committee 0.36% of the time instead of 3.77%. Grinding 100 seeds succeeds 30% of the time instead of 98%. With only 300 receipts of history the effect roughly halves. |
| Is the gold-free estimator accurate per pair? | Not yet. Spearman 0.20 against the gold estimate on 186 pairs, although the pooled level is within 0.05. |

## Recommendations (in order of evidence strength)

1. **State the correlation assumption in the security documentation.** Report P(wrong final) with appeals at the measured correlation, not at independence. The sizing function does this on chain.
2. **Do not price appeal bonds or finality on independence.** At the measured correlation an appeal overturns a still-wrong result about 13% of the time, not about 90%. Treat split votes as a risk signal: a 3-2 verdict is wrong with probability 0.47.
3. **Pilot the ledger with blind canaries on a testnet**, to learn whether pair correlations are stable enough to act on with more data.
4. **Consider the stake-exact repulsive draw as a defence against cloned or copying validators** rather than as a fix for honest correlation. It costs nothing in fairness and nothing when errors are independent.

## What it does not show

The work covers studionet only, with 20 validators and small held-out samples (24 to 32 items). The clone result is simulated. Nothing here was tested on Bradbury, Clarke or mainnet. No gas advantage was measured.
