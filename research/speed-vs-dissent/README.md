# Does it pay to check? Commit order, dissent and the verifier's dilemma on GenLayer

**On two deployments of chain 4221, validators who disagree with a leader's result commit later in the round than validators who agree, in the 50 single-round Bradbury transactions where some validators disagreed and the majority agreed none of the 65 disagree votes was paid, and one validator that agreed with everything for 13 epochs was never penalized for its votes (one validator, on a retired test network, apparently a deliberate test). Dissent is associated with later commits and, in those single-round transactions, with a forfeited fee when it was in the minority; across all 4,945 five-seat Bradbury rounds, 102 of 241 disagree votes (42%) were in the minority. Whether the lateness reflects extra checking or slow or failed execution cannot be told from chain data.**

Date: December 3, 2026. Data: chain 4221 via `rpc.testnet-chain.genlayer.com`. Scope: Bradbury (4,975 complete rounds) and the retired third deployment (22,556 complete rounds), a test network that ran with different parameters and largely the same operators.

## TL;DR

| | Bradbury | Retired deployment |
|---|---|---|
| Complete rounds / validator seats | 4,975 / 24,957 | 22,556 / 127,757 |
| Disagree votes, share of seats | 262 (1.0%) | 4,881 (3.8%) |
| Contested rounds (at least one agree and one disagree) | 102 | 896 |
| Mean commit position, dissenters (0 = first, 1 = last) | 0.587 | 0.606 |
| Mean commit position, agreers in the same rounds | 0.462 | 0.471 |
| Permutation p (labels shuffled within round, 4,000 shuffles) | 0.0005 | < 0.0003 |
| Validators slower when dissenting than when agreeing | 17 of 25 | 44 of 49 |
| Sign test, two-sided | p = 0.11 | p = 7.6 × 10⁻⁹ |
| Lone dissenter committed last (chance is at most about 20%) | 22 of 54 (41%) | 175 of 484 (36%) |
| Median delay from proposal to commit, dissent vs agree | 8 s vs 7 s (mean 13.4 vs 10.7) | not measured |
| Same, in rounds where everyone agreed | 4 s (mean 5.2) | not measured |

1. **Dissent arrives late.** In contested rounds a dissenting vote sits about 0.13 further toward the end of the commit order than an agreeing vote, on both networks. A lone dissenter is the last to commit about twice as often as chance. In seconds the gap is small (about one second at the median on Bradbury); the larger delay is shared by everyone voting on a contested transaction.
2. **On the retired deployment the effect is within validators, not only between them.** On the retired deployment 44 of 49 validators commit later in the rounds where they dissent than in the contested rounds where they agree. The same validator is slower when it objects.
3. **In the single-round transactions measured, a dissenter in the minority was paid nothing.** In Bradbury's 50 single-round transactions where some validators disagreed and the majority agreed, all 65 disagree votes received no fee and had their share burned; all 180 agree votes were paid. Payments in multi-round transactions were not measured. Most dissent is not minority dissent: across all 4,945 five-seat Bradbury rounds, 102 of 241 disagree votes (42%) were cast in rounds where only one or two of the five seats disagreed ([vote-independence/data/stats.json](../vote-independence/data/stats.json), per-round disagree counts).
4. **Agreeing with everything went unpunished.** One validator on the retired deployment cast 806 votes and agreed 806 times. In the 37 seats where most of the rest of its committee disagreed, it agreed 37 times. The other 48 validators with 15 or more such seats agreed in 5.8% of their votes. It was slashed four times for idleness and never for its votes.
5. **So the payment rule does not reward checking.** If the rule seen in those 50 transactions holds in every round, a validator that always agrees is paid whenever the majority accepts and forfeits the fee only when a majority rejects or times out (the payment sample contains no agree vote against a disagreeing majority, so that half is not observed). On Bradbury a majority of seats disagreed in 37 of the 4,975 rounds in this study. Nothing I observed penalizes always agreeing beyond that. A validator that dissents forfeits when it is in the minority, which was 102 of 241 disagree votes in five-seat rounds. The [canary-transactions study](../canary-transactions/) puts the forfeit at about 0.52% of fees for a validator that never dissents and 0.58% for one that votes like the network average under that assumption, too close to say the rule favours either.

