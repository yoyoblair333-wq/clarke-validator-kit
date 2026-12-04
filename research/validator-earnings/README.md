# How Bradbury's validator rewards are divided: realised rewards, inequality and a break-even threshold

**At the latest reward credited on Bradbury (epoch 10), 47 validators shared 883,365 GEN. The median validator received 17,335 GEN, the smallest 11,477 and the largest 28,760 (2.5 times the smallest). That is a Gini coefficient of 0.116, with 16.3% of the pool going to the top five validators against 10.6% under an equal split. Over the whole history (epochs 3 to 10, 6.46 million GEN) the division is less even: Gini 0.303, and the seven validators that were the only earners in epochs 3 and 4, before any later joiner's stake had become active, hold 38.4% of everything credited while being 14.6% of the validators. As a hypothetical threshold and not a valuation: if I assume an operating cost of 150 US dollars a month and one epoch a day, the median validator's epoch-10 reward would cover that cost at $0.00028 per GEN, or equivalently when the whole validator reward pool is worth about $92,000 a year. The main caveat: this is testnet GEN with no market price, the rewards are credited to locked stake and not paid out, the cost and the epoch length are my assumptions, the testnet's issuance is a test setting, and fee income is effectively zero (all 4,986 settled transactions together cost their senders 0.086 GEN). What the data shows is how the pool is divided, not what anyone earned in money.**

For readers new to GenLayer: in a round, one validator (the leader) runs an LLM-backed contract and proposes the result, and a small committee of other validators re-runs it and votes to agree or disagree; a majority accepts the result. Validators are paid in two ways: a share of the fees on the transactions they work on, and a share of newly issued GEN (inflation) that the staking contract credits to each validator's stake once per epoch, in a step the contract logs as a `ValidatorPrime` event ("priming" below).

Date: December 3, 2026. Deployment: Bradbury only, the deployment on chain 4221 live since late November 2026. No number here comes from the retired deployment or from Clarke. Data: no new chain reads; the chain is not reachable from where this was written. Inputs are files from earlier studies in this repository: [stake-economics](../stake-economics/) (stake and seats per validator per epoch, reward pool per epoch, slashes), [fee-split](../fee-split/) (fee totals) and [three-deployments](../three-deployments/) (contract parameters). Code: [`earnings.py`](earnings.py) (Python standard library, fixed seed, under a second). Outputs: [`data/`](data/); [`data/summary.json`](data/summary.json) holds every figure quoted below.

Terms used below:

- **Epoch**: the staking contract's accounting period. Its minimum length on Bradbury is 86,400 seconds (one day).
- **Reward credited at epoch e**: the increase in a validator's stake when it is primed at the start of epoch e, after adding back any slash applied in the same step.
- **Earner**: a validator with a reward above zero in that epoch.
- **Seat**: one validator's place in one five-validator committee. Seat counts come from the earlier study and cover five-validator proposals only.
- **Strike, slash, ban**: a strike is the contract's record of a missed duty. On Bradbury each strike has cost 0.8% of the validator's own stake (the slash), applied two epochs later. Three strikes in one epoch also bring a ban for that epoch and the next, during which the validator is not selected.
- **Minimum stake**: 42,000 GEN of a validator's own stake on Bradbury.
- **Gini coefficient**: the mean absolute difference between all pairs of recipients, divided by twice the mean. 0 means everyone receives the same; values near 1 mean one recipient takes nearly everything.
- **Top-decile share**: the share of the total received by the top tenth of recipients, rounded up to whole validators (5 of 47).
- **Nakamoto count**: the smallest number of validators whose rewards together exceed half the total.
- **Lorenz curve**: recipients sorted from smallest to largest, plotted as cumulative share of recipients against cumulative share of the total.
- **Bootstrap**: used in two unrelated senses. A bootstrap interval is a resampling interval for an index. The docs' "bootstrap rate" is the inflation rate a network starts with.
- **Labs-named**: the 11 validators whose on-chain name is "GenLayer Labs 1" to "GenLayer Labs 11". All others are "outside". This groups by name only; I have no data on who operates what. The grouping is descriptive. Nothing in this study suggests that any validator, Labs-named or not, received anything other than what the reward rule gives for its stake and its time on the network.

## TL;DR

| Bradbury | Reward credited at epoch 10 | Cumulative, epochs 3 to 10 |
|---|---:|---:|
| GEN distributed | 883,365 | 6,455,382 |
| Recipients | 47 | 48 |
| Smallest / median / largest (GEN) | 11,477 / 17,335 / 28,760 | 11,477 / 106,281 / 353,936 |
| Gini | 0.116 | 0.303 |
| Top-decile share (5 validators) | 16.3% | 27.4% |
| Same under an equal split | 10.6% | 10.4% |
| Share received by the 11 Labs-named validators | 32.3% | 46.7% |

