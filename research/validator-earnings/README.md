# How Bradbury's validator rewards are divided: per-validator rewards, a per-epoch Gini of 0.116, and what flattens it

**At the latest reward credited on Bradbury (epoch 10), 47 validators shared 883,365 GEN. The median validator received 17,335 GEN, the smallest 11,477 and the largest 28,760 (2.5 times the smallest). Among those 47 earners (validators with a reward above zero, not every validator with stake) that is a Gini coefficient of 0.116, down from 0.145 at epoch 6, with 16.3% of the pool going to the top five validators (the top tenth, rounded up) against 10.6% under an equal split. A static reweighting of the same epoch points to the reward rule as what flattens it: dividing the pool in proportion to stake would give a Gini of 0.290, the square-root rule alone 0.139, and the equal per-validator part brings it to the realised 0.116. Over the whole history (epochs 3 to 10, 6.46 million GEN) the division is less even, Gini 0.303, because the seven validators that were active before any later joiner's stake had become active were the only earners in epochs 3 and 4; they hold 38.4% of everything credited while being 14.6% of the validators. That is how a staged launch works, and the per-epoch division has converged since. The main caveat: this is testnet GEN with no market price, rewards are credited to locked stake and not paid out, I derive them from stake differences and do not read them directly, which epoch's work each credit pays for is not verified, and fee income is effectively zero (all 4,986 settled transactions together cost their senders 0.086 GEN). What the data shows is how the pool is divided, not what anyone earned in money.**

For readers new to GenLayer: in a round, one validator (the leader) runs an LLM-backed contract and proposes the result, and a small group of other validators drawn for that transaction (the committee, five on Bradbury) re-runs it and votes to agree or disagree; a majority accepts the result. Validators are paid in two ways: a share of the fees on the transactions they work on, and a share of newly issued GEN (inflation) that the staking contract credits to each validator's stake once per epoch. The contract logs that credit as a `ValidatorPrime` event, so I call the step "the prime" and say a validator "is primed".

Date: December 3, 2026. Deployment: Bradbury only, the deployment on chain 4221 live since late November 2026. No number here comes from the retired deployment or from Clarke. Data: no new chain reads; the chain is not reachable from where this was written. Inputs are files from earlier studies in this repository: [stake-economics](../stake-economics/) (stake and seats per validator per epoch, reward pool per epoch, slashes), [fee-split](../fee-split/) (fee totals) and [three-deployments](../three-deployments/) (contract parameters). Code: [`earnings.py`](earnings.py) (Python standard library, fixed seed, under a second). Outputs: [`data/`](data/); [`data/summary.json`](data/summary.json) holds every figure quoted below.

Terms used below:

- **Epoch**: the staking contract's accounting period. Its minimum length on Bradbury is 86,400 seconds (one day).
- **Reward credited at epoch e**: the increase in a validator's stake when it is primed at the start of epoch e, after adding back any slash applied in the same step.
- **Prime**: the once-per-epoch step in which the staking contract credits a validator's reward and applies any slash that is due (the `ValidatorPrime` event).
- **Earner**: a validator with a reward above zero in that epoch.
- **Leader, committee, appeal**: the leader proposes a transaction's result; the committee is the set of validators drawn to vote on it; an appeal is a request to have an accepted result voted on again by a larger committee, backed by a bond.
- **Burn**: the part of a fee that is destroyed and paid to no one.
- **Unbonding**: the waiting period between asking to withdraw stake and being able to move it (7 epochs by default in the docs).
- **Seat**: one validator's place in one five-validator committee. Seat counts come from the earlier study and cover five-validator proposals only.
- **Strike, slash, ban**: a strike is the contract's record of a missed duty. On Bradbury each strike has cost 0.8% of the validator's own stake (the slash), applied two epochs later. Three strikes in one epoch also bring a ban for that epoch and the next, during which the validator is not selected.
- **Minimum stake**: 42,000 GEN of a validator's own stake on Bradbury.
- **Gini coefficient**: the mean absolute difference between all pairs of recipients, divided by twice the mean. 0 means everyone receives the same; values near 1 mean one recipient takes nearly everything.
- **Top-decile share**: the share of the total received by the top tenth of recipients, rounded up to whole validators. With 47 earners a tenth is 4.7, so "the top five" and "the top decile" are the same five validators; under an equal split they would receive 5/47 = 10.6%.
- **Nakamoto count**: the smallest number of validators whose rewards together exceed half the total.
- **Lorenz curve**: recipients sorted from smallest to largest, plotted as cumulative share of recipients against cumulative share of the total.
- **Bootstrap**: used in two unrelated senses. A bootstrap interval is a resampling interval for an index. The docs' "bootstrap rate" is the inflation rate a network starts with.
- **Launch cohort**: the seven validators whose first reward is at epoch 3. Cohorts are defined by the epoch of a validator's first reward.
- **Labs-named**: the 11 validators whose on-chain name is "GenLayer Labs 1" to "GenLayer Labs 11". All others are "outside". This groups by name only; I have no data on who operates what. The grouping is descriptive. Nothing in this study suggests that any validator, Labs-named or not, received anything other than what the reward rule gives for its stake and its time on the network.

## TL;DR

