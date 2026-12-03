# GenLayer's economic model, verified on chain to four digits, and what it implies

> **Scope note, Dec 3:** this report covers the deployments I knew about when I wrote it. A later scan found 17 staking contracts on chain 4221, not three. See the [chain census](../chain-census/).

**Abstract.** I decoded all 7,370 events emitted by the three staking contracts on chain 4221, joined them to the chain's 738,244 consensus events, and rebuilt every Bradbury validator's stake at every epoch (the rebuild matches the live contract for every validator). I then tested the rules in GenLayer's economic-model, staking and slashing docs.

**The contracts do what the docs say, with remarkable precision:**
- Inflation rewards are a flat share per validator plus a share proportional to √(stake two epochs earlier); that formula reproduces every validator's reward to within 0.3%.
- Slashes are the documented 1% split 80/20, applied two epochs later.
- Bans last two epochs.
- Selection is consistent with the on-chain β = 0.5.

**The implications are not in the docs:**
- 69% of Bradbury's stake is inflation, so stake mostly measures seniority.
- An early ban cost about 220 times its nominal fine.
- Splitting a stake raises rewards by about 1.5× (two validators) to 1.8× (three).
- No stake pool ever pays the headline 1% penalty.

The report ends with open questions and a falsifiable prediction.

Data: [`data/stats.json`](data/stats.json), [`data/bradbury_epochs.json`](data/bradbury_epochs.json). Code: [`collect.js`](collect.js), [`fit_rewards.py`](fit_rewards.py), [`fit_lagged.py`](fit_lagged.py). Companion: the [full-history consensus study](../full-history/).

*An earlier draft of this report presented the reward and slashing rules as differing from the docs. An independent review showed they match `economic-model.mdx` and `slashing.mdx`; this version is corrected.*

---

## 1. What was tested

| Documented rule | Result on chain | |
|---|---|---|
| Inflation: 75% to stake pools by selection weight, 15% to validator owners, 10% to developers | Reward = flat amount + c·√(stake two epochs earlier). Flat part = 16.5–16.9% of the validator pool (15/90 = 16.7%). Max error 0.01–0.3% in five of six epochs | ✓ |
| Deposits activate two epochs later | Rewards follow stake two epochs back; seat data is consistent | ✓ |
| Selection weight = stake^0.5 (self-staked validators) | β = 0.5 not rejected under any lag (best p = 0.85); 0.4 and linear rejected; 0.6 not excluded | ✓ |
| Idleness or non-reveal: 1% of stake, 80% from self-stake, 20% from delegated | Validator pays 0.8% of self-stake, delegators 0.2% of delegated stake, to the cent | ✓ |
| Three strikes in an epoch → ban for that epoch and the next | Bans are exactly two epochs (230 of 230); banned validators pay 2.4% = 3 × 0.8% | ✓ |
| Two-epoch delay before a slash is enforced | 12 of 12 on Bradbury; 104 of 117 on the retired deployment (rest later, at the next prime) | ✓ |

## 2. Data and method

- **Staking events.** Every log from the three staking contracts, block 0 to 807,573: joins, deposits, exits, delegations, `ValidatorPrime` (per-epoch rewards), `ValidatorSlash`, `ValidatorBannedIdleness`, `EpochAdvance`, `InflationReceived`.
- **Stake reconstruction.** Stake(t) = deposits + validator rewards − slashes − exits up to t. For Bradbury this reproduces the live self-stake of every validator. For the retired third deployment ("d3") self-stakes reconcile but delegated stakes do not, so d3 delegation results rest on individual events that are exact.
- **Consensus join.** Ban events carry a transaction ID; unrevealed votes are commits with no matching reveal.

## 3. Rewards: the formula, confirmed

Fitting `reward = a + b·√(stake two epochs earlier)` per epoch ([`fit_rewards.py`](fit_rewards.py)):