1. **Within an epoch the pool is divided fairly evenly.** The Gini of rewards among earners was 0.145 at epoch 6 and has fallen each epoch since, to 0.116 at epoch 10. The Gini of stake at epoch 10 is 0.263.
2. **The reward rule is what flattens it.** If the same epoch-10 pool were divided in proportion to stake two epochs earlier, the Gini would be 0.290. Under square-root weighting alone it would be 0.139. The realised 0.116 is lower still because about one sixth of the pool is paid as an equal amount per validator.
3. **History is less even than any one epoch.** In epochs 3 and 4 only seven validators earned, because the validators that joined after them were still inside the two-epoch activation delay. Those two epochs credited 17.7% of all GEN distributed so far, and the seven hold 38.4% of cumulative rewards. This reflects launch order, not conduct.
4. **A new validator earns nothing for two epochs.** In all four joins visible in the data, the first reward came two epochs after the first recorded stake. Of the 19 validator-epochs with stake and no reward in epochs 5 to 10, 17 fall before a validator's first reward.
5. **Return on stake falls with size.** At epoch 10 the median outside validator received 14.3% of its stake of two epochs earlier, and the median Labs-named validator 7.3%. These are per-epoch testnet rates.
6. **Break-even needs a price and a cost, and neither is observed.** Assuming one epoch a day, the median validator's 17,335 GEN per epoch would cover an assumed $150 a month at $0.00028 per GEN. That is a threshold on testnet amounts, not a price estimate. Its share of the pool is 1.96%, so it breaks even when the whole pool is worth 51 times its own cost.
7. **Fees do not yet matter.** All fee buckets on all settled Bradbury transactions sum to 0.086 GEN, against 6,455,389 GEN of inflation rewards: about one part in 75 million.

## 1. The published method

Reward and block-production inequality on public chains is measured with a small set of indices applied to a per-recipient quantity over a stated window. I opened four sources, and I describe here what each computes.

- **Yan, Li, Kraner, Zhang and Tessone, "Analyzing Reward Dynamics and Decentralization in Ethereum 2.0" (arXiv 2402.11170).** The authors ran their own Ethereum consensus and execution nodes and collected per-validator rewards for two months after the proof-of-stake transition (the daily figures cover September 16 to November 15, 2022). They split rewards into attestation, proposer and sync-committee parts. On rewards, per day, they compute Shannon entropy, the Gini coefficient as Σᵢ Σⱼ |xᵢ − xⱼ| / (2n²μ), the Herfindahl-Hirschman index (the sum of squared shares) and a Nakamoto measure. Penalties that make a reward negative are set to zero before the Gini is taken. They report a Gini below 0.2 for total, attestation and proposer rewards, and an average issuance of about 1,660 ETH a day. Their Nakamoto formula as printed is a share of rewards, not a count of validators, so I use a count, as the next source does. MEV and fee income are not measured. https://arxiv.org/abs/2402.11170
- **Lin, Li, Zhao and Chen, "Measuring Decentralization in Bitcoin and Ethereum using Multiple Metrics and Granularities" (arXiv 2101.10699).** The quantity is blocks produced per miner or pool in 2019 (54,231 Bitcoin blocks, 2,204,650 Ethereum blocks). They compute the Gini coefficient, Shannon entropy and the Nakamoto coefficient, defined as the smallest number of producers that together reach 51% of the total (I use "more than half"), over windows of a day, a week and a month. The window matters: Bitcoin's average Gini is 0.523 over a day, 0.667 over a week and 0.760 over a month in their sliding-window results, and Ethereum's 0.837, 0.878 and 0.916. An index therefore has to be read together with its window. https://arxiv.org/abs/2101.10699
- **Fanti, Kogan, Oh, Ruan, Viswanath and Wang, "Compounding of Wealth in Proof-of-Stake Cryptocurrencies" (arXiv 1809.07468).** A model, not a measurement. Each block's proposer is drawn with probability equal to its fraction of stake and the block reward is added to its stake, so rewards compound; the process is analysed as a Pólya urn. "Equitability" is the variance of a party's final fraction of stake, normalised by v(1 − v) for an initial fraction v. The paper shows that a reward that grows geometrically over time is the most equitable choice for a fixed total, and that a large initial stake pool relative to block rewards limits concentration. It uses variance, not Gini or Lorenz curves. https://arxiv.org/abs/1809.07468
- **Grandjean, Heimbach and Wattenhofer, "Ethereum Proof-of-Stake Consensus Layer: Participation and Decentralization" (arXiv 2306.10777).** I read the abstract only. It reports a measurement of participation and of the distribution of staking power on Ethereum's beacon chain, and finds that staking services controlling many validators shape both. I take from it only the point that validator-level and operator-level results differ. https://arxiv.org/abs/2306.10777