| Bradbury | Reward credited at epoch 10 | Cumulative, epochs 3 to 10 |
|---|---:|---:|
| GEN distributed | 883,365 | 6,455,382 |
| Recipients | 47 | 48 |
| Smallest / median / largest (GEN) | 11,477 / 17,335 / 28,760 | 11,477 / 106,281 / 353,936 |
| Gini among validators with a reward above zero (headline) | 0.116 | 0.303 |
| Top-decile share (5 validators) | 16.3% | 27.4% |
| Same under an equal split | 10.6% | 10.4% |
| Gini counting every validator with stake, earning or not | 0.134 | – |
| Share received by the launch cohort (7 validators) | 22.8% | 38.4% |

1. **Within an epoch, measured inequality is low (Gini 0.116) and has been falling.** The headline Gini is taken over the validators with a reward above zero in that epoch, not over every eligible validator: 0.145 at epoch 6, then 0.136, 0.124, 0.118 and 0.116 at epoch 10. Two other populations show the same direction: every validator with stake (0.181 to 0.134) and the fixed set of 37 validators that earned in every epoch from 5 to 10 (0.153 to 0.104). The Gini of stake at epoch 10 is 0.263.
2. **The reward rule is what flattens it.** Reweighting the epoch-10 pool over the same validators: in proportion to stake two epochs earlier the Gini would be 0.290; under square-root weighting alone, 0.139. The realised 0.116 is lower still because about one sixth of the pool is paid as an equal amount per validator. This is a static reweighting of one epoch, not a prediction of how stakes would have evolved under another rule.
3. **History is less even than any one epoch.** In epochs 3 and 4 only the seven launch-cohort validators earned, because the validators that joined after them were still inside the two-epoch activation delay. Those two epochs credited 17.7% of all GEN distributed so far, and the seven hold 38.4% of cumulative rewards. A network's first validators earning alone during bootstrap is how every staged launch works; at epoch 10 the same seven received 22.8% of the pool. Cumulative totals also mix concentration with time in the set, so the per-epoch comparison by cohort (section 2c) is the one to read first.
4. **A new validator earns nothing for two epochs.** In all four joins visible in the data, the first reward came two epochs after the first recorded stake. Of the 19 validator-epochs with stake and no reward in epochs 5 to 10, 17 fall before a validator's first reward.
5. **Return on stake falls with size, as the rule intends.** At epoch 10 the launch cohort's median stake (two epochs earlier) was 394,118 GEN and its median reward 7.3% of that; for the 30 validators that first earned at epoch 5 the figures are 121,523 GEN and 14.3%. That is the arithmetic of a square-root rule on a larger stake, which is the design compressing concentration. These are per-epoch testnet rates.
6. **Covering a cost depends on the share of the pool.** The median validator receives 1.96% of the validator pool, so it covers its operating cost when the whole pool is worth 51 times that cost over the same period (77 times for the smallest earner, 31 for the largest). This is cost coverage, not profitability: capital cost, lock-up, slashing risk and taxes are outside it. Testnet GEN has no price, so I state no price.
7. **Fees do not yet matter.** All fee buckets on all settled Bradbury transactions sum to 0.086 GEN, against 6,455,389 GEN of inflation rewards: about one part in 75 million.

## 1. The published method

Reward and block-production inequality on public chains is measured with a small set of indices applied to a per-recipient quantity over a stated window. I opened four sources, and I describe here what each computes.

- **Yan, Li, Kraner, Zhang and Tessone, "Analyzing Reward Dynamics and Decentralization in Ethereum 2.0" (arXiv 2402.11170).** The authors ran their own Ethereum consensus and execution nodes and collected per-validator rewards for two months after the proof-of-stake transition (the daily figures cover September 16 to November 15, 2022). They split rewards into attestation, proposer and sync-committee parts. On rewards, per day, they compute Shannon entropy, the Gini coefficient as Σᵢ Σⱼ |xᵢ − xⱼ| / (2n²μ), the Herfindahl-Hirschman index (the sum of squared shares) and a Nakamoto measure. Penalties that make a reward negative are set to zero before the Gini is taken. As far as I confirmed, the Gini they report as below 0.2 covers total, attestation and proposer rewards on the consensus layer; sync-committee rewards are described separately as neither equal nor stable, and no single Gini value is given. They report an average issuance of about 1,660 ETH a day. Their Nakamoto formula as printed is a share of rewards, not a count of validators, so I use a count, as the next source does. Execution-layer fees and MEV are not in their dataset. https://arxiv.org/abs/2402.11170
- **Lin, Li, Zhao and Chen, "Measuring Decentralization in Bitcoin and Ethereum using Multiple Metrics and Granularities" (arXiv 2101.10699).** The quantity is blocks produced per miner or pool in 2019 (54,231 Bitcoin blocks, 2,204,650 Ethereum blocks). They compute the Gini coefficient, Shannon entropy and the Nakamoto coefficient, defined as the smallest number of producers that together reach 51% of the total (I use "more than half"), over windows of a day, a week and a month. The window matters: Bitcoin's average Gini is 0.523 over a day, 0.667 over a week and 0.760 over a month in their sliding-window results, and Ethereum's 0.837, 0.878 and 0.916. An index therefore has to be read together with its window. https://arxiv.org/abs/2101.10699
- **Fanti, Kogan, Oh, Ruan, Viswanath and Wang, "Compounding of Wealth in Proof-of-Stake Cryptocurrencies" (arXiv 1809.07468).** A model, not a measurement; I read the abstract and the model and definitions section, not the proofs. Each block's proposer is drawn with probability equal to its fraction of stake and the block reward is added to its stake. The quantity studied is "equitability": how much a party's final fraction of stake can vary relative to where it started. The paper is about the spread of outcomes around a party's starting share under a random draw, and it identifies a geometric reward schedule as the most equitable for a fixed total. It does not claim that compounding raises inequality on average, and it uses variance, not Gini or Lorenz curves. It is a different setting from Bradbury's, where the inflation reward involves no draw. https://arxiv.org/abs/1809.07468
- **Grandjean, Heimbach and Wattenhofer, "Ethereum Proof-of-Stake Consensus Layer: Participation and Decentralization" (arXiv 2306.10777).** I read the abstract only. It reports a measurement of participation and of the distribution of staking power on Ethereum's beacon chain, and finds that staking services controlling many validators shape both. I take from it only the point that validator-level and operator-level results differ. https://arxiv.org/abs/2306.10777

