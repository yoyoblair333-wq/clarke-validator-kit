# Bradbury consensus in practice: 238 settled transactions, 1,196 validator seats

> **Correction, Dec 3:** what this report calls finality (creation to last vote, median 19 s) is time to *acceptance*. Finality is about 30.5 minutes because of the appeal window. See the [consensus-timing study](../consensus-timing/).

**An empirical look at how GenLayer's Bradbury testnet actually runs Optimistic Democracy: who gets selected, who leads, how validators vote, how long finality takes and who sends the traffic. Built from every consensus `finalize` call on chain 4221 between blocks 797,452 and 801,374 (2026-12-02 16:41 → 2026-12-03 01:34 UTC).**

Data: [`data/stats.json`](data/stats.json) (aggregates), [`data/validators.json`](data/validators.json) (per-validator table). Statistics: [`analyze.py`](analyze.py). The transactions are the same settlement set used in my [fee-simulator comparison](../gas-simulator-testnet/), decoded in the [Clarke Explorer](https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html).

> **Update (Dec 3):** two later studies refine this report. The [full-history study](../full-history/) shows leaders are chosen uniformly within the committee and that the same validators lead the timeout list over the whole history. The [stake-economics study](../stake-economics/) rebuilds stakes per epoch and confirms selection follows the on-chain β = 0.5; it also confirms the documented reward formula (flat share + √stake), so the splitting incentive below applies to rewards as well as seats.

---

## TL;DR

1. **Bradbury works.** All 238 transactions finalized; 233 (97.9%) ended `MAJORITY_AGREE` (230 in the first round, 3 after an appeal), and 96.1% of all validator votes were *agree*.
2. **Selection is not proportional to stake.** Seats track **roughly the square root of stake**. A linear-stake model is rejected (χ² = 76.0, df 46, p = 0.0035; still p = 0.024 after modelling 5 seats drawn without replacement). A √stake model fits well (p = 0.65). Validators with ~2.9× the stake got only ~2.0× the seats.
3. **This dilutes the largest holder.** The 11 *GenLayer Labs* validators hold 43.8% of stake but filled 36.6% of seats and 32.4% of leader slots. This is by design: GenLayer's staking docs give the weight as (0.6·self + 0.4·delegated)^0.5. This dataset is, as far as I know, the first on-chain confirmation that Bradbury actually runs it, and the first measurement of what it does to the biggest operator.
4. **Faults are concentrated.** 26 timeouts, 15 missed votes and 6 disagreements out of 1,196 seats. One validator (blockscope) timed out on **29% of its seats**; three others were between 13% and 23%.
5. **Finality is fast at the median and slow in the tail:** creation → last vote takes 19 s at the median, 73 s at p90 and up to 998 s.
6. **Traffic is narrow.** 26 senders; the top four sent **66%** of transactions. 57 deploys and 181 calls touched 62 contracts.
7. **Appeals are rare but real:** 3 transactions (1.3%) went to a second round with 7 validators each; all three then reached `MAJORITY_AGREE`.

---

## 1. Dataset

| | |
|---|---|
| Consensus contract | Bradbury ConsensusMain `0x0f4F…0926` |
| Blocks | 797,452 – 801,374 (~9 hours) |
| `finalize` calls | 477 (all Bradbury; none from Clarke or the third deployment) |
| GenLayer transactions | 238 |
| Validator seats (vote slots) | 1,196 (235 rounds × 5, 3 appeal rounds × 7) |
| Validator set | 49 registered, 47 ever seated; stakes from `getValidators` at epoch 10 |

For each transaction I read the consensus record (`getTransaction`): status, result, round, leader index, the round's validators and their votes, appeal bond, sender, recipient, type, and timestamps.

## 2. Outcomes

| Result | Txs | | Vote | Seats | Share |
|---|---:|---|---|---:|---:|
| MAJORITY_AGREE | 233 | | agree | 1,149 | 96.1% |
| IDLE | 3 | | timeout | 26 | 2.2% |
| NO_MAJORITY | 1 | | not voted | 15 | 1.3% |
| MAJORITY_TIMEOUT | 1 | | disagree | 6 | 0.5% |

Every transaction ended `FINALIZED`. The three `IDLE` results are the three whose leader never produced a result (`NOT_VOTED` execution). The 6 disagreements came from five different validators (no more than two each), so none points to a misconfigured node.

## 3. Validator selection: square root, not linear

Each round seats 5 validators. If seats were drawn in proportion to stake, a validator's expected seats would be `stake share × 1,196`. They aren't:

| Model for seat weight | χ² (df 46) | p | Verdict |
|---|---:|---:|---|
| Linear in stake | 76.0 | 0.0035 | rejected |
| Linear, 5 drawn without replacement (simulated) | 66.8 | 0.024 | rejected |
| **√stake** | **41.8** | **0.65** | **fits** |
| √stake, without replacement | 49.0 | 0.36 | fits |
| Equal for all | 181.7 | <0.0001 | rejected |

Concretely, the seven ~453k-GEN validators averaged **45 seats**; validators at ~140–200k GEN (about 2.9× less stake) averaged **22**. Linear selection predicts a 2.9× gap; √stake predicts 1.7×; the observed gap is **2.0×**.