I also read two GenLayer documentation pages for the rules being measured. The economic-model page says inflation is divided 75% to stake pools by selection weight, 15% to validator owners and 10% to contract developers, that the time-unit fee pool is split 85/10/5, and that inflation "starts from a configured bootstrap rate and declines toward a configured floor" without giving either number. The staking page gives weight = (alpha × self-stake + (1 − alpha) × delegated stake)^beta with alpha 0.6 and beta 0.5, says deposits become active two epochs later, and says rewards compound into stake.

The method I take from these: (1) fix the recipient unit, the quantity and the window; (2) report Gini, a top-share and a Nakamoto count together, since each hides something the others show; (3) report the per-window and cumulative views separately, because compounding and windowing change the answer; (4) say which results are per validator and which per name group. The break-even calculation in section 2 is plain arithmetic. I did not open a published staking-profitability study, so it has no literature anchor here.

## 2. The same measurement on GenLayer

**Recipient, quantity, window.** The recipient is a validator, identified by its on-chain name. The quantity is the reward credited to its stake. The window is one epoch, and separately all epochs 3 to 10. Bradbury has no delegated stake (0 GEN in the [three-deployments](../three-deployments/) snapshot), so the validator and its stake pool are the same thing here and the 75% and 15% parts of the docs' split land on the same address.

**Deriving the reward.** The input file gives each of 48 validators' stake after the prime of epochs 3 to 10, rebuilt in the earlier study from deposit, reward and slash events. The per-validator reward events themselves were not saved in the repository, so I recover them by differencing: for epochs 4 to 10, reward = stake(e) − stake(e − 1) + slash applied at e. A deposit, a withdrawal or a missed slash inside the same step would be miscounted as a reward or would hide one, and the checks below are there to catch that. Bradbury has no delegation, so delegated stake cannot enter. Three choices are mine:

- A step from zero stake to a positive stake is a join deposit, not a reward.
- For epoch 3 there is no earlier stake in the file. Seven Labs-named validators stand at 181,690 GEN. The earlier study's data file records deposits of 42,000 + 58,000 GEN and an 81,690 GEN epoch-3 reward for one of them, and its text says all eleven Labs-named validators deposited 100,000. I take 100,000 as the deposit of each of the seven. Two things support this: 7 × 81,690 equals the epoch-3 pool exactly, and the deposit total in check 2 balances only if the eleven deposited 1,100,000 between them.
- A positive change under 1,500 GEN is read as a deposit, because the equal per-validator part of the reward alone is more than 3,000 GEN. This applies to two changes on one validator, of 3 and 1,008 GEN ([small_changes_not_counted.csv](data/small_changes_not_counted.csv)).

**Check 1: rewards per epoch.** The derived rewards are summed per epoch and compared with the reward pool that the earlier study read from events ([reconciliation.csv](data/reconciliation.csv)):

| Epoch | Pool from events (GEN) | Sum of derived rewards | Difference | Validators with stake | Earners |
|---:|---:|---:|---:|---:|---:|
| 3 | 571,830 | 571,830 | 0 | 44 | 7 |
| 4 | 571,823 | 571,823 | 0 | 46 | 7 |
| 5 | 878,692 | 878,690 | −2 | 47 | 37 |
| 6 | 883,116 | 883,122 | +6 | 47 | 45 |
| 7 | 884,616 | 884,605 | −11 | 48 | 46 |
| 8 | 898,497 | 898,497 | 0 | 48 | 46 |
| 9 | 883,446 | 883,450 | +4 | 48 | 46 |
| 10 | 883,369 | 883,365 | −4 | 48 | 47 |

The largest difference is 11 GEN in 884,616. Stakes in the input are rounded to whole GEN, which accounts for differences of this size. The panel has 376 validator-epochs with stake and 281 with a reward.

What this check is worth: the stake series and the pool were both built from the same reward events, so the agreement does not independently confirm the reward amounts. It does show three things about my own step. Differencing recovers those events to within rounding. No deposit larger than a few GEN has been counted as a reward, since deposits are not in the pool and one would show up as a surplus. And the 48 validators in the file account for the whole pool.

**Check 2: deposits.** This uses a number my derivation does not otherwise touch. The earlier study counted 2,976,513 GEN of deposit events on Bradbury. My reading implies 1,100,000 (eleven Labs-named validators at 100,000 each), 1,833,002 (the first recorded stake of the other 37), 1,011 (the two small changes) and 42,500 (the one recorded exit, which I take to be the deposit of the 49th validator, the one not in the file). These sum to 2,976,513, a difference of 0 ([deposit_check.csv](data/deposit_check.csv)). It is a check on totals, so offsetting errors are not excluded, but it leaves no room for an uncounted top-up by a validator that was already earning.

**Check 3: the rule.** The derived rewards of epochs 5 to 10 fit flat + c·√(stake two epochs earlier) with a largest relative error of 0.3% and a flat part of 16.6% to 16.9% of the pool ([formula_check.csv](data/formula_check.csv)), which is the rule the [stake-economics](../stake-economics/) study established.

### (a) How evenly one epoch's pool is divided

Among earners, per epoch ([inequality_by_epoch.csv](data/inequality_by_epoch.csv)):