I also read two GenLayer documentation pages for the rules being measured. The economic-model page says inflation is divided 75% to stake pools by selection weight, 15% to validator owners and 10% to contract developers, that the time-unit fee pool is split 85/10/5, and that inflation "starts from a configured bootstrap rate and declines toward a configured floor" without giving either number. The staking page gives weight = (alpha × self-stake + (1 − alpha) × delegated stake)^beta with alpha 0.6 and beta 0.5, says deposits become active two epochs later, and says rewards compound into stake.

The method I take from these: (1) fix the recipient unit, the quantity and the window; (2) report Gini, a top-share and a Nakamoto count together, since each hides something the others show; (3) report the per-window and cumulative views separately, because compounding and windowing change the answer; (4) say which results are per validator and which per name group. The cost-coverage ratio in section 2f is plain arithmetic. I did not open a published staking-profitability study, so it has no literature anchor here.

## 2. The same measurement on GenLayer

**Recipient, quantity, window.** The recipient is a validator, identified by its on-chain name. The quantity is the reward credited to its stake. I date a reward by the prime that credits it. Which epoch's work or stake a credit pays for is not verified here: the two-epoch lag used below is taken from the earlier study's fit, not from the contract code, and I treat it as an assumption. The window is one epoch, and separately all epochs 3 to 10. Bradbury has no delegated stake (0 GEN in the [three-deployments](../three-deployments/) snapshot), so the validator and its stake pool are the same thing here and the 75% and 15% parts of the docs' split land on the same address.

**Deriving the reward.** The input file gives each of 48 validators' stake after the prime of epochs 3 to 10, rebuilt in the earlier study from deposit, reward and slash events. The per-validator reward events themselves were not saved in the repository, so I recover them by differencing: for epochs 4 to 10, reward = stake(e) − stake(e − 1) + slash applied at e. A deposit, a withdrawal or a missed slash inside the same step would be miscounted as a reward or would hide one, and the checks below are there to catch that. The reconstruction is valid only if every other movement of stake is excluded or reconciled. Reconciled: deposits (against the deposit-event total, check 2), slashes (added back from the earlier study's list of twelve), and the one exit (42,500 GEN, in check 2). Not reconcilable from the files I have: delegation changes, where the snapshot shows zero delegated stake on Bradbury, and any other kind of credit to stake, of which none is known. Three choices are mine:

- A step from zero stake to a positive stake is a join deposit, not a reward.
- For epoch 3 there is no earlier stake in the file. Seven Labs-named validators stand at 181,690 GEN. The earlier study's data file records deposits of 42,000 + 58,000 GEN and an 81,690 GEN epoch-3 reward for one of them, and its text says all eleven Labs-named validators deposited 100,000. I take 100,000 as the deposit of each of the seven. Two things support this: 7 × 81,690 equals the epoch-3 pool exactly, and the deposit total in check 2 balances only if the eleven deposited 1,100,000 between them.
- A positive change under 1,500 GEN is read as a deposit. The threshold is a judgement call, chosen because the equal per-validator part of the reward alone is more than 3,000 GEN. This applies to two changes on one validator, of 3 and 1,008 GEN ([small_changes_not_counted.csv](data/small_changes_not_counted.csv)).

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

**Check 2: deposits.** This uses a number my derivation does not otherwise touch. The earlier study counted 2,976,513 GEN of deposit events on Bradbury. My reading implies 1,100,000 (eleven Labs-named validators at 100,000 each), 1,833,002 (the first recorded stake of the other 37), 1,011 (the two small changes) and 42,500 (the one recorded exit, which I take to be the deposit of the 49th validator, the one not in the file). These sum to 2,976,513, a difference of 0 ([deposit_check.csv](data/deposit_check.csv)). It is a check on totals, so offsetting errors remain possible (a missed deposit cancelled by an overstated one would pass). Short of that, it leaves no room for an uncounted top-up by a validator that was already earning.

**Check 3: the rule.** The derived rewards of epochs 5 to 10 fit flat + c·√(stake two epochs earlier) with a largest relative error of 0.3% and a flat part of 16.6% to 16.9% of the pool ([formula_check.csv](data/formula_check.csv)), which is the rule the [stake-economics](../stake-economics/) study established.

