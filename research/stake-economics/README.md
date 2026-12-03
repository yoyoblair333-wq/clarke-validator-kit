# The economics of GenLayer stake: inflation, slashing and selection, rebuilt from every staking event

**Abstract.** I decoded all 7,370 events emitted by the three staking contracts on chain 4221 and joined them to the chain's 738,244 consensus events. From that I rebuilt every Bradbury validator's stake at every epoch (the rebuild matches the live contract for every validator), then tested GenLayer's documented rules for selection, rewards, slashing and bans. Four results stand out:

1. Two thirds of all Bradbury stake is inflation rewards, not deposits, so stake mostly measures how long a validator has been earning.
2. Rewards scale with about the square root of stake, which makes splitting stake across validators directly profitable.
3. Slashing follows a precise on-chain schedule (0.8% and 2.4% of self-stake; 0.2% and 0.6% of delegated stake; two epochs later) that differs from the documented one.
4. Selection follows the configured `stake^0.5` once historical stakes are used, which corrects a claim in my earlier reports.

The report ends with a falsifiable prediction about three pending slashes.

Data: [`data/stats.json`](data/stats.json), [`data/bradbury_epochs.json`](data/bradbury_epochs.json). Code: [`collect.js`](collect.js), [`fit_lagged.py`](fit_lagged.py). Companion: the [full-history consensus study](../full-history/).

---

## 1. Questions

| # | Question | Answer |
|---|---|---|
| Q1 | Where does Bradbury's stake come from? | 68% is inflation rewards earned in eight days |
| Q2 | How do rewards depend on stake? | ∝ stake^0.44–0.46 (R² ≥ 0.95) |
| Q3 | Does selection follow the on-chain β = 0.5? | Yes, with stakes taken one epoch earlier (p = 0.85) |
| Q4 | What are the real slashing rates and timing? | 0.8% / 2.4% of self-stake, 0.2% / 0.6% of delegated stake, applied two epochs after the offence |
| Q5 | What triggers a ban, and for how long? | One idleness replacement; exactly two epochs (230 of 230 cases) |
| Q6 | What does a ban cost? | On Bradbury, about half of a validator's eventual stake |

## 2. Data and method

- **Staking events.** Every log from the three staking contracts, block 0 to 807,573: joins, deposits, exits, delegations, `ValidatorPrime` (per-epoch rewards), `ValidatorSlash`, `ValidatorBannedIdleness`, `EpochAdvance`, `InflationReceived`.
- **Stake reconstruction.** Stake(t) = deposits + validator rewards − slashes − exits up to t. For Bradbury this reproduces the live `getValidators` self-stake of every validator to the GEN. For the retired third deployment ("d3") self-stakes also reconcile, but delegated stakes do not, so d3 delegation figures are used only where a single event is exact.
- **Consensus join.** Ban events carry a transaction ID; unrevealed votes are commits with no matching reveal. Both were matched to the consensus log.
- **Selection model.** Each proposal seats 5 distinct validators with weight `stake[epoch − lag]^β`; expected seats by simulation; Pearson χ² summed over full epochs 5–9.

## 3. Q1: stake is mostly inflation

| Bradbury, Nov 25 – Dec 3 | GEN |
|---|---:|
| Deposited by validators | 2,976,513 |
| Validator rewards credited | 6,455,388 |
| Slashed | 12,571 |
| Live total stake | 9,376,830 |

- **68% of stake is rewards.** Every validator deposited between 42,000 and 100,000 GEN. Today's stakes range from 53,000 to 454,000 only because of what each has earned since.
- **The pool is fixed per epoch:** about 0.88M GEN to validators in each of epochs 5–10. The staking contract received 99.7M GEN up front for 100 "inflation epochs", so about 1.0M per epoch if it is released evenly.
- **Early epochs were enormous.** In epochs 3 and 4 only seven validators were earning; each received 81,690 GEN per epoch on a 100,000 deposit.

**Consequence.** On this testnet, stake rank is almost entirely seniority. Validators that joined two days late start with a permanent disadvantage that deposits of the same size can't close.

## 4. Q2: rewards grow with the square root of stake

Regressing log(reward) on log(stake before the reward), one point per validator:

| Epoch | Validators | Exponent | R² |
|---|---:|---:|---:|
| 6 | 45 | 0.446 | 0.953 |
| 7 | 46 | 0.459 | 0.995 |
| 8 | 46 | 0.457 | 1.000 |
| 9 | 46 | 0.440 | 0.994 |
| 10 | 47 | 0.436 | 0.994 |

Example, epoch 7:

| Validator | Stake before | Reward | Yield for the epoch |
|---|---:|---:|---:|
| GenLayer Labs 1 | 332,459 | 31,760 | 9.6% |
| GenLayer Labs 4 | 148,057 | 21,752 | 14.7% |
| 5ElementsNodes | 86,953 | 17,059 | 19.6% |