Leader slots are too few (238) to tell the models apart: linear p = 0.07, √stake p = 0.94, equal p = 0.59. They point the same way, though: the GenLayer Labs validators led 32.4% of rounds against 43.8% of stake.

**Why it matters**
- An operator estimating rewards from stake share will **overestimate** for large stakes and **underestimate** for small ones.
- Sub-linear selection is a reasonable anti-concentration choice, but it also changes the security model: an attacker's seat share grows slower than their stake, while a Sybil who splits stake across many validators gains seats. Splitting 450k GEN into three 150k validators would, on this data, earn about **1.5× the seats** (3 × 22 vs 45).
- **It matches the documented design.** The [staking docs](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/staking) define validator weight as `(0.6·self + 0.4·delegated)^0.5`, and `genlayer-js` exposes `setValidatorWeightParams(alpha, beta)`. Every Bradbury validator here is self-staked only, so the formula reduces to √stake, which is exactly what fits. The docs don't discuss the Sybil consequence below.

## 4. Who misses votes

| Validator | Seats | Timeouts | Rate |
|---|---:|---:|---:|
| blockscope | 21 | 6 | **29%** |
| Nodes.Guru | 13 | 3 | 23% |
| Finoa Consensus Services | 20 | 4 | 20% |
| StakingCabin | 23 | 3 | 13% |
| RubyNodes | 31 | 3 | 10% |
| *all others* | 1,088 | 7 | 0.6% |

Five validators account for **19 of the 26 timeouts (73%)**. blockscope also missed two votes outright. With five seats per round, one timing-out validator costs a 20% chunk of the round's quorum; two in the same round leave the decision to three. The network finalised anyway, but this is where `MAJORITY_TIMEOUT` risk comes from.

Two registered validators were never seated: a 0-stake validator named "test", and an unnamed 83,419-GEN validator.

## 5. Timing

| Creation → last vote | Seconds |
|---|---:|
| p10 | 12 |
| median | 19 |
| p90 | 73 |
| max | 998 |

The median is fast enough for interactive dApps. The tail (p90 almost 4× the median, worst case 16½ minutes) is what front-ends should design for: show "accepted, finalising" states instead of spinners.

## 6. Traffic

- **57 deploys, 181 calls**, touching **62** distinct contracts.
- **26 senders.** The top five sent 50, 45, 31, 30 and 14 transactions. The top four together sent **156 of 238 (66%)**. Bradbury's load today is a handful of builders, not organic use, so performance under broad load is still untested.

## 7. Appeals

Three transactions went to a second round. Each appeal round seated **7** validators (5 + 2) and recorded an appeal bond of **1,400** (one) or **4,200** (two) in the consensus contract's own units. All three then reached `MAJORITY_AGREE` and finalised. At 1.3% of transactions, appeals are exercised often enough to be tested, rarely enough that their economics (see the fee simulator report) rest on very few samples.

## 8. Recommendations

**To GenLayer**
1. **Publish the live weight parameters.** The docs give α = 0.6 and β = 0.5 as defaults, and they're governance-configurable. Expose the current values with a view function (the newer ABI has `activeWeights()`, which reverts on all three deployments today), so reward calculators don't have to infer them from data like this.
2. **Address the Sybil incentive.** With β = 0.5, splitting stake across validators pays: on this data, three 150k validators earn about 1.5× the seats of one 450k validator. The docs present the damping as anti-concentration but don't mention this. A per-operator identity link, or a minimum stake high enough to make splitting expensive, would close it.
3. **Publish per-validator timeout rates.** A small set of nodes causes most timeouts; surfacing it lets operators fix their setups before it costs a round.

**To validators**
4. Watch your own timeout rate. Anything above a few percent is far outside the network norm (0.6%).
5. Model your expected selection on (0.6·self + 0.4·delegated)^0.5, not on raw stake share.

**To builders**
6. Design front-ends for a ~75-second p90 and occasional multi-minute finality.

---

## Method and reproduction

- Transactions: every `finalize` call to Bradbury's ConsensusMain in the block range, decoded with the [gas-simulator collector](../gas-simulator-testnet/collect.js); each GenLayer tx ID was then read with `getTransaction` through `genlayer-js` 2.2.0 (`testnetBradbury`).
- Stakes and monikers: `getValidators` on Bradbury staking `0xcE16…e346` at epoch 10 (via `clarkeExplorer.loadValidators('bradbury')` in the Explorer console).
- Leader: the validator at `leaderIndex` in the round's validator list.
- Tests: Pearson χ² of observed seats vs expected seats under each model, df = 46 (47 seated validators). "Without replacement" expectations come from 4,000 simulated draws of 5 distinct validators per round. Run `python3 analyze.py` to reproduce.

**Limits:** ~9 hours and 238 transactions is a small sample, especially for leader counts. Stakes are a snapshot and may have shifted during the window. Validator weight could depend on factors I can't see (e.g. a cap or reputation term); √stake is the best simple fit, not a confirmed formula.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