### (a) How evenly one epoch's pool is divided

Among earners, per epoch ([inequality_by_epoch.csv](data/inequality_by_epoch.csv)):

| Epoch | Earners | Smallest / median / largest (GEN) | Gini among earners | Top-decile share (validators) | Equal-split share | Nakamoto count |
|---:|---:|---|---:|---:|---:|---:|
| 3 | 7 | 81,690 / 81,690 / 81,690 | 0 | – | – | 4 |
| 4 | 7 | 81,689 / 81,689 / 81,689 | 0 | – | – | 4 |
| 5 | 37 | 19,049 / 20,425 / 35,364 | 0.120 | 16.1% (4) | 10.8% | 16 |
| 6 | 45 | 15,419 / 16,528 / 33,716 | 0.145 | 19.1% (5) | 11.1% | 18 |
| 7 | 46 | 13,900 / 17,059 / 31,759 | 0.136 | 17.9% (5) | 10.9% | 19 |
| 8 | 46 | 14,066 / 17,511 / 31,132 | 0.124 | 17.3% (5) | 10.9% | 20 |
| 9 | 46 | 12,340 / 17,423 / 29,826 | 0.118 | 16.9% (5) | 10.9% | 20 |
| 10 | 47 | 11,477 / 17,335 / 28,760 | 0.116 | 16.3% (5) | 10.6% | 20 |

**Which population.** The number of earners changes from epoch to epoch, so a Gini over earners compares different sets of validators. The headline figure in this report is the Gini among that epoch's earners. Beside it, the same index on two other populations:

| Epoch | Gini among earners (headline) | Earners | Gini over every validator with stake, non-earners counted as zero | Validators with stake | Gini over the fixed set of 37 that earned in every epoch 5 to 10 |
|---:|---:|---:|---:|---:|---:|
| 3 | 0 | 7 | 0.841 | 44 | – |
| 4 | 0 | 7 | 0.848 | 46 | – |
| 5 | 0.120 | 37 | 0.307 | 47 | 0.120 |
| 6 | 0.145 | 45 | 0.181 | 47 | 0.153 |
| 7 | 0.136 | 46 | 0.172 | 48 | 0.131 |
| 8 | 0.124 | 46 | 0.161 | 48 | 0.120 |
| 9 | 0.118 | 46 | 0.155 | 48 | 0.111 |
| 10 | 0.116 | 47 | 0.134 | 48 | 0.104 |

All three fall from epoch 6 to epoch 10. The fixed set is the cleanest comparison across epochs, since its membership does not change; it rose from epoch 5 to 6 and has fallen each epoch since. A Gini of zero in epochs 3 and 4 describes the seven earners only; counting the 37 and 39 validators that had stake and were not yet earning, it is 0.84 and 0.85.

The ratio of the largest to the smallest reward rose from 1.86 to 2.51 over epochs 5 to 10 while the Gini fell. In epochs 8, 9 and 10 the smallest reward belongs to the validator that most recently started earning, whose base is a first deposit; the body of the distribution was converging.

**Sensitivity to membership.** Resampling the 47 validators with replacement (10,000 resamples, seed 20261203) gives a range of 0.077 to 0.143 for the epoch-10 Gini ([gini_bootstrap.csv](data/gini_bootstrap.csv)). The 47 are a census, not a sample, so this is not a confidence interval and carries no sampling error. Treating the census as if it were a sample is only a way to show how much the index depends on which validators are included.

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

The two counterfactual columns are computed, not observed. They are a static reweighting of one epoch: the same pool redivided over the stakes that actually existed. They do not predict what the Gini would be under another rule, because stakes, entry and behaviour would all have differed. Within that limit, at epoch 10 square-root weighting accounts for the step from 0.290 to 0.139 and the equal per-validator part for the step to 0.116. The Gini of stake fell from 0.350 at epoch 5 to 0.263 at epoch 10, which is consistent with the flatter division feeding back into stake, since rewards are added to it; I have not separated that effect from entries, the exit and slashes over the same epochs. The setting Fanti et al. model is a different one (section 3).

### (c) The cumulative view, by cohort

A cumulative total mixes two things: how unevenly an epoch's pool is divided, and how many epochs a validator has been in the set. So the primary comparison is per eligible epoch and per unit of stake, by cohort; cumulative totals come second. An epoch counts as eligible for a validator from its first reward onward ([cohorts_at_latest_epoch.csv](data/cohorts_at_latest_epoch.csv)):

| Cohort | Validators | Eligible epochs (median) | Median reward per eligible epoch, all epochs (GEN) | Same, epochs 5 to 10 only (GEN) | Median return per epoch at epoch 10 | Share of cumulative rewards |
|---|---:|---:|---:|---:|---:|---:|
| Launch cohort (first reward at epoch 3) | 7 | 8 | 44,201 | 31,705 | 7.3% | 38.4% |
| First reward at epoch 5 | 30 | 6 | 17,713 | 17,713 | 14.3% | 50.6% |
| First reward at epoch 6 or later | 10 | 5 | 14,880 | 14,880 | 17.5% | 10.3% |

