# Does it pay to check? Commit order, dissent and the verifier's dilemma on GenLayer

**On two deployments of chain 4221, validators who disagree with a leader's result commit later in the round than validators who agree, the fee rules pay nothing to a dissenter who ends up in the minority, and one validator that agreed with everything for 13 epochs was never penalized for it. Checking takes longer, pays the same when it finds nothing, and costs the round's fee when it finds something the majority missed.**

Date: December 3, 2026. Data: chain 4221 via `rpc.testnet-chain.genlayer.com`. Scope: Bradbury (4,975 complete rounds) and the retired third deployment (22,556 complete rounds), a test network that ran with different parameters and largely the same operators.

## TL;DR

| | Bradbury | Retired deployment |
|---|---|---|
| Complete rounds / validator seats | 4,975 / 24,957 | 22,556 / 127,757 |
| Disagree votes, share of seats | 262 (1.0%) | 4,881 (3.8%) |
| Contested rounds (at least one agree and one disagree) | 102 | 896 |
| Mean commit position, dissenters (0 = first, 1 = last) | 0.587 | 0.606 |
| Mean commit position, agreers in the same rounds | 0.462 | 0.471 |
| Permutation p (labels shuffled within round) | 0.0005 | 0.0002 |
| Validators slower when dissenting than when agreeing | 17 of 25 | 44 of 49 |
| Sign test, two-sided | p = 0.11 | p = 7.6 × 10⁻⁹ |
| Lone dissenter committed last (chance is about 20%) | 22 of 54 (41%) | 175 of 484 (36%) |
| Median delay from proposal to commit, dissent vs agree | 8 s vs 7 s (mean 13.4 vs 10.7) | not measured |
| Same, in rounds where everyone agreed | 4 s (mean 5.2) | not measured |

1. **Dissent arrives late.** In contested rounds a dissenting vote sits about 0.13 further toward the end of the commit order than an agreeing vote, on both networks. A lone dissenter is the last to commit about twice as often as chance. In seconds the gap is small (about one second at the median on Bradbury); the larger delay is shared by everyone voting on a contested transaction.
2. **The effect is within validators, not only between them.** On the retired deployment 44 of 49 validators commit later in the rounds where they dissent than in the contested rounds where they agree. The same validator is slower when it objects.
3. **A dissenter in the minority is paid nothing.** In Bradbury's 50 single-round transactions where some validators disagreed and the majority agreed, all 65 disagree votes received no fee and had their share burned; all 180 agree votes were paid.
4. **Agreeing with everything went unpunished.** One validator on the retired deployment cast 806 votes and agreed 806 times. In the 37 rounds where most of its committee disagreed, it agreed 37 times. The other 48 validators with 15 or more such seats agreed in 5.8% of their votes. It was slashed four times for idleness and never for its votes.
5. **So the incentive points away from checking.** A validator that always agrees is never late, is paid in every round the majority accepts, and loses its fee only in the rare rounds a majority rejects. On Bradbury that is 37 of 4,975 rounds.

## The method, and where it comes from

Two published lines of work measure whether participants in a consensus protocol do the work the protocol assumes.

- **The verifier's dilemma.** Luu, Teutsch, Kulkarni and Saxena, "Demystifying Incentives in the Consensus Computer" (CCS 2015), show that when verifying a block is costly and unverified acceptance is paid the same, a rational miner skips verification. Their evidence includes the July 2015 Bitcoin fork, in which pools mining on headers they had not validated extended an invalid chain. The measurable signature is acceptance that arrives too fast or too uniformly to reflect checking.
- **Timing as strategy.** Schwarz-Schilling, Saleh, Thiery, Pan, Shah and Monnot, "Time is Money: Strategic Timing Games in Proof-of-Stake Protocols" (AFT 2023), use the arrival time of Ethereum blocks and attestations within a slot to infer what proposers and attesters are doing. Timing inside a consensus step is treated as behavioural data.

The method I take from them: (1) use when a participant acts within a round as a proxy for how much work preceded the act; (2) compare the same participant across situations, so differences in hardware and location cancel; (3) look for a participant whose behaviour is consistent with never checking, and see what the protocol did about it.

## The same measurement on GenLayer

**Rounds.** For each transaction I take the validator commits and reveals between activation and the `AllCommitted` event and keep rounds in which every seat revealed. A seat has a commit block and a revealed vote.