So rewards follow the *selection weight* (stake^0.5), not stake. Three consequences:

- **Yield falls with size.** A validator with a quarter of the stake earns about half the reward, which is twice the yield.
- **Stakes converge.** The largest-to-typical stake ratio fell from 5.3 at epoch 4 to 2.9 today with no new deposits.
- **Splitting pays, directly.** With reward ∝ stake^0.45, dividing a stake S among k validators multiplies total rewards by about k^0.55: **1.46× for two, 1.83× for three**. The 42,000 GEN minimum is the only brake. An operator holding 450,000 GEN earns more as ten minimum-size validators than as one. The docs present the damping as anti-concentration and don't discuss this.

## 5. Q3: selection matches β = 0.5 (a correction)

My full-history report fitted seats against *today's* stakes and found a best exponent of 0.60–0.65, with 0.5 fitting poorly. That was an artefact of stakes changing during the window. With reconstructed stakes:

| | β = 0.4 | β = 0.5 | β = 0.6 | β = 1.0 |
|---|---:|---:|---:|---:|
| Same-epoch stake (χ², df 225) | 320.4 | 235.6 (p = 0.30) | 248.3 (p = 0.14) | 1,268.7 |
| **Previous-epoch stake** (df 225) | 270.8 | **202.7 (p = 0.85)** | 240.8 (p = 0.22) | 1,516.5 |
| Stake two epochs back (df 221) | 303.5 | 236.9 (p = 0.22) | 302.2 (p = 0.0002) | 1,609.2 |

- **β = 0.5 is not rejected under any lag, and fits best with a one-epoch lag.** The contract does what `SetValidatorWeightParams` says.
- β = 0.4 and linear stake are rejected everywhere.
- The data mildly prefers weights computed from the previous epoch's stake. The docs say deposits activate after two epochs; rewards appear to count sooner.

The earlier finding that leaders are chosen uniformly within the committee does not depend on stakes and stands.

## 6. Q4 and Q5: the real slashing schedule

**All 12 Bradbury slashes:**

| Offence epoch | Validators | Amount (GEN) | Active self-stake | Rate | Cause in the logs |
|---|---|---:|---:|---:|---|
| 2 | Labs 4, 7, 8, 10 | 1,008 each | 42,000 | **2.4%** | Replaced for idleness → banned epochs 2–4 |
| 2 | Labs 3, 5, 9, 11 | 989.52 each | 123,690 | **0.8%** | Not found in consensus logs |
| 4 | Nodes.Guru | 1,008.02 | 42,001 | 2.4% | Replaced for idleness → banned epochs 4–6 |
| 6 | PathrockNetwork | 832.10 | 104,012 | 0.8% | Committed a vote, never revealed it |
| 7 | (no moniker) | 689.28 | 86,160 | 0.8% | Committed a vote, never revealed it |
| 8 | (no moniker) | 2,051.29 | 85,470 | 2.4% | Replaced for idleness → banned epochs 8–10 |

What the chain shows:

- **Two rates only.** 0.8% of active self-stake for an unrevealed vote; 2.4% (three times that) for an idleness replacement. The amounts match to the cent.
- **Two-epoch delay.** An offence in epoch *e* is executed in the first blocks of epoch *e + 2*: 12 of 12 on Bradbury and 104 of 117 on d3 (the other 13 ran 3–7 epochs late, when the validator was next primed).
- **Bans last exactly two epochs:** 6 of 6 on Bradbury, 224 of 224 on d3.
- **One strike is enough.** On Bradbury, each of the 6 bans follows a single `ValidatorReplaced` or `ActivatorReplaced` event in the named transaction, with the quarantine and the 2.4% slash. The docs describe a ban after three strikes in an epoch; on chain, one idleness event carries the weight of three.
- **"Active" stake.** The epoch-2 slashes were computed on stake that excluded a 58,000 GEN deposit made during epoch 2, consistent with the two-epoch deposit activation.

**The 80/20 rule is a rate split, not an amount split.** The docs say slashes take 80% from self-stake and 20% from delegated stake. On d3, where validators have delegators:

| Validator's rate on self-stake | Delegators' rate on delegated stake | Cases that reconcile exactly |
|---|---|---:|
| 0.8% | 0.2% | 5 |
| 2.4% | 0.6% | 6 |

Example: Brightlystake, epoch 4: 581.13 GEN from the validator (0.8% of its self-stake) and 95.02 GEN from delegators (0.2% of 47,508 delegated). So the headline penalty is 1% or 3%, of which the validator's own stake bears 0.8 or 2.4 points and delegators 0.2 or 0.6. **A validator with no delegators pays 20% less than the headline rate**, because nobody pays the delegator share.