Per eligible epoch the launch cohort's median is 2.5 times that of the epoch-5 cohort over all epochs and 1.8 times over epochs 5 to 10, when everyone was earning; the remaining gap is its larger stake, on which it earns the lowest rate of the three (section e). The cumulative share of 38.4% is larger than either because it also counts two more epochs.

**Cumulative totals (secondary).** Summing each validator's rewards over epochs 3 to 10 ([cumulative_by_validator.csv](data/cumulative_by_validator.csv), [lorenz.csv](data/lorenz.csv)): 48 recipients, 6,455,382 GEN, Gini 0.303, top five 27.4%, largest 353,936 GEN against a median of 106,281 (3.3 times). Grouped by the epoch of a validator's first reward ([cohorts_by_first_reward_epoch.csv](data/cohorts_by_first_reward_epoch.csv)):

| First reward at epoch | Validators | Share of validators | Share of all rewards | Median cumulative reward (GEN) |
|---:|---:|---:|---:|---:|
| 3 (launch cohort) | 7 | 14.6% | 38.4% | 353,611 |
| 5 | 30 | 62.5% | 50.6% | 106,281 |
| 6 | 8 | 16.7% | 9.6% | 74,896 |
| 7 | 1 | 2.1% | 0.9% | 57,948 |
| 9 | 1 | 2.1% | 0.4% | 23,916 |
| 10 | 1 | 2.1% | 0.2% | 11,477 |

Epochs 3 and 4 distributed 1,143,653 GEN, 17.7% of the total, to seven validators at 81,690 GEN each per epoch. From epoch 5 the pool was about 880,000 GEN shared among 37 to 47. The per-epoch Gini of 0.116 and the cumulative Gini of 0.303 describe the same network. The difference has two sources: the window, as in Lin et al., and the change of regime between epochs 3 and 4, with seven earners, and epochs 5 to 10, with 37 to 47.

A network's first validators earning alone during bootstrap is how every staged launch works: someone has to run the network before others can join it, and the two-epoch activation delay in the docs applies to every joiner alike. The per-epoch division has converged since. At epoch 10 ([cohorts_at_latest_epoch.csv](data/cohorts_at_latest_epoch.csv)) the launch cohort was 14.9% of earners and received 22.8% of the pool, the epoch-5 cohort was 63.8% and received 60.0%, and the ten later joiners were 21.3% and received 17.2%, while the Gini among earners fell from 0.145 at epoch 6 to 0.116. The sensitivity range for the cumulative Gini, read as in section (a), is 0.203 to 0.361.

**Secondary cut: by name.** The seven launch-cohort validators are all Labs-named, and four more Labs-named validators first earned at epoch 5, having been banned for epochs 2 and 3. Taken together, the 11 Labs-named validators (grouped by name, not by verified ownership) received 40.5% of the pool at epoch 5, then 36.6%, 34.9%, 34.0%, 33.3% and 32.3% at epoch 10, and 46.7% of cumulative rewards. At epoch 10 they are 23.4% of earners and hold 43.8% of stake, so their share of rewards is below their share of stake, which is the square-root rule at work. The name grouping says nothing about who operates a validator.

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

Reward divided by the stake the rule is assumed to use, the stake two epochs earlier. At epoch 10, by cohort ([cohorts_at_latest_epoch.csv](data/cohorts_at_latest_epoch.csv)):

| Cohort | Validators | Median stake two epochs earlier (GEN) | Median reward (GEN) | Median return per epoch |
|---|---:|---:|---:|---:|
| Launch cohort (first reward at epoch 3) | 7 | 394,118 | 28,719 | 7.3% |
| First reward at epoch 5 | 30 | 121,523 | 17,335 | 14.3% |
| First reward at epoch 6 or later | 10 | 86,575 | 15,118 | 17.5% |

The gap between 7.3% and 14.3% is arithmetic, not a difference in treatment. The launch cohort's median stake is 3.2 times that of the epoch-5 cohort. The square root of 3.2 is 1.8, and with the equal per-validator part added the reward is 1.66 times as large (28,719 against 17,335). A reward 1.66 times as large on a stake 3.2 times as large is a return about half as high. This is the rule working as documented: a larger stake earns more GEN and a lower rate, which compresses concentration over time, and I count it as a point in the design's favour.

The same thing by name group and over time ([yield_by_epoch_group.csv](data/yield_by_epoch_group.csv)): the median return of the 11 Labs-named validators (grouped by name, not by verified ownership) was 19.5% at epoch 5, 10.7% at epoch 7 and 7.3% at epoch 10 (median stake two epochs earlier 181,690, 297,667 and 394,118 GEN); for the other validators it was 40.9%, 24.2% and 14.3% (50,000, 70,425 and 121,107 GEN).

These are per-epoch rates on a testnet whose pool is about 9% of total stake per epoch. They say nothing about a mainnet yield. What carries over is the shape: under a flat-plus-square-root rule the return falls as stake grows, and it falls for everyone as rewards accumulate, since the pool stays near 880,000 GEN while total stake rises.

### (f) Covering a cost: a ratio, not a price

Whether a validator covers its operating cost depends on the reward in GEN, a GEN price and the cost. Only the first is observed. Testnet GEN has no price, the rewards are credited to locked stake and cannot be spent, and the testnet's issuance is a test setting. So I state no price, no cost figure and no threshold in money. An earlier draft printed a per-GEN figure under an assumed cost; I removed it because such a number can be quoted without its assumptions.