| Epoch | Earners | Smallest / median / largest (GEN) | Gini | Top-decile share (validators) | Equal-split share | Nakamoto count | Labs-named share |
|---:|---:|---|---:|---:|---:|---:|---:|
| 3 | 7 | 81,690 / 81,690 / 81,690 | 0 | – | – | 4 | 100% |
| 4 | 7 | 81,689 / 81,689 / 81,689 | 0 | – | – | 4 | 100% |
| 5 | 37 | 19,049 / 20,425 / 35,364 | 0.120 | 16.1% (4) | 10.8% | 16 | 40.5% |
| 6 | 45 | 15,419 / 16,528 / 33,716 | 0.145 | 19.1% (5) | 11.1% | 18 | 36.6% |
| 7 | 46 | 13,900 / 17,059 / 31,759 | 0.136 | 17.9% (5) | 10.9% | 19 | 34.9% |
| 8 | 46 | 14,066 / 17,511 / 31,132 | 0.124 | 17.3% (5) | 10.9% | 20 | 34.0% |
| 9 | 46 | 12,340 / 17,423 / 29,826 | 0.118 | 16.9% (5) | 10.9% | 20 | 33.3% |
| 10 | 47 | 11,477 / 17,335 / 28,760 | 0.116 | 16.3% (5) | 10.6% | 20 | 32.3% |

The Nakamoto count is the smallest number of validators whose rewards together exceed half the pool. A Gini of zero in epochs 3 and 4 describes the seven earners only. Counting every validator with stake, including the 37 and 39 that were registered and not yet earning, the Gini in those two epochs is 0.84 and 0.85.

At epoch 10 the 11 Labs-named validators are 23.4% of earners, hold 43.8% of stake and received 32.3% of the pool. The ratio of the largest to the smallest reward rose from 1.86 to 2.51 over epochs 5 to 10 while the Gini fell. In epochs 8, 9 and 10 the smallest reward belongs to the validator that most recently started earning, whose base is a first deposit; the body of the distribution was converging.

Resampling the 47 validators with replacement (10,000 resamples, seed 20261203) gives a 95% interval of 0.077 to 0.143 for the epoch-10 Gini ([gini_bootstrap.csv](data/gini_bootstrap.csv)). The 47 are the whole population of earners, not a sample, so this interval shows how much the index depends on which validators happen to be in the set. It is not a sampling error.

### (b) What the reward rule does to inequality

For the same earners and the same pool, three divisions ([inequality_by_epoch.csv](data/inequality_by_epoch.csv)):

| Epoch | Gini, proportional to stake two epochs earlier (counterfactual) | Gini, √stake only (counterfactual) | Gini, realised | Gini of stake, all validators with stake |
|---:|---:|---:|---:|---:|
| 5 | 0.304 | 0.144 | 0.120 | 0.350 |
| 6 | 0.376 | 0.173 | 0.145 | 0.324 |
| 7 | 0.348 | 0.163 | 0.136 | 0.308 |
| 8 | 0.319 | 0.149 | 0.124 | 0.291 |
| 9 | 0.300 | 0.141 | 0.118 | 0.276 |
| 10 | 0.290 | 0.139 | 0.116 | 0.263 |

The two counterfactual columns are computed, not observed, and they are static: they redivide one epoch's pool over the stakes that actually existed, and do not model how stakes would have evolved under a different rule. The square root takes the Gini from 0.290 to 0.139 at epoch 10, and the equal per-validator part takes it to 0.116. Because the reward is added to stake, the flatter division feeds back: the Gini of stake itself fell from 0.350 at epoch 5 to 0.263 at epoch 10. This differs from the setting Fanti et al. model, where compounding spreads the distribution, for a reason given in section 3.

### (c) The cumulative view

Summing each validator's rewards over epochs 3 to 10 ([cumulative_by_validator.csv](data/cumulative_by_validator.csv), [lorenz.csv](data/lorenz.csv)): 48 recipients, 6,455,382 GEN, Gini 0.303, top five 27.4%, largest 353,936 GEN against a median of 106,281 (3.3 times). Grouped by the epoch of a validator's first reward ([cohorts_by_first_reward_epoch.csv](data/cohorts_by_first_reward_epoch.csv)):

| First reward at epoch | Validators (Labs-named) | Share of validators | Share of all rewards | Median cumulative reward (GEN) |
|---:|---:|---:|---:|---:|
| 3 | 7 (7) | 14.6% | 38.4% | 353,611 |
| 5 | 30 (4) | 62.5% | 50.6% | 106,281 |
| 6 | 8 (0) | 16.7% | 9.6% | 74,896 |
| 7 | 1 (0) | 2.1% | 0.9% | 57,948 |
| 9 | 1 (0) | 2.1% | 0.4% | 23,916 |
| 10 | 1 (0) | 2.1% | 0.2% | 11,477 |