**Votes.** The reveal carries a code. I use the meaning in the node API docs (`gen_getTransactionReceipt`): 1 finished with return, 2 finished with error, 3 timeout, 4 non-deterministic disagree. Codes 1 and 2 are both *agree* (the validator reproduced the leader's result); 4 is *dissent*. The chain supports this reading: rounds are all-1 or all-2 and never a mix of the two, and it is code 4 that is burned when the majority agrees. Note that `voteTypeNumberToName` in genlayer-js labels 2 as DISAGREE and 4 as DETERMINISTIC_VIOLATION, which does not match.

**Commit position.** Within a round, seats are ranked by the order of their commit events on chain (block, then position in the block) and scaled to 0 (first) through 1 (last). That is inclusion order, which can differ slightly from the order in which commits were sent. Position, unlike seconds, is comparable across networks with different block times.

**Test.** The observed gap between mean dissent position and mean agree position is compared with 4,000 shuffles of the agree/dissent labels inside each round, which holds each round's size and vote mix fixed.

### Dissent arrives late

| Contested rounds | Bradbury | Retired |
|---|---|---|
| Dissent votes / agree votes | 176 / 330 | 1,680 / 2,319 |
| Mean position, dissent | 0.587 | 0.606 |
| Mean position, agree | 0.462 | 0.471 |
| Gap | 0.124 | 0.135 |
| Permutation p | 0.0005 | 0.0002 |

When exactly one validator dissents, it is the last to commit in 22 of 54 Bradbury rounds and 175 of 484 retired-network rounds, and the first in 7 and 45. Committees are almost all five seats, so chance is about one in five for either end.

**In seconds (Bradbury).** Using block timestamps for the proposal and each commit (501 of the 506 agree and dissent seats in contested rounds; five lacked a timestamp):

| Delay from proposal to commit | Seats | Median | 75th pct | 90th pct | Mean |
|---|---|---|---|---|---|
| Dissent votes, contested rounds | 175 | 8 s | 13 s | 27 s | 13.4 s |
| Agree votes, contested rounds | 326 | 7 s | 12 s | 25 s | 10.7 s |
| Agree votes, unanimous-agree rounds | 23,037 | 4 s | 6 s | 9 s | 5.2 s |

Two things are visible. First, most of the delay belongs to the transaction: everyone is slower on a contested transaction, including the validators who end up agreeing (7 s against 4 s). Second, dissent adds a smaller amount on top: about one second at the median and 2.7 seconds at the mean. Within a round, the dissenters' mean delay exceeded the agreers' in 59 of 101 rounds, was lower in 37 and tied in 5 (sign test p = 0.032, two-sided). In seconds the effect is modest; block timestamps have one-second resolution and a typical round spans only a few blocks, which is why commit order is the more sensitive measure.

### The same validator is slower when it dissents

For each validator with at least three dissent votes and three agree votes in contested rounds, I compare its mean position when dissenting with its mean position when agreeing ([within_retired.csv](data/within_retired.csv), [within_bradbury.csv](data/within_bradbury.csv)).

| | Bradbury | Retired |
|---|---|---|
| Validators | 25 | 49 |
| Later when dissenting | 17 | 44 |
| Mean difference in position | +0.060 | +0.101 |
| Sign test, two-sided | 0.11 | 7.6 × 10⁻⁹ |

This comparison matters because of a known confound. My [consensus-timing study](../consensus-timing/) found that on Bradbury the last validator to commit is an outside (non-Labs) validator in 99.2% of mixed committees. If outside validators also dissent more, the pooled gap above could reflect who dissents and not what dissenting costs. Comparing each validator with itself removes that. The retired-network result rules out the explanation that slow validators simply happen to be strict ones. Bradbury points the same way with a sample too small to confirm it.

Across validators there is also a between-validator relationship on the retired deployment: validators that commit later on average dissent more often (Spearman 0.43, bootstrap 95% interval 0.14 to 0.65, 44 validators with at least 20 contested seats). Only seven Bradbury validators meet that threshold, so I do not report a figure for it.

### What dissent pays

Using the fee events of Bradbury's 53 single-round transactions that contain a disagree vote (multi-round transactions are excluded because payouts cannot be assigned to a round with certainty):

| Majority | Vote | Seats | Paid | Not paid, share burned |
|---|---|---|---|---|
| Agree (50 rounds) | Agree | 180 | 180 | 0 |
| Agree | Disagree | 65 | 0 | 65 |
| Agree | Timeout | 5 | 0 | 5 |
| Disagree (2 rounds) | Disagree | 8 | 7 | 0 (one seat shows neither a payment nor a burn) |
| Disagree | Timeout | 2 | 0 | 2 |

One round had no majority. The rule is applied without exception in this sample: a vote outside the majority earns nothing for the round. My [fee-split study](../fee-split/) found the same burns from the accounting side.

### A validator that never disagreed

On the retired deployment, validator `0x6d3fc241dbb3a8f1b467f2dfde57a7d227803a58` joined with 100,000 GEN and was active in epochs 4 through 16. Its on-chain name was "not-so-honest-validator", so it was presumably a deliberate test.

| | That validator | 48 other validators with ≥ 15 such seats |
|---|---|---|
| Seats where most of the other committee members dissented | 37 | 3,901 |
| Agreed anyway | 37 of 37 | 216 of 3,751 votes cast (5.8%) |
| Highest rate among the others | | 21% (22 of 103 votes cast) |

Over all its 806 seats it agreed 806 times (786 with code 1, 20 with code 2), with no dissent and no timeout. It received 21 idleness strikes, 7 bans and 4 slashes, all for missed duties. Nothing in the staking or slashing events relates to how it voted. Its only cost for rubber-stamping was the forfeited fee in rounds a majority rejected. Per-validator counts are in [against_majority_retired.csv](data/against_majority_retired.csv) and [against_majority_bradbury.csv](data/against_majority_bradbury.csv).

## Where GenLayer differs

- **Dissent is costlier to produce than in the systems above.** A Bitcoin miner or Ethereum attester checks deterministic rules. A GenLayer validator re-runs a non-deterministic contract, usually with an LLM, and applies the equivalence principle. A plausible reading of the delay is that agreement is the fast path and a mismatch triggers more work or a slower comparison. I cannot see inside the node, so this is an interpretation.
- **Votes are committed blind, then revealed.** A validator cannot copy another's vote in the same round. Rubber-stamping here means agreeing with the leader, not following peers. That is why the "always agree" strategy is the relevant one.
- **Commit order is visible to the leader and the chain, but not rewarded.** Ethereum attestations have a deadline and a timeliness reward. GenLayer pays the same fee to the first and last commit. That removes a race to be first, which is good for checking, but the minority burn reintroduces a reason to agree.
- **Appeals are the intended correction.** A wrongly accepted result can be appealed to a larger committee. The minority burn in the first round still applies to the validator that was right early.
- **Being in the minority is unusual.** On Bradbury 1.0% of votes are disagree and most transactions are unanimous, so the expected cost of always agreeing is small and the expected cost of dissenting, given that you dissent, is high: in single-round transactions 65 of 74 disagree votes were on the losing side.

## Recommendations

1. **Publish the minority rule.** The docs do not state that a non-majority vote forfeits the round's fee. Operators should be able to read the rule that the chain applies.
2. **Monitor agreement under disagreement.** The share of a validator's votes that agree when most of its committee dissents separates the test validator (100%) from every other validator (at most 21%) using public data. It is a cheap screen for nodes that do not check.
3. **Consider refunding a first-round dissenter who is vindicated on appeal.** If a larger committee overturns the result, the validator that dissented early was right and was the only one charged. I have not checked whether appeal settlement already does this; if it does, documenting it would help.
4. **Label vote codes consistently.** genlayer-js names code 2 DISAGREE and code 4 DETERMINISTIC_VIOLATION for votes, while the node API docs and the chain treat 2 as finished-with-error and 4 as non-deterministic disagree. Anyone computing dissent from the SDK labels gets the wrong validators.
5. **Canary transactions.** A known-bad leader result injected at a low rate on testnet would measure checking directly, which timing can only suggest.

## Limits

- Commit order and delay are proxies. Late commits can come from load, distance or a slower model, not only from extra checking. The within-validator comparison removes fixed differences between validators but not transaction-level ones: a transaction that is hard for everyone may be both slow and contentious.
- Agree votes in a contested round may be the ones that failed to check, or the ones that checked and reasonably accepted. Votes alone cannot tell correct dissent from incorrect dissent.
- The payment table covers 53 Bradbury transactions. Event meanings are inferred from structure and amounts; the consensus contracts' source is not public.
- The always-agree validator is one case, on a retired test network, and its name suggests it was run on purpose.
- Rounds with missing reveals are excluded. Block timestamps have one-second resolution.

## How this was reviewed

Drafted from the data in `data/`, then reviewed independently by a second Claude instance with access to the files and the GenLayer docs, and by ChatGPT and Gemini as outside readers. Review changes are listed in the commit history.

## Sources

- Luu, Teutsch, Kulkarni, Saxena. "Demystifying Incentives in the Consensus Computer." ACM CCS 2015.
- Schwarz-Schilling, Saleh, Thiery, Pan, Shah, Monnot. "Time is Money: Strategic Timing Games in Proof-of-Stake Protocols." AFT 2023.
- GenLayer docs: `gen_getTransactionReceipt` (vote result codes), `slashing.mdx`, `optimistic-democracy.mdx`.
- genlayer-js `src/types/transactions.ts` (vote name tables).
- Earlier reports in this repository: [vote-independence](../vote-independence/), [consensus-timing](../consensus-timing/), [fee-split](../fee-split/), [slash-enforcement](../slash-enforcement/).