"Covering a cost" here means operating cost only. It is not profitability: it leaves out the cost of the capital held as stake, the fact that stake and rewards are locked, the risk of slashing, and taxes.

What can be said without a price is a ratio. A validator that receives share s of the validator pool covers a cost C when the pool is worth C ÷ s over the same period. The ratio does not depend on the testnet's token amounts or on the epoch length ([breakeven.csv](data/breakeven.csv)):

| Validator profile (epoch 10) | Reward per epoch (GEN) | Share of pool | Pool value needed, as a multiple of this validator's own cost |
|---|---:|---:|---:|
| Smallest reward | 11,477 | 1.30% | 77.0 |
| Median reward | 17,335 | 1.96% | 51.0 |
| Largest reward | 28,760 | 3.26% | 30.7 |

Read the other way: the median validator covers its cost as long as that cost is below 1.96% of the pool's value. With 47 earners an equal split would give 2.13% each, a multiple of 47. The ratio depends on today's division of the pool, which will change as validators join.

**The work behind the cost.** Cost itself is not measured in this repository: neither hosting nor LLM spend per vote. What is observed is the workload. In the full epochs 5 to 9, a validator outside the Labs-named group sat in a median of 54 five-validator committees per epoch (10th to 90th percentile 44 to 65, 165 validator-epochs), and a Labs-named validator (again a grouping by name, not verified ownership) in a median of 97, the larger stakes being drawn more often. If epochs last one day, which is the contract's minimum and an assumption here since epoch timestamps are not in the repository, 54 per epoch is about 1,644 seats a month. Seats are not all of the work, since leader and appeal duties are not counted.

### (g) Fees next to inflation

The [fee-split](../fee-split/) study reads the settlement event as showing that all 4,986 settled Bradbury transactions together cost their senders 0.0861 GEN across every fee bucket. Validators' part cannot exceed that. Inflation rewards over epochs 3 to 10 were 6,455,389 GEN. The ratio is at most 1.3 × 10⁻⁸. Per-validator fee payouts are not in the repository's data files, so I do not report a fee distribution. As a proxy, fee units are paid per seat, and the Gini of five-validator seats across the 47 validators seated in epoch 9 is 0.156; fee income, if it had value, would be divided somewhat less evenly than the inflation reward of the same epoch (0.118), because seats follow √stake with no equal part. That comparison is an inference from the seat counts.

## 3. Where GenLayer differs

- **Rewards are computed, not won.** In the Ethereum and Bitcoin studies a recipient's income depends on being drawn to propose a block, so it has a random part, and Fanti et al. model how much a party's share can vary when rewards from such a draw are added to stake. On Bradbury the inflation reward is a function of stake two epochs earlier: 0.3% is the largest error of that fit in any epoch. There is no lottery in it, so the spread their model studies does not arise for this income. Their paper and this one are about different settings, and I draw no comparison of results. The random part of a GenLayer validator's income is the fee side, which follows seats, and on Bradbury it currently amounts to under 0.1 GEN in total.
- **The rule is sublinear by design.** In the period those studies cover, Ethereum paid each 32-ETH validator the same expected amount, so inequality in expected income appears there only when validators are grouped by operator. GenLayer pays one validator of any size, with an equal part and a √stake part, so the validator-level Gini of 0.116 already includes large and small stakes. The other side of that design is that one operator with several validators earns more than with one, which my [stake-economics](../stake-economics/) and [committee-capture](../committee-capture/) studies cover. A validator-level Gini does not see it.
- **Entry timing dominates.** The published studies look at networks years after launch. Bradbury is in its second week, and 17.7% of everything distributed went out in two epochs with seven earners. The cumulative figures here measure launch order more than they measure the rule, and they say nothing about the conduct of the validators that were running first.
- **Income is credited to locked stake.** The reward raises the validator's stake and its future weight; the economic-model page gives an unbonding period of 7 epochs. An Ethereum-style comparison of income with running cost assumes income can be spent. Here a reward is an accrued claim on locked stake, not a cash flow, which is one more reason this report gives a ratio and no price.
- **Cost has a per-vote part.** A validator on a deterministic chain has a nearly fixed cost. A GenLayer validator calls an LLM for the votes that need one, so cost rises with seats, and seats rise with √stake. Larger validators therefore have both more income and more cost; I could not measure the second.
- **No delegation on Bradbury.** The docs' weight formula counts self-stake at 0.6 and delegated stake at 0.4. With no delegated stake, this study cannot say how rewards divide between an owner and delegators.

## 4. Recommendations

For operators:

1. **Plan for two epochs without a reward after joining.** All four joins visible in the data waited two epochs, and 17 of the 19 unrewarded validator-epochs in epochs 5 to 10 were waits of this kind. This matches the documented activation delay.
2. **Hold a margin above the minimum stake.** Three strikes in an epoch cost 2.4% of self-stake, so a validator needs about 43,033 GEN (42,000 ÷ 0.976) to stay at the minimum afterwards. The one validator that joined at 42,001 GEN was banned, spent two epochs below the minimum after the slash, and ended 88,931 GEN behind validators that joined with 42,000. About 34,468 GEN of that falls in the epochs the ban explains; I attribute 49,345 GEN to the time below the minimum, as an inference from one case (section 2d).
3. **Think in share of the pool, not in yield.** The median validator's share is 1.96%, so it covers its cost when the pool is worth 51 times that cost. Per-epoch returns of 7% to 14% are testnet settings and will not carry to a network with a real price.