## The method, and where it comes from

Two published lines of work measure whether participants in a consensus protocol do the work the protocol assumes.

- **The verifier's dilemma.** Luu, Teutsch, Kulkarni and Saxena, "Demystifying Incentives in the Consensus Computer" (CCS 2015), show that when verifying a block is costly and unverified acceptance is paid the same, a rational miner skips verification. Their evidence includes the July 2015 Bitcoin fork, in which pools mining on headers they had not validated extended an invalid chain. The paper is theoretical; treating acceptance that arrives too fast or too uniformly as a measurable signature of skipped checking is my extension of it.
- **Timing as strategy.** Schwarz-Schilling, Saleh, Thiery, Pan, Shah and Monnot, "Time is Money: Strategic Timing Games in Proof-of-Stake Protocols" (AFT 2023), study Ethereum proposers who delay their blocks within the slot to capture more value, and the effect of that delay on attestations. Timing inside a consensus step is treated as behavioural data.

The method I take from them: (1) use when a participant acts within a round as a proxy for how much work preceded the act; (2) compare the same participant across situations, so differences in hardware and location cancel; (3) look for a participant whose behaviour is consistent with never checking, and see what the protocol did about it.

## The same measurement on GenLayer

**Rounds.** For each transaction I take the validator commits and reveals between activation and the `AllCommitted` event and keep rounds in which every seat revealed. A seat has a commit block and a revealed vote.

**Votes.** The reveal carries a code. The node API docs (`gen_getTransactionReceipt`) define codes for the leader's execution result: 0 not voted, 1 finished with return, 2 finished with error, 3 timeout, 4 non-deterministic disagree, 5 deterministic violation. I apply the same meanings to validator votes, which is an inference. Under it, codes 1 and 2 are both *agree* (the validator reproduced the leader's result) and 4 is *dissent*. Three things on chain support it: rounds are all-1 or all-2 and never a mix of the two, a round of five 2s resolves as majority-agree, and it is code 4 that goes unpaid when the majority votes 1. genlayer-js has two tables: `executionResultNumberToName` matches the docs, while `voteTypeNumberToName`, which `decoders.ts` applies to validator votes, labels 2 as DISAGREE and 4 as DETERMINISTIC_VIOLATION.

**Rounds differ from my earlier study.** [vote-independence](../vote-independence/) used five-seat rounds only (4,945 and 21,627) and counted 96 and 855 contested rounds. This study keeps complete rounds of every size, which adds the retired network's larger appeal committees (about 930 rounds averaging about 21 seats) and raises its disagree share from 2.1% to 3.8%. Only 1,680 of the retired network's 4,881 disagree votes fall in contested rounds; the rest are in rounds where every vote cast was a disagree or a timeout, which carry no agree votes to compare against.

**Commit position.** Within a round, seats are ranked by the order of their commit events on chain (block, then position in the block) and scaled to 0 (first) through 1 (last). That is inclusion order, which can differ slightly from the order in which commits were sent. Position, unlike seconds, is comparable across networks with different block times.

**Test.** The observed gap between mean dissent position and mean agree position is compared with 4,000 shuffles of the agree/dissent labels inside each round, which holds each round's size and vote mix fixed.

### Dissent arrives late

| Contested rounds | Bradbury | Retired |
|---|---|---|
| Dissent votes / agree votes | 176 / 330 | 1,680 / 2,319 |
| Mean position, dissent | 0.587 | 0.606 |
| Mean position, agree | 0.462 | 0.471 |
| Gap | 0.124 | 0.135 |
| Permutation p | 0.0005 | < 0.0003 (no shuffle of 4,000 reached the observed gap) |