| Epoch | Validators | Flat part per validator | Flat share of pool | Largest error |
|---|---:|---:|---:|---:|
| 5 | 37 | 4,002 | 16.9% | 0.30% |
| 6 | 45 | 3,256 | 16.6% | 0.01% |
| 7 | 46 | 3,186 | 16.6% | 0.01% |
| 8 | 46 | 3,215 | 16.5% | 4.9% |
| 9 | 46 | 3,184 | 16.6% | 0.32% |
| 10 | 46 | 3,120 | 16.5% | <0.01% |

(Epoch 8's larger error comes from validators whose stake changed through a slash or top-up in that step.) With stake taken only one epoch back the errors are 1–12%, so the two-epoch lag is clearly the one in use.

The validator pool was about 0.88M GEN per epoch in epochs 5–10, and 0.57M in epochs 3–4 when only seven validators were earning. The staking contract received 99.7M GEN up front for 100 "inflation epochs".

## 4. Implication: stake is mostly inflation, so it measures seniority

| Bradbury, Nov 25 – Dec 3 | GEN |
|---|---:|
| Deposited by validators | 2,976,513 |
| Validator rewards credited | 6,455,388 |
| Slashed | 12,571 |
| Exited (one test validator) | 42,500 |
| Live total stake | 9,376,830 |

- **69% of stake is rewards.** Every validator deposited between 42,000 and 100,000 GEN. Today's stakes range from 53,000 to 454,000 because of what each has earned since.
- **Early epochs were enormous.** In epochs 3 and 4, seven validators each received 81,690 GEN per epoch on a 100,000 deposit.
- **Yield falls with size.** In epoch 7, a 332,000-GEN validator earned 9.6% and an 87,000-GEN validator 19.6%. Stakes therefore converge: the largest-to-median ratio fell from 5.3 at epoch 4 to 2.9 today.

## 5. Implication: splitting stake pays

Because each validator gets a flat share plus a √stake share, one operator earns more by running several validators. For the largest Bradbury validator, at today's set size and with everyone else unchanged:

| Split into | Total reward vs unsplit |
|---|---:|
| 2 validators | about 1.5× |
| 3 validators | about 1.8× |

Caveats: the gain is zero-sum (it comes out of other validators' rewards), it shrinks if everyone splits, each validator must still hold the 42,000 GEN minimum, and running nodes has costs. The docs present sub-linear weighting as a way to reduce concentration; they don't discuss that it also rewards splitting, or that the 15% flat share does so even more directly.

## 6. Implication: what a ban really costs

GenLayer Labs 4, 7, 8 and 10 were banned for epochs 2–4, right at launch. They deposited the same 100,000 GEN as their seven siblings.

| | Labs 1 (never banned) | Labs 4 (banned epochs 2–4) |
|---|---:|---:|
| Rewards, epochs 3 and 4 | 163,379 | 0 |
| Slash | 0 | 1,008 |
| Stake today | 453,936 | 234,016 |

The fine was 1,008 GEN. The missed rewards, compounded, left these validators with **48% less stake** (about 220,000 GEN) and correspondingly fewer seats, for good. A risk model that looks only at the slashing rate understates the cost of an early ban by two orders of magnitude.

## 7. Slashing, case by case

**All 12 Bradbury slashes:**

| Offence epoch | Validators | Amount (GEN) | Active self-stake | Rate | What the logs show |
|---|---|---:|---:|---:|---|
| 2 | Labs 4, 7, 8, 10 | 1,008 each | 42,000 | 2.4% | Replaced for idleness; banned epochs 2–4 |
| 2 | Labs 3, 5, 9, 11 | 989.52 each | 123,690 | 0.8% | No cause found in consensus logs |
| 4 | Nodes.Guru | 1,008.02 | 42,001 | 2.4% | Replaced for idleness; banned epochs 4–6 |
| 6 | PathrockNetwork | 832.10 | 104,012 | 0.8% | Committed a vote, never revealed it |
| 7 | (no moniker) | 689.28 | 86,160 | 0.8% | Committed a vote, never revealed it |
| 8 | (no moniker) | 2,051.29 | 85,470 | 2.4% | Replaced for idleness; banned epochs 8–10 |

- The base is the validator's *active* stake, which excludes deposits younger than two epochs.
- **The 80/20 split works as two rates.** On d3, where validators have delegators: 0.8% of self-stake with 0.2% of delegated stake (5 exact cases), and 2.4% with 0.6% (6 exact cases). Example: Brightlystake, epoch 4, paid 581.13 GEN from self-stake and its delegators 95.02 GEN (0.2% of 47,508).
- **So no pool pays the headline 1%.** A validator with no delegators loses 0.8% of its stake. A pool with delegators loses a blend between 0.2% and 0.8%; Brightlystake's pool lost 0.56%.
- **d3 totals:** 117 slashes took 375,019 GEN from validators and 66,371 GEN from delegators. 114 of 117 are whole multiples of 0.8% of self-stake (63 at 0.8%, 11 at 1.6%, 32 at 2.4%, 8 higher), which fits strikes adding up within an epoch.

## 8. Open questions

1. **Four unexplained slashes.** Labs 3, 5, 9 and 11 each paid 0.8% for epoch 2 with no unrevealed vote or replacement in the consensus logs. *Update, Dec 3: resolved in the [idleness-bans study](../idleness-bans/). Each of the four had one replacement in epoch 2 that my first scan missed: one strike, one 0.8% slash.*
2. **One replacement, three strikes?** Each Bradbury ban names a transaction containing a single `ValidatorReplaced` or `ActivatorReplaced` event. The docs say a ban needs three strikes. I have not ruled out two earlier strikes in the same epoch, but I didn't find them. *Update, Dec 3: the [idleness-bans study](../idleness-bans/) finds two or three visible incidents before each Bradbury ban, and the 2.4% slashes confirm three strikes.*
3. **Unrevealed votes vs slashes on d3.** About 1,460 commits there have no reveal, against 117 slashes. Many may be rounds that ended early; the rule for which count isn't documented.
4. **An epoch that lasted two weeks.** d3's epoch 25 began at block 446,826 and epoch 26 at block 736,562, spanning the leader-timeout storm. No rewards were primed and no pending slash executed in that time. Earlier, epochs 7–16 each lasted 2,200–5,100 blocks.
5. **1.6 billion GEN of inflation.** d3's staking contract logged ten `InflationReceived` events totalling 1,596.5M GEN; 1,567.6M arrived in eight calls between blocks 370,428 and 387,283 (seven covering 250 "inflation epochs" each). Validators' recorded rewards there total 17.1M GEN.

## 9. A prediction that can be checked

In epoch 10, three validators committed a vote on transaction `0x0d720050…` (blocks 804,956–804,961) and had not revealed it when I scanned. If the schedule holds, **when epoch 12 begins each will be slashed 0.8% of its then-active self-stake**:

| Validator | Stake at scan | Predicted slash (GEN) |
|---|---:|---:|
| GenLayer Labs 11 | 452,621 | 3,600 – 4,000 |
| GenLayer Labs 10 | 234,016 | 1,900 – 2,100 |
| FairStaking | 190,078 | 1,500 – 1,700 |

If no slash appears, or the rate differs, I will record that here.

## 10. Recommendations

1. **State the slash as rates** (0.8% of self-stake, 0.2% of delegated stake) next to the "1%, split 80/20" wording, so operators and delegators can compute their own exposure.
2. **Discuss the splitting incentive openly** and decide whether the 15% flat share should be per validator or per operator.
3. **Rethink launch-epoch rewards.** Ramp inflation up, or start it once the validator set is complete, so an early fault doesn't halve a validator's eventual stake.
4. **Document which unrevealed votes are slashable** and how strikes accumulate.
5. **Explain the inflation pre-funding** and the 1.6B GEN received by the retired deployment's staking contract.
6. **Expose stake by epoch** as a view function, so nobody has to replay events to check rewards or selection.

## 11. Threats to validity

- **Short history.** Bradbury has ten epochs.
- **Selection fit.** β = 0.6 is not excluded, validator-epochs with fewer than 15 seats were dropped, and the χ² treats seats as independent, which makes p-values optimistic.
- **Cause labels are inferred** from matching events; see the open questions.
- **Testnet parameters.** A validator pool of about 9% of total stake per epoch is a testnet setting. The structure should carry to mainnet; the magnitudes won't.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