Things that would help operators plan (questions and suggestions for the GenLayer team):

4. **Could the inflation schedule be published in numbers?** The economic-model page describes a "configured bootstrap rate" and a "configured floor". With the values, an operator holding the median 1.96% share could work out its own position from the pool's size alone.
5. **Could the portal show reward per validator per epoch, with the window stated?** The same network gives a Gini of 0.116 over one epoch and 0.303 over eight. Showing the per-epoch figure beside the cumulative one would let readers see the convergence for themselves.
6. **A question about the first epochs of a future launch.** Epochs 3 and 4 credited 81,690 GEN per epoch to each of seven validators; from epoch 5 the median was between 16,528 and 20,425. Would it be worth scaling the pool with the number of active validators while a network fills up? The launch cohort's 38.4% cumulative share would likely have been smaller, but I have not modelled the incentives: a large early pool may be exactly what rewards running a network before others arrive, and on a testnet the question is low-stakes.
7. **A question about a slash that takes a validator just under the minimum.** One validator here was under the 42,000 GEN minimum for two epochs after a 1,008 GEN slash on a 42,001 GEN stake, and went three reward epochs (worth 49,345 GEN to comparable validators) without a reward after its ban ended. If the cause was the minimum and not an offline node, which this data cannot settle, would a short grace period pending a top-up fit the design? One case cannot show how often this would arise. A line in the operator docs advising a margin above the minimum would help either way.
8. **A question about testing fee income.** Fees total 0.086 GEN against 6.46 million GEN of inflation, so validator income on Bradbury is inflation alone, as expected on a testnet with near-zero fee prices. If fees are meant to carry more of validator income later, a non-zero time-unit price on a test deployment would let the community measure that side of the model too.

## How this was reviewed

I had this study checked by an independent adversarial reviewer that did not write it (December 3, 2026). What the reviewer did:

- **Re-ran the code.** `earnings.py` was run from a scratch copy of the repository inputs; all 14 output files were byte-identical to `data/`. Every number in this README was then checked against `data/`; the only figures not in the data files were ones quoted from the papers or from earlier studies, and plain roundings.
- **Recomputed independently.** With its own code (pairwise Gini, not this script's formula) from `bradbury_epochs.json` and the slash list: 47 rewards at epoch 10 summing to 883,365 GEN against a pool of 883,369; Gini 0.1157 at epoch 10 and 0.3029 cumulative; top-five share 16.27%; share of the seven earliest earners 38.36%; Labs-named share 32.27% at epoch 10 and 46.73% cumulative; median validator's share of the pool 1.96%; counterfactual Ginis 0.2898 (proportional) and 0.1388 (square root). All agree with the figures here.
- **Opened the sources.** In Yan et al. it confirmed the dates, the Gini formula, "Gini index being below 0.2" for total, attestation and proposer rewards, and 1,660.1 ETH a day. In Lin et al. it confirmed the block counts, the 51% definition and the six sliding-window averages. On the two GenLayer docs pages it confirmed every split, parameter and quotation used here. For Fanti et al. and Grandjean et al. it confirmed the abstracts only.

Changes made because of the review:

- The per-epoch reconciliation is now described as what it is: a check on my differencing, not independent evidence, because the stake series and the pool come from the same reward events.
- Added a deposit check against a total the derivation does not use (2,976,513 GEN, difference 0), which supports the 100,000 GEN deposits at epoch 3 and the two small changes read as deposits.
- The minimum-stake case no longer attributes the whole 88,931 GEN to falling below the minimum. It is split into 34,468 (explained by the ban), 49,345 (my inference: below the minimum) and 5,118 (smaller base), with an offline node named as a competing explanation. "88 times the slash" became "about 49 times" for the inferred part. Recommendations 2 and 7 were reworded to match.
- The two unrewarded epochs of the other slashed validator are now attributed to its recorded ban, not to the slashes.
- One epoch a day is stated as an assumption wherever it is used.
- Added statements that the early earners' share reflects launch order and the activation delay, not conduct, and that the Labs-named grouping is descriptive.
- Softened "an index is meaningless without its window", "worth nothing" and the title; noted that the counterfactual Ginis are static.
- Defined seat, strike, slash, ban, minimum stake, Nakamoto count and the two senses of "bootstrap".
- `earnings.py`: added the deposit check, the split of the minimum-stake shortfall, a ban flag in `stake_without_reward.csv`, and a separate class for an unexplained decrease in stake (none occurs).

Gemini review (December 3, 2026, given the full text): applied the following.

- Removed every money figure for GEN: the per-GEN threshold, the pool value in dollars and the assumed monthly costs are gone from the title, lead, summary, section 2f and the data files. The section now gives a unit-free ratio (pool value needed = 51 times the median validator's own cost).
- Cohorts are presented by first-reward epoch (launch cohort and later cohorts); the name-group comparison moved out of the lead and summary into section 2c as a secondary cut.
- Added that first validators earning alone during bootstrap is how a staged launch works, with the per-epoch convergence (0.145 to 0.116) and the launch cohort's epoch-10 share (22.8%).
- The 7.3% against 14.3% return is now explained as square-root arithmetic on a larger stake, the rule working as documented.
- Recommendations 4 to 8 are written as questions and suggestions, each tied to a number.
- The epoch a credit pays for is stated as unverified and the two-epoch lag as an assumption; the 1,500 GEN threshold as a judgement call; offsetting errors in the deposit total as possible.
- Ginis are shown side by side for three populations (earners, every validator with stake, a fixed set of 37), and the headline is stated to be earners only.
- The resampling range is described as a sensitivity to membership on a census, not a confidence interval.
- Softened the causal sentences: the 0.290, 0.139, 0.116 chain is a static reweighting; the fall in the stake Gini is "consistent with" feedback; the 0.116 against 0.303 difference is window plus the regime change after epoch 4; the early-pool counterfactual is "would likely have been smaller, incentives not modelled".
- Fanti et al. is described only as far as I read it and as a different setting; the Yan et al. Gini is stated to cover total, attestation and proposer rewards on the consensus layer.
- Defined prime, committee, leader, appeal, burn, unbonding and launch cohort, and explained why the top five is the top decile.

Not adopted: dropping the resampling range altogether. I kept it, relabelled, because it shows how far the index moves with membership.

ChatGPT review (December 3, 2026, opened the raw README): all six points applied, none rejected.

- Stated which stake movements the reward reconstruction reconciles (deposits, slashes, the one exit) and which it cannot (delegation changes, with zero delegated stake observed; other credits, none known).
- The headline Gini is labelled as covering validators with a reward above zero, in the lead, the summary table and section 2a, beside the all-staked and fixed-set figures.
- Reward per eligible epoch and per-epoch return by cohort are now the primary comparison in section 2c; cumulative totals are secondary.
- The cost ratio is described as operating-cost coverage, not profitability, excluding capital cost, liquidity constraints, slashing risk and taxes.
- "Divided fairly evenly" became "measured inequality is low (Gini 0.116)".
- "Grouped by name, not by verified ownership" now accompanies each use of the Labs-named group.

## Limits

- **One deployment, eight epochs, a testnet.** Every number is Bradbury's, from epochs 3 to 10, a little over a week of operation. The retired deployment is left out because per-validator rewards per epoch for it are not in the repository, and its stake was 96.5% delegated, which is a different problem.
- **No price, no measured cost, and not profitability.** Testnet GEN has no price and I state none. The ratio covers operating cost only and excludes capital cost, liquidity constraints, slashing risk and taxes. Section 2f gives only the ratio between the pool's value and one validator's cost, which depends on today's division of the pool.
- **Rewards are derived, not read.** They are differences of rounded stakes plus slashes, taken from a stake series that the earlier study built from the reward events themselves. The per-epoch reconciliation (within 11 GEN) therefore checks my differencing and classification and is not an independent measurement. A deposit made by an already-earning validator in the same step as a reward would be counted as reward; the pool reconciliation and the deposit total together leave no room for one larger than a few GEN.
- **Epoch 3 rests on an assumption** that all seven validators at 181,690 GEN had deposited 100,000. The earlier study's data file shows this for one of them and its text states it for all eleven Labs-named validators. The reward sum matches the event pool exactly and the deposit total balances, but I have not seen the seven deposit events individually.
- **Two small stake changes are read as deposits.** The 1,500 GEN threshold is a judgement call, based on the flat part of any reward being more than 3,000 GEN. The two changes total 1,011 GEN, they fit the deposit total, and they do not move any index.
- **The file has 48 validators; the staking contract listed 49** in the [three-deployments](../three-deployments/) snapshot. The one not in the file cannot have received a material reward, given the reconciliation. The earlier study records one exit of 42,500 GEN, and the deposit total balances if that is the 49th validator's deposit; that identification is my inference.
- **Validators, not operators.** Grouping the 11 Labs-named validators is by name, not by verified ownership. Other operators may run more than one validator, which no index here detects.
- **The resampling ranges are not confidence intervals.** The validators are a census. The ranges only show sensitivity to which validators are included.
- **Fee income per validator is not measured.** The seat-based proxy ignores leader shares, appeals and burns.
- **"Reward credited at epoch e" is a bookkeeping date.** Which epoch's work or stake each prime pays for is not verified. The two-epoch lag is an assumption taken from the earlier study's fit, and every result that uses lagged stake (the reweighting in 2b, the returns in 2e) inherits it.
- **The reweighted Ginis are static.** They redivide one epoch's pool and predict nothing about behaviour under another rule. The fall in the stake Gini is not decomposed into the rule's feedback, entries, the exit and slashes.
- **Gini comparisons across epochs depend on the population.** The headline is earners only; section 2a gives the other two populations.
- **The minimum-stake case is one validator.** Its shortfall is split by epoch in section 2d, but the split between the ban and the time below the minimum rests on the pattern seen in five other bans, and I cannot exclude that the node was offline for reasons unrelated to its stake.

## What a fuller treatment would add

- Per-validator fee payouts from the payout events, to replace the seat proxy and give a full income figure once fees carry value.
- Epoch start timestamps, to replace the one-day assumption, and the contract's reward code, to settle which epoch each prime pays for.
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