Epochs 3 and 4 distributed 1,143,653 GEN, 17.7% of the total, to seven validators at 81,690 GEN each per epoch. From epoch 5 the pool was about 880,000 GEN shared among 37 to 47. The per-epoch Gini of 0.116 and the cumulative Gini of 0.303 describe the same network; the difference is the window, as in Lin et al., plus launch order. The seven were running before the others' stake had become active, and the two-epoch activation delay in the docs applies to everyone; four other Labs-named validators were banned in the same period and earned nothing in those epochs. The bootstrap interval for the cumulative Gini is 0.203 to 0.361.

### (d) Waiting for a first reward

Four validators have their join inside the file (stake of zero at epoch 3). All four received their first reward two epochs after their first recorded stake ([first_reward_wait.csv](data/first_reward_wait.csv)). For the 41 validators whose first reward came after epoch 3, the first reward followed the first epoch with committee seats by one epoch in 40 cases and by six in one.

In epochs 5 to 10 there are 286 validator-epochs with stake; 19 of them carry no reward ([stake_without_reward.csv](data/stake_without_reward.csv)). Seventeen are before the validator's first reward. The other two are one validator in epochs 9 and 10. The earlier study records a ban for it covering epochs 8 and 9, and slashes of 689 and 2,051 GEN were applied to it at those two primes. In every case in this data, a validator banned in an epoch has no reward at the next prime.

The six-epoch case is a validator that joined with 42,001 GEN, one GEN over the minimum. The earlier study records a ban for it covering epochs 4 and 5. The slash for that ban, 1,008 GEN, was applied at epoch 6 and left it at 40,996 GEN, below the 42,000 minimum, for epochs 6 and 7. A change of 1,008 GEN at epoch 8, which I read as a top-up deposit, restored it, it sat in 46 committees in epoch 9 and it earned at epoch 10. Its cumulative reward is 11,477 GEN. Two validators that held exactly 42,000 GEN at epoch 3 each earned 100,408 GEN over the same period, a difference of 88,931 GEN.

That difference has more than one cause, and the data separates them only partly ([summary.json](data/summary.json), `minimum_stake_case`):

| Part of the 88,931 GEN | Reward epochs | Shortfall against the two comparison validators (GEN) | Explanation |
|---|---|---:|---|
| Ban | 5 and 6 | 34,468 | The primes that follow the two banned epochs. The ban alone explains these: the four Labs-named validators banned in epochs 2 and 3 stayed above the minimum and also earned nothing until epoch 5. |
| After the ban | 7, 8 and 9 | 49,345 | My inference: under the minimum in epochs 6 and 7, then waiting for the top-up to become active. |
| Smaller base | 10 | 5,118 | It earned 11,477 against their 16,595, because its stake had not compounded. |

So the part I attribute to falling below the minimum is 49,345 GEN, about 49 times the 1,008 GEN slash, not the whole 88,931. Even that is an inference from the sequence of stakes and seats. A competing explanation I cannot rule out is that the node was simply not running in epochs 6 to 8: the ban was for idleness, and a strike records a missed duty and says nothing about why it was missed. The comparison is also with two validators only.

### (e) Return on stake

Reward divided by the stake the rule uses, which is the stake two epochs earlier ([yield_by_epoch_group.csv](data/yield_by_epoch_group.csv)):

| Epoch | Outside: validators, median stake two epochs back, median return | Labs-named: validators, median stake two epochs back, median return |
|---:|---|---|
| 5 | 26, 50,000 GEN, 40.9% | 11, 181,690 GEN, 19.5% |
| 7 | 35, 70,425 GEN, 24.2% | 11, 297,667 GEN, 10.7% |
| 10 | 36, 121,107 GEN, 14.3% | 11, 394,118 GEN, 7.3% |

These are per-epoch rates on a testnet whose pool is about 9% of total stake per epoch. They say nothing about a mainnet yield. What carries over is the shape: under a flat-plus-square-root rule the return falls as stake grows, and it falls for everyone as rewards accumulate, since the pool stays near 880,000 GEN while total stake rises.

### (f) Break-even

Three things are needed: the reward in GEN, a GEN price and an operating cost. Only the first is observed. Nothing below is a price estimate, a forecast or a statement about mainnet. The per-GEN figures depend on the testnet's issuance, which is a test setting (the pool is about 9% of total stake per epoch), and the rewards are credited to locked stake, so even at the threshold price nothing could be spent to pay a bill.

- **Reward.** The epoch-10 figures above. I assume one epoch a day (30.44 epochs a month). That is an assumption: one day is the contract's minimum epoch length, and epoch timestamps are not in the repository. The [full-history](../full-history/) study dates Bradbury's first consensus event to November 25 and epoch 10 was under way on December 3, which is consistent with roughly one epoch a day but is not a measurement. If epochs run longer, every break-even price below rises in proportion.
- **Cost (my assumption).** I use three assumed monthly totals, $50, $150 and $500, to cover a server alone through to a server with heavy paid LLM use. They are not sourced. The kit's README asks for at least 8 vCPU and 16 GB of RAM; I could not open a hosting price page while writing this, and LLM cost per vote is not measured anywhere in this repository.
- **Price.** Testnet GEN has none. So the result is the price at which a validator would cover its cost: cost ÷ (30.44 × reward per epoch).