**d3 in total:** 117 slashes took 375,019 GEN from validators and 66,371 GEN from delegators. 114 of the 117 are whole multiples of 0.8% of self-stake (63 at 0.8%, 11 at 1.6%, 32 at 2.4%, 8 higher). Against that, d3 has about 1,460 commits without a reveal. Penalties were applied per validator per epoch, not per missed reveal, so repeat offenders within an epoch paid no more.

## 7. Q6: what a ban cost

GenLayer Labs 4, 7, 8 and 10 were replaced for idleness within the first 1,300 blocks of Bradbury and banned for epochs 2–4. They deposited the same 100,000 GEN as their seven siblings.

| | Labs 1 (never banned) | Labs 4 (banned epochs 2–4) |
|---|---:|---:|
| Rewards, epochs 3 and 4 | 163,379 | 0 |
| Slash | 0 | 1,008 |
| Stake today | 453,936 | 234,016 |
| Seats in the stable window | 485 | 306 |

A two-epoch ban at launch left these validators with **48% less stake and about a third fewer seats, permanently**, because the missed rewards were the largest the network will ever pay. The nominal penalty (1,008 GEN) is 0.5% of the real cost (about 220,000 GEN). Anyone modelling validator risk from the slashing rate alone is off by two orders of magnitude.

## 8. Epoch and inflation anomalies on the retired deployment

- **An epoch that lasted two weeks.** d3's epoch 25 began at block 446,826 and epoch 26 at block 736,562. During that time (the leader-timeout storm described in the full-history study) no epoch advanced, so no rewards were primed and no pending slash executed. Earlier, epochs 7–17 each lasted only 2,200–5,000 blocks.
- **1.6 billion GEN of inflation.** d3's staking contract logged ten `InflationReceived` events totalling 1,596.5M GEN. Eight of them, 1,567M GEN, arrived between blocks 370,428 and 387,283, each covering 250 "inflation epochs". Its inflation-epoch counter reached 1,854 while its consensus epoch was 23. Validators' recorded rewards on d3 total 17.1M GEN. I can't tell from events alone where the rest sits; it is worth an explanation, because the same mechanism exists on Bradbury (100 inflation epochs pre-funded) and Clarke (15).

## 9. A prediction that can be checked

In epoch 10, three validators committed a vote on transaction `0x0d720050…` (blocks 804,956–804,961) and had not revealed it when I scanned. If the schedule above is right, **when epoch 12 begins each will be slashed 0.8% of its active self-stake**:

| Validator | Stake at scan | Predicted slash (GEN) |
|---|---:|---:|
| GenLayer Labs 11 | 452,621 | ≈ 3,600 |
| GenLayer Labs 10 | 234,016 | ≈ 1,900 |
| FairStaking | 190,078 | ≈ 1,500 |

The exact figure depends on which stake snapshot counts as active. If no slash appears, or the rate differs, the model in section 6 is wrong and I will say so here.

## 10. Recommendations

1. **Publish the real slashing schedule:** 0.8% / 2.4% on self-stake, 0.2% / 0.6% on delegated stake, executed two epochs later, one idleness event = ban. Today's docs give 1%, 5% and "three strikes".
2. **Decide whether validators without delegators should pay less.** As built, the delegator share of a penalty is simply not collected.
3. **Address reward-splitting.** With rewards ∝ √stake, splitting is the rational strategy. Options: reward by stake but select by √stake; or cap validators per operator.
4. **Rethink launch-epoch rewards.** A ban in the first two epochs cost half a validator's eventual stake. Either ramp rewards up, or delay inflation until the set is complete.
5. **Scale non-reveal penalties with the number of offences,** or document that they are per epoch.
6. **Explain the inflation pre-funding** and the 1.6B GEN received by the retired deployment's staking contract.
7. **Expose historical stake** (a view by epoch), so operators and auditors don't have to replay events to check selection.

## 11. Threats to validity

- **Short history.** Bradbury has ten epochs. The reward exponent is stable across five of them, but long-run behaviour is unknown.
- **Cause labels are inferred.** "Unrevealed vote → 0.8%" rests on two matched cases plus the d3 pattern; four epoch-2 slashes have no cause I can find.
- **d3 delegation.** Delegated stakes didn't reconcile with the live contract, so delegator results rest on 11 exact cases.
- **Selection fit.** Validator-epochs with fewer than 15 seats (bans, late joins) were excluded, which slightly favours any smooth model.
- **Testnet parameters.** A validator pool of about 9% of total stake per epoch is a testnet setting. The structure (√stake rewards, rate split, delays) is what should carry to mainnet, not the magnitudes.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