When exactly one validator dissents, it is the last to commit in 22 of 54 Bradbury rounds and 175 of 484 retired-network rounds, and the first in 7 and 45. Bradbury committees are almost all five seats (4,944 of 4,975 rounds), so chance is about one in five for either end. The retired network has some larger committees, where chance is lower, so one in five is an upper bound there.

**In seconds (Bradbury).** Using block timestamps for the proposal and each commit (501 of the 506 agree and dissent seats in contested rounds; five seats, including all of one round's, lacked a timestamp):

| Delay from proposal to commit | Seats | Median | 75th pct | 90th pct | Mean |
|---|---|---|---|---|---|
| Dissent votes, contested rounds | 175 | 8 s | 13 s | 27 s | 13.4 s |
| Agree votes, contested rounds | 326 | 7 s | 12 s | 25 s | 10.7 s |
| Agree votes, unanimous-agree rounds | 23,037 | 4 s | 6 s | 9 s | 5.2 s |

Two things are visible. First, most of the delay belongs to the transaction: everyone is slower on a contested transaction, including the validators who end up agreeing (7 s against 4 s). Second, dissent adds a smaller amount on top: about one second at the median and 2.7 seconds at the mean. Within a round, the dissenters' mean delay exceeded the agreers' in 59 of 101 rounds, was lower in 37 and tied in 5 (sign test p = 0.032, two-sided). In seconds the effect is modest; block timestamps have one-second resolution and a typical round spans only a few blocks, which is why commit order is the more sensitive measure.

### On the retired deployment, the same validator is slower when it dissents

For each validator with at least three dissent votes and three agree votes in contested rounds, I compare its mean position when dissenting with its mean position when agreeing ([within_retired.csv](data/within_retired.csv), [within_bradbury.csv](data/within_bradbury.csv)).

| | Bradbury | Retired |
|---|---|---|
| Validators | 25 | 49 |
| Later when dissenting | 17 | 44 |
| Mean difference in position | +0.060 | +0.101 |
| Sign test, two-sided | 0.11 | 7.6 × 10⁻⁹ |

This comparison matters because of a known confound. My [consensus-timing study](../consensus-timing/) found that on Bradbury the last validator to commit is an outside (non-Labs) validator in 99.2% of mixed committees. If outside validators also dissent more, the pooled gap above could reflect who dissents and not what dissenting costs. Comparing each validator with itself removes that. The retired-network result shows the gap is not only a between-validator effect; transaction-level causes remain (see Limits). Bradbury points the same way with a sample too small to confirm it (p = 0.11).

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

One round had no majority (its four seats are not in the table). The rule is applied without exception in this sample: a vote outside the majority earns nothing for the round. The sample is single-round transactions only, and 50 of its 53 had an agreeing majority, so it shows what a minority dissent was paid in those rounds. It does not show how often a dissent is in the minority, or what any vote is paid in a multi-round transaction. My [fee-split study](../fee-split/) found the same burns from the accounting side.

### A validator that never disagreed

On the retired deployment, validator `0x6d3fc241dbb3a8f1b467f2dfde57a7d227803a58` joined with 100,000 GEN and was active in epochs 4 through 16. Its on-chain name was "not-so-honest-validator", so it was presumably a deliberate test.

| | That validator | 48 other validators with ≥ 15 such seats |
|---|---|---|
| Seats where most of the other committee members dissented | 37 | 3,901 |
| Agreed anyway | 37 of 37 | 216 of 3,751 votes cast (5.8%) |
| Highest rate among the others | | 22% (5 of 23 votes cast); next 21% (22 of 103) |

Over all its 806 validator seats it agreed 806 times (786 with code 1, 20 with code 2), with no dissent and no timeout. As a leader it behaved differently: my [full-history study](../full-history/) found it timed out on all 128 of its leader slots. In the staking events scanned for the [slash-enforcement study](../slash-enforcement/) it received 21 idleness strikes, 7 bans and 4 slashes, all for missed duties. Nothing in the staking or slashing events relates to how it voted. Presumably its only cost for agreeing was the forfeited fee in rounds a majority rejected; I measured payments on Bradbury only. A node that cannot execute a contract at all and agrees by default would look the same. Per-validator counts are in [against_majority_retired.csv](data/against_majority_retired.csv) and [against_majority_bradbury.csv](data/against_majority_bradbury.csv).

## Where GenLayer differs

- **Dissent is costlier to produce than in the systems above.** A Bitcoin miner or Ethereum attester checks deterministic rules. A GenLayer validator re-runs a non-deterministic contract, usually with an LLM, and applies the equivalence principle. A plausible reading of the delay is that agreement is the fast path and a mismatch triggers more work or a slower comparison. I cannot see inside the node, so this is an interpretation.
- **Votes are committed blind, then revealed.** A validator cannot copy another's vote in the same round. Rubber-stamping here means agreeing with the leader, not following peers. That is why the "always agree" strategy is the relevant one.
- **Commit order is visible to the leader and the chain, but not rewarded.** Ethereum attestations have a deadline and a timeliness reward. GenLayer pays the same fee to the first and last commit. That removes a race to be first, which is good for checking, but the minority burn reintroduces a reason to agree.
- **Appeals are the intended correction.** A wrongly accepted result can be appealed to a larger committee. The docs say a vote that loses after an appeal forfeits its reward or takes a negative fee adjustment (`slashing.mdx`). Whether a first-round dissenter is made whole after a successful appeal is not measured here; multi-round transactions are excluded from the payment table.
- **Being in the minority is unusual.** On Bradbury 1.0% of votes are disagree and most transactions are unanimous, so the expected cost of always agreeing is small. A dissenter is in the minority less than half the time: across all 4,945 five-seat Bradbury rounds, 102 of 241 disagree votes (42%) were cast in rounds where only one or two of the five seats disagreed ([vote-independence/data/stats.json](../vote-independence/data/stats.json)). In single-round transactions the share is higher, 65 of 74 (8 were with a disagree majority and 1 was in a round with no majority), but that subset leaves out most majority dissents, because a disagreeing majority normally sends the transaction to another round.

## Recommendations

1. **Publish the minority rule.** The docs mention forfeiture only for a vote that loses after an appeal (`slashing.mdx`) and note that a losing vote is not proof of misconduct (`economic-model.mdx`). They do not say that a minority vote in an unappealed round is unpaid and its share burned. Operators should be able to read the rule that the chain applies.
2. **Monitor agreement under disagreement.** With a minimum of 15 such seats, the share of a validator's votes that agree when most of its committee dissents separates the test validator (100%) from every other validator on the retired network (at most 22%) using public data. It is a cheap screen for nodes that do not check. It needs the minimum count (below it, two validators sit at 2 of 2 and 3 of 5), and it is untested on Bradbury, where such seats are rare (140 in total) and 34 of 133 votes cast in them were agree.
3. **Consider refunding a first-round dissenter who is vindicated on appeal.** If a larger committee overturns the result, the validator that dissented early was right and was the only one charged. I have not checked whether appeal settlement already does this; if it does, documenting it would help.
4. **Label vote codes consistently.** genlayer-js `decoders.ts` (line 122) decodes validator votes with `voteTypeNumberToName`, which names code 2 DISAGREE and code 4 DETERMINISTIC_VIOLATION. The node API docs and the chain's behaviour point to 2 as finished-with-error and 4 as non-deterministic disagree, and neither SDK table has code 5. If my reading is right, anyone computing dissent from the SDK labels gets the wrong validators; if it is wrong, the docs should say which enumeration validator votes use.
5. **Canary transactions.** A known-bad leader result injected at a low rate on testnet would measure checking directly, which timing can only suggest.

## Limits

- **A late dissent need not be a careful one.** The docs say that an unhandled exception in a validator counts as a disagree and that LLM errors always disagree (`equivalence-principle.mdx`). A slow or failing model call therefore produces a late commit and a dissent together, with no extra checking involved. Chain data cannot separate this from a validator that looked harder.
- Commit order and delay are proxies. Late commits can come from load, distance or a slower model, not only from extra checking. The within-validator comparison removes fixed differences between validators but not transaction-level ones: a transaction that is hard for everyone may be both slow and contentious.
- Agree votes in a contested round may be the ones that failed to check, or the ones that checked and reasonably accepted. Votes alone cannot tell correct dissent from incorrect dissent.
- The payment table covers 53 Bradbury transactions, all single-round, 50 of them with an agreeing majority. That a minority dissent is unpaid is an observation in those 50 rounds (65 votes), not a documented rule, and it was not measured in multi-round transactions. Event meanings are inferred from structure and amounts; the consensus contracts' source is not public.
- The always-agree validator is one case, on a retired test network, and its name suggests it was run on purpose.
- Rounds are not independent. A few contracts account for much of the traffic, so the permutation and sign tests overstate the effective sample; I did not cluster by contract.
- Both networks are testnets with test tokens and partly test traffic. Validator behaviour under real stakes may differ.
- Rounds with missing reveals are excluded, so stalled or incomplete rounds are not represented. Block timestamps have one-second resolution.

## How this was reviewed

Drafted from the data in `data/`, then reviewed by a second Claude instance with access to the files, the GenLayer docs and the SDK source. That review recomputed the sign tests and the 5.8% figure from the CSVs and led to 15 changes, the main ones being: the lead no longer says lateness means checking; the docs' rule that validator errors count as disagree was added as a limit; the vote-code mapping is marked as an inference; the differences from the vote-independence round counts are explained; and the claim about appeals was withdrawn as unmeasured. Gemini could not open the repository and gave only general advice, from which I added the testnet and incomplete-round limits. A ChatGPT review had not been run when this version was published.

**Correction, December 3, 2026.** A later review, recorded in the [canary-transactions study](../canary-transactions/), found that this report used the minority share of disagree votes from single-round transactions (65 of 74) as if it described dissent in general. A disagreeing majority normally sends the transaction to another round, so that subset leaves out most majority dissents. From the per-round disagree counts for all 4,945 five-seat Bradbury rounds in [vote-independence/data/stats.json](../vote-independence/data/stats.json) (50 rounds with one disagree vote, 26 with two, 17 with three, 7 with four, 12 with five), 102 of 241 disagree votes (42%) were in rounds where one or two seats disagreed and 139 (58%) in rounds where three or more did. That count goes by the number of disagree votes and does not separate rounds with timeouts. Changed: the lead, TL;DR 3 and the payment section now name the scope of the payment finding (single-round transactions where the majority agreed); TL;DR 5 no longer says the payment rule favours agreeing; the "Being in the minority is unusual" item no longer says the cost of dissenting is high on the strength of 65 of 74; and the limits say the unpaid-minority result is an observation in 50 rounds. No measured figure was changed: the 53 transactions, the 180 paid agree votes and the 65 unpaid disagree votes stand as reported.

## Sources

- Luu, Teutsch, Kulkarni, Saxena. "Demystifying Incentives in the Consensus Computer." ACM CCS 2015.
- Schwarz-Schilling, Saleh, Thiery, Pan, Shah, Monnot. "Time is Money: Strategic Timing Games in Proof-of-Stake Protocols." AFT 2023.
- GenLayer docs: `gen_getTransactionReceipt` (vote result codes), `slashing.mdx`, `optimistic-democracy.mdx`.
- genlayer-js `src/types/transactions.ts` (vote name tables).
- Earlier reports in this repository: [vote-independence](../vote-independence/), [consensus-timing](../consensus-timing/), [fee-split](../fee-split/), [slash-enforcement](../slash-enforcement/).