| Validator profile (epoch 10) | Reward per epoch (GEN) | Share of pool | Hypothetical break-even price per testnet GEN at an assumed $50 / $150 / $500 a month | Value of the whole validator pool per year at break-even, assumed $150 a month |
|---|---:|---:|---|---:|
| Smallest reward | 11,477 | 1.30% | $0.00014 / $0.00043 / $0.0014 | $138,543 |
| Median reward | 17,335 | 1.96% | $0.000095 / $0.00028 / $0.00095 | $91,725 |
| Largest reward | 28,760 | 3.26% | $0.000057 / $0.00017 / $0.00057 | $55,287 |

Source: [breakeven.csv](data/breakeven.csv). The last column does not depend on the testnet's token amounts: a validator with share s of the pool breaks even when the pool's yearly value is 12 × monthly cost ÷ s. For the median validator the pool must be worth 51 times its own cost, with 47 earners. It does depend on today's division of the pool, which will change as validators join.

**The work behind the cost.** In the full epochs 5 to 9, an outside validator sat in a median of 54 five-validator committees per epoch (10th to 90th percentile 44 to 65, 165 validator-epochs), about 1,644 a month at Bradbury's traffic. The assumed $150 a month is then about $0.09 per seat. Labs-named validators had a median of 97 seats per epoch. Seats are not all of the work, since leader and appeal duties are not counted here.

### (g) Fees next to inflation

The [fee-split](../fee-split/) study reads the settlement event as showing that all 4,986 settled Bradbury transactions together cost their senders 0.0861 GEN across every fee bucket. Validators' part cannot exceed that. Inflation rewards over epochs 3 to 10 were 6,455,389 GEN. The ratio is at most 1.3 × 10⁻⁸. Per-validator fee payouts are not in the repository's data files, so I do not report a fee distribution. As a proxy, fee units are paid per seat, and the Gini of five-validator seats across the 47 validators seated in epoch 9 is 0.156; fee income, if it had value, would be divided somewhat less evenly than the inflation reward of the same epoch (0.118), because seats follow √stake with no equal part. That comparison is an inference from the seat counts.

## 3. Where GenLayer differs

- **Rewards are computed, not won.** In the Ethereum and Bitcoin studies a recipient's income depends on being drawn to propose a block, so it has a random part, and Fanti et al. model the variance that compounding adds to that draw. On Bradbury the inflation reward is a function of stake two epochs earlier: 0.3% is the largest error of that fit in any epoch. There is no lottery in it, so equitability in their sense, a variance, is close to zero for this income, and compounding narrows the distribution instead of spreading it. The random part of a GenLayer validator's income is the fee side, which follows seats, and on Bradbury it currently amounts to under 0.1 GEN in total.
- **The rule is sublinear by design.** In the period those studies cover, Ethereum paid each 32-ETH validator the same expected amount, so inequality in expected income appears there only when validators are grouped by operator. GenLayer pays one validator of any size, with an equal part and a √stake part, so the validator-level Gini of 0.116 already includes large and small stakes. The other side of that design is that one operator with several validators earns more than with one, which my [stake-economics](../stake-economics/) and [committee-capture](../committee-capture/) studies cover. A validator-level Gini does not see it.
- **Entry timing dominates.** The published studies look at networks years after launch. Bradbury is in its second week, and 17.7% of everything distributed went out in two epochs with seven earners. The cumulative figures here measure launch order more than they measure the rule, and they say nothing about the conduct of the validators that were running first.
- **Income is credited to locked stake.** The reward raises the validator's stake and its future weight; the economic-model page gives an unbonding period of 7 epochs. An Ethereum-style comparison of income with running cost assumes income can be spent. Here the break-even price is the price at which the accrued claim covers the cost, not a cash flow.
- **Cost has a per-vote part.** A validator on a deterministic chain has a nearly fixed cost. A GenLayer validator calls an LLM for the votes that need one, so cost rises with seats, and seats rise with √stake. Larger validators therefore have both more income and more cost; I could not measure the second.
- **No delegation on Bradbury.** The docs' weight formula counts self-stake at 0.6 and delegated stake at 0.4. With no delegated stake, this study cannot say how rewards divide between an owner and delegators.

## 4. Recommendations

For operators:

1. **Plan for two epochs without a reward after joining.** All four joins visible in the data waited two epochs, and 17 of the 19 unrewarded validator-epochs in epochs 5 to 10 were waits of this kind. This matches the documented activation delay.
2. **Hold a margin above the minimum stake.** Three strikes in an epoch cost 2.4% of self-stake, so a validator needs about 43,033 GEN (42,000 ÷ 0.976) to stay at the minimum afterwards. The one validator that joined at 42,001 GEN was banned, spent two epochs below the minimum after the slash, and ended 88,931 GEN behind validators that joined with 42,000. About 34,468 GEN of that falls in the epochs the ban explains; I attribute 49,345 GEN to the time below the minimum, as an inference from one case (section 2d).
3. **Work out break-even from the share of the pool, not from a yield.** The median validator's share is 1.96%. Per-epoch returns of 7% to 14% are testnet settings and will not carry to a network with a real price.

For GenLayer Labs:

4. **Publish the inflation schedule in numbers.** The economic-model page gives a "configured bootstrap rate" and a "configured floor" without values. With a 1.96% median share, a validator can compute its break-even from the pool's size alone; without the schedule it cannot.
5. **Show reward per validator per epoch on the portal, with the window stated.** The same network gives a Gini of 0.116 over one epoch and 0.303 over eight. A single headline index would mislead in either direction.
6. **Hypothesis, protocol change: scale the bootstrap pool with the number of earners.** Epochs 3 and 4 paid 81,690 GEN per epoch to each of seven validators; from epoch 5 the median was between 16,528 and 20,425. If the pool in an epoch were limited to a multiple of the number of active validators, the 38.4% cumulative share of the first seven would have been smaller. The present outcome follows from the rule and the launch sequence; this is a suggestion about the rule, not a criticism of the validators that ran the network first. I have not modelled what this does to launch security or to the incentive to join early, and on a testnet the cost of the present design is small.
7. **Hypothesis, protocol change: a grace period for a slash that takes a validator below the minimum.** One case in this data was under the minimum for two epochs after a 1,008 GEN slash on a 42,001 GEN stake, and went three reward epochs without a reward after its ban had ended. If the cause was the minimum and not a node that was offline, which this data cannot settle, a rule that deducts the slash and leaves eligibility untouched for a set number of epochs, pending a top-up, would remove a consequence larger than the documented penalty. The single case does not show how often this would happen at scale.
8. **Hypothesis: fee income needs a price before it can support validators.** At 0.086 GEN in total against 6.46 million GEN of inflation, validator income on Bradbury is inflation alone. If the mainnet design expects fees to replace inflation as it declines, the testnet cannot yet test that, and a non-zero time-unit price on a test deployment would let it.

## How this was reviewed

I had this study checked by an independent adversarial reviewer that did not write it (December 3, 2026). What the reviewer did:

- **Re-ran the code.** `earnings.py` was run from a scratch copy of the repository inputs; all 14 output files were byte-identical to `data/`. Every number in this README was then checked against `data/`; the only figures not in the data files were ones quoted from the papers or from earlier studies, and plain roundings.
- **Recomputed independently.** With its own code (pairwise Gini, not this script's formula) from `bradbury_epochs.json` and the slash list: 47 rewards at epoch 10 summing to 883,365 GEN against a pool of 883,369; Gini 0.1157 at epoch 10 and 0.3029 cumulative; top-five share 16.27%; share of the seven earliest earners 38.36%; Labs-named share 32.27% at epoch 10 and 46.73% cumulative; break-even $0.000284 per GEN at $150 a month with one epoch a day (30.44 a month); counterfactual Ginis 0.2898 (proportional) and 0.1388 (square root). All agree with the figures here.
- **Opened the sources.** In Yan et al. it confirmed the dates, the Gini formula, "Gini index being below 0.2" for total, attestation and proposer rewards, and 1,660.1 ETH a day. In Lin et al. it confirmed the block counts, the 51% definition and the six sliding-window averages. On the two GenLayer docs pages it confirmed every split, parameter and quotation used here. For Fanti et al. and Grandjean et al. it confirmed the abstracts only.

Changes made because of the review:

- The per-epoch reconciliation is now described as what it is: a check on my differencing, not independent evidence, because the stake series and the pool come from the same reward events.
- Added a deposit check against a total the derivation does not use (2,976,513 GEN, difference 0), which supports the 100,000 GEN deposits at epoch 3 and the two small changes read as deposits.
- The minimum-stake case no longer attributes the whole 88,931 GEN to falling below the minimum. It is split into 34,468 (explained by the ban), 49,345 (my inference: below the minimum) and 5,118 (smaller base), with an offline node named as a competing explanation. "88 times the slash" became "about 49 times" for the inferred part. Recommendations 2 and 7 were reworded to match.
- The two unrewarded epochs of the other slashed validator are now attributed to its recorded ban, not to the slashes.
- The break-even is labelled a hypothetical threshold and not a valuation, in the lead, the summary, the table header and the limits; one epoch a day is stated as an assumption in the lead.
- Added statements that the early earners' share reflects launch order and the activation delay, not conduct, and that the Labs-named grouping is descriptive.
- Softened "an index is meaningless without its window", "worth nothing" and the title; noted that the counterfactual Ginis are static.
- Defined seat, strike, slash, ban, minimum stake, Nakamoto count and the two senses of "bootstrap".
- `earnings.py`: added the deposit check, the split of the minimum-stake shortfall, a ban flag in `stake_without_reward.csv`, and a separate class for an unexplained decrease in stake (none occurs).

ChatGPT and Gemini reviews: pending

## Limits

- **One deployment, eight epochs, a testnet.** Every number is Bradbury's, from epochs 3 to 10, a little over a week of operation. The retired deployment is left out because per-validator rewards per epoch for it are not in the repository, and its stake was 96.5% delegated, which is a different problem.
- **No price and no measured cost.** The break-even table turns an observed GEN amount into a threshold using a cost I assumed and an epoch length I assumed to be the one-day minimum. It is not a valuation of GEN, and the testnet's token amounts will not carry to another network.
- **Rewards are derived, not read.** They are differences of rounded stakes plus slashes, taken from a stake series that the earlier study built from the reward events themselves. The per-epoch reconciliation (within 11 GEN) therefore checks my differencing and classification and is not an independent measurement. A deposit made by an already-earning validator in the same step as a reward would be counted as reward; the pool reconciliation and the deposit total together leave no room for one larger than a few GEN.
- **Epoch 3 rests on an assumption** that all seven validators at 181,690 GEN had deposited 100,000. The earlier study's data file shows this for one of them and its text states it for all eleven Labs-named validators. The reward sum matches the event pool exactly and the deposit total balances, but I have not seen the seven deposit events individually.
- **Two small stake changes are read as deposits** on the grounds that they are smaller than the flat part of any reward. They total 1,011 GEN and do not move any index.
- **The file has 48 validators; the staking contract listed 49** in the [three-deployments](../three-deployments/) snapshot. The one not in the file cannot have received a material reward, given the reconciliation. The earlier study records one exit of 42,500 GEN, and the deposit total balances if that is the 49th validator's deposit; that identification is my inference.
- **Validators, not operators.** Grouping the 11 Labs-named validators is by name. Other operators may run more than one validator, which no index here detects.
- **The bootstrap intervals are not sampling errors.** The validators are the whole population.
- **Fee income per validator is not measured.** The seat-based proxy ignores leader shares, appeals and burns.
- **"Reward credited at epoch e" is a bookkeeping date.** I have not established which epoch's work or stake each prime pays for beyond the two-epoch lag in the formula.
- **The minimum-stake case is one validator.** Its shortfall is split by epoch in section 2d, but the split between the ban and the time below the minimum rests on the pattern seen in five other bans, and I cannot exclude that the node was offline for reasons unrelated to its stake.

## What a fuller treatment would add

- Per-validator fee payouts from the payout events, to replace the seat proxy and give a full income figure once fees carry value.
- Epoch start timestamps, to replace the one-day assumption.
- A measured cost: hosting prices, and LLM spend per vote from a running validator's own logs, split by leader and validator duty.
- The same indices at operator level, using the shared-operator evidence from the three-deployments study.
- The retired deployment, where delegation exists, to measure how a pool's reward divides between owner and delegators and how the alpha of 0.6 changes the picture.
- The variance of fee income across validators with equal stake, which is the quantity Fanti et al. call equitability and the only part of GenLayer income that is a lottery.
- A projection of the stake Gini forward under the reward rule, checked against later epochs, and the same measurement on Clarke once its first epoch ends.

## Sources

- Yan, Li, Kraner, Zhang, Tessone. "Analyzing Reward Dynamics and Decentralization in Ethereum 2.0: An Advanced Data Engineering Workflow and Comprehensive Datasets for Proof-of-Stake Incentives." arXiv 2402.11170. https://arxiv.org/abs/2402.11170 (read at https://arxiv.org/html/2402.11170v1)
- Lin, Li, Zhao, Chen. "Measuring Decentralization in Bitcoin and Ethereum using Multiple Metrics and Granularities." arXiv 2101.10699. https://arxiv.org/abs/2101.10699 (read at https://ar5iv.labs.arxiv.org/html/2101.10699)
- Fanti, Kogan, Oh, Ruan, Viswanath, Wang. "Compounding of Wealth in Proof-of-Stake Cryptocurrencies." arXiv 1809.07468. https://arxiv.org/abs/1809.07468 (read at https://ar5iv.labs.arxiv.org/html/1809.07468; the first part of the page, through the model and definitions)
- Grandjean, Heimbach, Wattenhofer. "Ethereum Proof-of-Stake Consensus Layer: Participation and Decentralization." arXiv 2306.10777. https://arxiv.org/abs/2306.10777 (abstract only)
- GenLayer docs, Economic Model. https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/economic-model
- GenLayer docs, Staking. https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/staking.md
- Earlier reports in this repository: [stake-economics](../stake-economics/), [fee-split](../fee-split/), [three-deployments](../three-deployments/), [committee-capture](../committee-capture/).
