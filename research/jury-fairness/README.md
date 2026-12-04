# Is the jury fair? An audit of how GenLayer picks its validators, and what it would take to buy the jury

> **Note for reviewers.** This is an audit and a planning tool, not a vulnerability report. It reads data that earlier studies in this repository saved from chain 4221, sends no transactions, and names no operator: every validator appears only as an anonymous rank (V01 = largest stake). Part 2 asks how much stake an honest network has to keep out of any single coordinated group's hands. It is written as a security budget for mainnet, not as instructions. One finding about the very largest appeal round is kept out of this public write-up and will be shared with the team privately. If the team sees an error or would like any wording changed, I will correct it the same day: open an issue or message me on Telegram (@yoyofx333).

**GenLayer decides disputed results with a jury of validators. Bigger stakes are meant to get proportionally fewer seats: the weight is the square root of stake. I checked that against 18,396 committee seats on Bradbury, epoch by epoch, using each validator's stake at the time. The jury is drawn exactly as documented. The seats point to an exponent of 0.51 (95% interval 0.49 to 0.53, on-chain setting 0.5). None of the 48 validators is over- or under-selected after correcting for multiple testing, and no validator's luck carries over from one half of the history to the other. One rule is not as documented: once seated, every member is equally likely to lead, while the docs say the leader is stake-weighted. The second half of the study turns the same maths into a security budget. On today's stake table, a coordinated group needs 5.5% of all stake for a 1% chance of holding a majority of a 5-seat jury. With 13 or 23 seats, the same 1% chance needs 11.4% or 14.9% of stake. A coin-flip chance needs about 30% at every size up to 23.**

![Every validator's selection, observed against expected](charts/funnel.png)

Date: December 3, 2026. Author: 3books / ForeignRiches Capital, Clarke validator operator. Network: Bradbury, the deployment on chain 4221 that has run since November 25, 2026 (Clarke, the other live deployment, has never run a transaction, so there is nothing of it to audit). Code: [`jury/`](jury/) (Python). The collector page for more chain data is in [`collector/`](collector/). Tests: [`tests/`](tests/) (43). Outputs: [`data/`](data/), charts in [`charts/`](charts/). Everything is seeded (`20261204`) and runs from saved files in about 4 minutes. Units: stake is testnet GEN, which has no market price. Shares of stake are the portable unit.

## Key numbers

| Question | Answer | Kind |
|---|---|---|
| Do seats follow weight = stake^0.5, with stake from the previous epoch's prime? | **Yes.** 3,682 proposals and 18,396 seats in epochs 4 to 10: X² = 48.8 over 48 validators, Monte Carlo p = 0.44; validator-by-epoch G = 270, p = 0.68 | observed |
| Which exponent do the seats point to? | **β̂ = 0.51, 95% interval 0.49 to 0.53** (on-chain parameter 0.5). Linear stake is 956 log-likelihood units worse; equal weights are 900 worse | observed |
| Is any validator over- or under-selected? | **0 of 48** after Holm or Benjamini–Hochberg correction. 3 have an unadjusted p < 0.05, against 2.4 expected by chance. Largest \|z\| = 2.27 (p = 0.67 for the largest of 48) | observed |
| Is anyone's luck persistent? | No. Residuals in epochs 4 to 6 against 7 to 10: r = 0.08, p = 0.56 | observed |
| How large a bias could this have missed? | About 21% too many or too few seats for a typical validator (14% to 61%, depending on stake and time in the set) would be caught 80% of the time | power |
| Leaders: chosen uniformly within the committee? | **Yes**, given seats: X² = 47.5, df 47, p = 0.50; 0 of 48 flagged. A stake-weighted leader, as the docs describe, fits 85 log-likelihood units worse; per-seat leading does not rise with stake (slope −0.009 ± 0.007, against +0.086 predicted for the documented rule) | observed |
| Activators: uniform, as documented? | Yes: p = 0.36 over 45 validators and 2,506 activations | observed |
| Appeal juries: fresh, as documented? | Yes: 0 of 228 appeal seats went to a validator already used in that transaction (full-history study). A per-validator test of who sits on appeal juries needs round-level data (collector below), and even all 33 Bradbury appeals would give it only 32% power against linear weighting | observed / power |
| Stake for a 1% chance of a 5-seat majority | **5.5% of total stake** (13 validators at the 42,000 GEN minimum) | exact model |
| ...for 10% / 50% | 12.9% / 30.7% | exact model |
| ...for a 1% chance of a majority of the 7-seat appeal jury / 13 / 23 seats | 7.5% / 11.4% / 14.9% | exact model |
| ...with the leader seat as well (5 seats; 1% / 10% / 50%) | 6.4% / 15.9% / 40.5% | exact model |
| If weight were linear in stake (counterfactual), a 1% chance at 5 seats | 10.7% | exact model |
| Holding a majority of the 5 and then of a fresh 7-seat appeal jury, at the 12.9% budget | 0.57% (then 0.011% if an 11-seat round follows) | simulated |
| Exact maths against 27 Monte Carlo checks of 1,000,000 draws each | Σz² = 35.0 on 27 df, p = 0.14; largest \|z\| = 2.4 | check |

"Observed" means tested on chain data. "Exact model" means the selection model, verified in Part 1, evaluated to about 12 digits on Bradbury's stake table under the assumptions in section 3.2. "Simulated" means Monte Carlo from the same model.

## In plain language

Every GenLayer transaction that needs judgement goes to a small committee: in a normal round, five validators. One of the five, the **leader**, runs the contract and proposes a result; all five vote, and a majority decides. If someone disputes the result, an **appeal** seats a larger, entirely fresh committee. A separate validator, the **activator**, starts the process; it is picked uniformly.

Who sits on a committee is random, but not equally random. Each validator has a **selection weight**. GenLayer sets it to the square root of stake (on Bradbury every validator's stake is its own, so the docs' formula `(0.6·self + 0.4·delegated)^0.5` reduces to that). A validator with four times the stake gets about twice the seats, not four times. That damping is deliberate: it keeps the largest holders from dominating juries.

This study asks two questions.

1. **Is the draw honest?** Do validators get the seats, and the leader slots, that the documented rule promises, given their stake at the time? A draw that quietly favoured some validators would distort both rewards and security.
2. **What does it cost to capture?** If one group controlled many validators and they voted together, how much stake would it need before it held a majority of a jury, with what probability, at each appeal size? Turned around, that is the share of stake a network must keep dispersed. I call it the **security budget**.

## 1. Data, and what it covers

No new chain reads. Every input is a file an earlier study in this repository saved. The chain's RPC is not reachable from the machine this analysis ran on, so I also built a small collector page for the one thing those files lack (section 1.2).

| Dataset | Source file (study) | Covers | Lacks |
|---|---|---|---|
| Seats per validator per epoch, and stake per validator after every epoch's prime | [`bradbury_epochs.json`](../stake-economics/data/bradbury_epochs.json) ([stake-economics](../stake-economics/)) | Epochs 3 to 10 (epoch 10 partial), 4,302 five-seat proposals, 48 validators. Stakes rebuilt from staking events; they match the live contract for every validator | Which seat was the leader |
| Seats, first leaders and activations per validator | [`bradbury_stable.json`](../full-history/data/bradbury_stable.json) ([full-history](../full-history/)) | Blocks 740,000 to 807,454: 2,554 proposals, 2,587 transactions, 48 validators | Epoch split; stake at the time (today's snapshot only) |
| Appeal counts, sizes and overlap with earlier rounds | [`stats.json`](../full-history/data/stats.json) (full-history) | All 33 Bradbury appeals: 28 of 7 seats, 2 of 13, 3 of 2 | Who sat on each appeal jury |
| Idleness bans | [`stats.json`](../idleness-bans/data/stats.json) ([idleness-bans](../idleness-bans/)) | The six Bradbury bans and their epochs | |
| Validator wallet and operator addresses (to join files only) | [`validators.csv`](../quantum-exposure/data/validators.csv) ([quantum-exposure](../quantum-exposure/)) | All 49 Bradbury registrations | |
| Control network | [`seats.jsonl`](../ai-monoculture/data/seats.jsonl) ([ai-monoculture](../ai-monoculture/)) | 901 first rounds on studionet, whose 20 validators all have stake 100 | Not Bradbury. Used only to check that the method passes a network whose draw is known to be uniform |

**Coverage, in one line:** committee seats are tested epoch by epoch over all of Bradbury's settled history to block 807,454 (epochs 4 to 10). Leaders and activators are tested over the stable window to the same block. Appeal juries are checked for freshness but not yet per validator.

### 1.1 Who counts as eligible in an epoch

A validator is in an epoch's pool if it was seated at least once in that epoch. In the full epochs 4 to 9, the chance that an eligible validator was never seated is below 10⁻¹⁵ for every validator, so this rule is effectively exact. Epoch 10 was only partly recorded, and there the chance reaches 0.03% for the smallest validator. It is tested only if it was eligible for the **whole** epoch. That excludes three validator-epochs: two around one idleness ban, where the validator served for part of the epoch before the ban, and one where its stake was below the 42,000 GEN minimum in one of the two snapshots. Those three stay in the pool for everyone else's arithmetic, with their weight scaled to the share of the epoch they served, but are not tested themselves. Epoch 3 is left out because its weights would need stake from epoch 2, which was not saved; it had only seven seated validators, all with equal stake.

### 1.2 The collector, for round-level data

[`collector/index.html`](collector/index.html) is a static page. Open it in a browser and press *Collect*. It reads, with `eth_getLogs` only, every `TransactionReceiptProposed` (the committee), `TransactionActivated` and `TransactionLeaderRotated` (the leader), `AppealStarted` (the appeal jury) and the staking contract's `EpochAdvance` and stake events, then downloads one JSON file. Save the file into [`data/collected/`](data/collected/) and run `./run_all.sh`. [`jury/collected.py`](jury/collected.py) then adds per-epoch tests of leaders and of non-leader members separately, and a per-validator test of appeal juries. Each appeal jury is compared with fresh weighted draws from the validators not yet used in that transaction. The analysis prints its own coverage: blocks, epochs, gaps the RPC could not serve, unknown addresses. Rounds in epochs after 10 are counted but not tested until a stake table for them is added. The page and the analysis are tested end to end without the chain: [`tests/test_collected.py`](tests/test_collected.py) runs the page's JavaScript against a mocked RPC, and runs the analysis on a synthetic collector file drawn from the model. The analysis passes that file and flags a validator whose weight was secretly raised by 70%. **Status: not yet run against the chain.** Every figure in this README comes from the saved data in the table above.

## 2. Part 1: is the jury drawn as documented?

### 2.1 Committee seats

**What the docs say.** Committee members are drawn "randomly from the active set, weighted by validator selection weight", weight = (α·self + (1−α)·delegated)^β with α = 0.6 and β = 0.5, and successive draws exclude identities "already consumed by that selection". The on-chain `SetValidatorWeightParams` event on Bradbury sets the same α and β ([full-history](../full-history/)). `validatorPrime()` "places eligible stake in the selection structure for the next epoch", so epoch e should use the stake after epoch e−1's prime.

**The model tested.** In each epoch, five validators are drawn one at a time, each draw proportional to √stake among those not yet drawn. Drawing with replacement and discarding repeats gives exactly the same distribution, so the two readings of the docs agree. I compute each validator's chance of a seat **exactly**, not by simulation. Each validator gets an exponential "arrival time" at a rate equal to its weight, and the first five arrivals form the committee. A validator's inclusion probability is then a one-dimensional integral of a Poisson-binomial distribution, evaluated to about 10⁻¹² ([`jury/sampling.py`](jury/sampling.py); checked against enumeration of every possible ordered draw in the tests).

**Tests** ([`jury/fairness.py`](jury/fairness.py)):

- **Per validator:** observed seats against expected, summed over epochs. A validator's seat count is exactly a sum of binomials, one per epoch, so its two-sided p-value is computed exactly. Corrections: Holm (family-wise error) and Benjamini–Hochberg (false discovery rate).
- **Global:** Pearson X² over validators, G-test over the 315 validator-by-epoch cells, and the largest |z|. Their p-values come from 4,000 simulated replays of the whole history under the model, not from χ² tables. Seats within a committee are dependent and many cells are small, and the replay accounts for both. For the cell G-test, the χ² table would have said p = 0.94 against the replay's 0.68.
- **Persistence:** if some validators were systematically favoured, their surplus in epochs 4 to 6 would recur in epochs 7 to 10. I correlate the two halves' z-scores and calibrate the correlation by the same replay.

**Results** ([`seat_fit_by_validator.csv`](data/seat_fit_by_validator.csv), [`seat_fit_by_epoch.csv`](data/seat_fit_by_epoch.csv)):

| Test | Statistic | p | Verdict |
|---|---:|---:|---|
| Validator totals, X² (48 validators) | 48.8 | 0.44 | fits |
| Validator × epoch cells, G (315 cells) | 270.1 | 0.68 | fits |
| Largest \|z\| of 48 | 2.27 | 0.67 | fits |
| Persistence, epochs 4–6 vs 7–10 (46 validators) | r = 0.08 | 0.56 | no carry-over |
| Validators flagged, Holm / BH at 5% | 0 / 0 | | none |

**Which stake snapshot?** The docs' reading (lag 1) is the only one the cell-level test accepts ([`lag_sensitivity.csv`](data/lag_sensitivity.csv)):

| Weight uses stake after the prime of... | Cell G | p |
|---|---:|---:|
| the same epoch (lag 0) | 335.7 | 0.015 |
| **the previous epoch (lag 1, docs)** | **270.1** | **0.68** |
| two epochs back (lag 2) | 291.6 | 0.013 |

**Which exponent?** I profiled the likelihood of the seat counts over β from 0.30 to 0.80, with lag 1, re-deriving every inclusion probability at each β ([`beta_profile.csv`](data/beta_profile.csv)):

![Profile likelihood of the weight exponent](charts/beta_profile.png)

The maximum is at **β̂ = 0.51**, and the likelihood-ratio 95% interval is **0.49 to 0.53**. To check that the interval is honest, I replayed the history 1,000 times with β = 0.5 and re-fitted: β̂ averaged 0.500, and 95% of the fits fell between 0.48 and 0.52, the same width. Earlier studies here could not tell 0.5 from 0.6 ([stake-economics](../stake-economics/): "0.6 not excluded"). With epoch-matched stakes and exact probabilities, 0.6 now sits 31 log-likelihood units below the peak and is excluded.

**What the test could and could not see.** A typical validator would be flagged 80% of the time if its true seat rate were 21% off (median; 14% for the largest stakes, up to 61% for a validator present in only three epochs). Smaller, persistent biases are bounded by the global and persistence tests, which pool across validators. Neither shows any sign of one.

### 2.2 Leaders

**What the docs say.** The leader is chosen "randomly from the selected committee, using stake-weighted selection" (validators-and-validator-roles page); the activator is excluded from leading when it is also in the committee.

**Test.** For each validator I take its seats as given and ask whether it led one time in five. This is a **conditional** test: it needs no stake figures, so it is immune to the stakes having changed during the window. Under a stake-weighted leader, big validators would lead more often per seat than small ones. Under a uniform leader, every seated validator leads at the same rate. The activator exclusion does not change the average rate. A validator is the activator in 1 of N cases, when it cannot lead, and in 4 of N cases the activator is one of its four co-members, when it leads 1 time in 4 instead of 1 in 5. These balance out exactly when the activator is uniform, so the rule is invisible in aggregate counts.

![Leads per seat by validator](charts/leader_rate.png)

| Rule for choosing the leader among the members | Log-likelihood vs uniform | Per-seat rate vs log stake (slope) |
|---|---:|---:|
| **Uniform (observed)** | 0 | −0.009 ± 0.007 measured |
| √stake-weighted (docs' wording, with today's weight) | −84.9 | +0.086 expected |
| Linear in stake | −307.3 | |

Uniform fits (X² = 47.5, df 47, p = 0.50; 0 of 48 validators flagged after correction; [`leader_fit_by_validator.csv`](data/leader_fit_by_validator.csv)). The measured slope is 13 standard errors from what the documented rule predicts. This confirms, with a test that does not depend on stakes, the full-history study's finding: **the stake weighting is applied once, to the committee, not a second time to the leader.** Either rule is defensible. The point is that docs and chain should say the same thing, because leader income and the security budget (section 3) both depend on it.

### 2.3 Activators and appeal juries

- **Activators** are uniform over the 45 validators present throughout the window (X² = 46.7, p = 0.36), as documented; √stake weighting is rejected (p = 10⁻⁹). Presence is approximated as in the full-history study (stake ≥ 100,000 GEN at epoch 10).
- **Appeal juries are fresh**, as documented: 0 of 228 appeal seats went to a validator already used in the same transaction.
- **Who sits on appeal juries** cannot yet be tested per validator; the saved data hold only totals. A power calculation shows what to expect once the collector's data are in. With Bradbury's 30 appeals of 7 or 13 seats, a G-test on appeal seats would detect linear weighting only 32% of the time and equal weighting 26% of the time (2,000 simulated histories each, [`summary.json`](data/summary.json) → `appeals_saved.power`). About five appeal seats per validator is too few to judge one validator. The appeal test will become informative only as appeals accumulate.

### 2.4 Control: a network whose draw is known

On studionet all 20 validators have the same stake, so a fair draw is uniform. The same tests on the 901 first rounds that this kit's own studies sent there find nothing: seats X² p = 0.24, leaders p = 0.20, leader given a seat p = 0.32. This checks that the method does not invent unfairness. The tests also check that it finds unfairness when it is there: a validator whose weight is secretly raised by 60% is flagged, and data drawn from the model are not ([`tests/test_fairness.py`](tests/test_fairness.py)).

## 3. Part 2: a security budget

### 3.1 The question

Fair selection is half the story. The other half is how concentrated stake can become before a fair draw still hands one coordinated group a majority. I compute, for a target probability p of 1%, 10% and 50%, the **smallest share of total stake** with which a single group holds a majority of a committee of a given size. This is the share a healthy network keeps out of any one group's hands. Turned around, it is the share at which concentration should start to worry an ecosystem.

### 3.2 Assumptions (labelled)

| | Assumption | Basis |
|---|---|---|
| A1 | Honest validators: Bradbury's 48 stakes after the epoch-10 prime (9,376,822 GEN; 53,481 to 453,936; median 156,281) | stake-economics |
| A2 | Weight √stake; successive weighted draws without replacement | docs; **verified in Part 1** |
| A3 | Majority = more than half the seats (3 of 5, 4 of 7, 6 of 11, ...) | **assumed**; the docs say "majority" without a number |
| A4 | The group's validators vote together and the honest ones never join them | **assumed** (worst case for the network) |
| A5 | The group adds new stake S, split equally over k validators of at least 42,000 GEN; S is reported as a share of the new total. Under √ weights the group's total weight is √(kS), so splitting pays: the search over k is exact and lands on the largest split or next to it | docs (minimum stake); arithmetic |
| A6 | Anyone can register any number of validators | **assumed**; the active-set cap (1,000 by default) is far above Bradbury's 48 and does not bind here |
| A7 | Committee sizes: 5, 7 and 11 are documented; 13, 21 and 23 are sizes seen on chain 4221 (13 on Bradbury; 11, 13, 21 and 23 on the retired deployment) and match genlayer-studio's appeal formula. Validator-appeal juries (7, 13, 23) have no leader | docs; full-history; genlayer-studio `get_extra_validators` |
| A8 | "With the leader" means a majority **and** the leader seat; leader uniform among the members, as measured in 2.2. The docs' stake-weighted leader is reported as a sensitivity | Part 1 |

These are probabilities of **holding a majority of seats**. They are not probabilities of a wrong result being accepted, and still less of one being finalized. That would also need a wrong proposal, every honest seat outvoted, and the result to survive the appeal window and any appeal.

**Method.** The chance that at least m of the group's k validators are among the n seated is the chance that the group's m-th arrival comes before the honest set's (n−m+1)-th. Equal weights within the group turn the integral into an expectation under a Beta distribution, evaluated by Gauss–Jacobi quadrature. It is exact to about 10⁻¹². Checks: it reproduces the hypergeometric distribution exactly when all weights are equal, matches enumeration of every ordered draw on small pools, and agrees with 27 Monte Carlo runs of 10⁶ draws (Σz² = 35.0 on 27 df, p = 0.14). It reproduces the first point of this repository's [committee-capture](../committee-capture/) study (546,000 GEN in 13 validators for 1% at 5 seats), which used simulation. The cheapest stake for each target is found by exact search over the number of validators and their size ([`jury/corrupt.py`](jury/corrupt.py)).

### 3.3 The budget

![Security budget per committee size](charts/budget_ladder.png)

Share of total stake a single coordinated group needs ([`budget_ladder.csv`](data/budget_ladder.csv); validators at about the 42,000 GEN minimum in every row; GEN figures are in the CSV):

| Committee | Kind | 1% chance | 10% chance | 50% chance | 1% / 10% / 50% with the leader seat too |
|---:|---|---:|---:|---:|---:|
| 5 | first round | **5.5%** | **12.9%** | **30.7%** | 6.4% / 15.9% / 40.5% |
| 7 | appeal | 7.5% | 14.9% | 30.6% | no leader |
| 11 | expanded round | 10.3% | 17.4% | 30.3% | 11.5% / 20.3% / 39.5% |
| 13 | appeal | 11.4% | 18.1% | 30.2% | no leader |
| 21 | expanded round | 14.2% | 20.1% | 29.6% | 15.5% / 22.6% / 37.5% |
| 23 | appeal | 14.9% | 20.3% | 29.4% | no leader |

![Chance of a seat majority against share of stake](charts/budget_curves.png)

What the table says:

1. **Larger juries raise the bar for small-probability capture, not for coin flips.** The 1% budget almost triples from 5 seats to 23 (5.5% to 14.9%). The 50% budget barely moves, because it is set by the point where the group holds half of all selection weight (about 30% of stake here). Above that point a bigger jury *helps* the group. That is the normal behaviour of sampling and the reason committees cannot replace stake dispersion.
2. **The √ weighting moves the budget down for groups that split.** A minimum-stake validator carries the most weight per GEN. With weight linear in stake, the 1% budget at 5 seats would be 10.7% and the 50% budget 49.4% ([`budget_levers.csv`](data/budget_levers.csv)). This is the flip side of what √ weighting is for: it dilutes large single holders (Part 1 shows it working), and it rewards one holder spread over many validators. The [committee-capture](../committee-capture/) study reached the same conclusion by simulation.
3. **Appeals multiply the cost of keeping a majority.** Fresh juries do not reuse anyone, so a group must win each one again. At the 10%-at-5-seats budget (12.9% of stake), holding the 5 and then the 7-seat appeal jury happens in 0.57% of transactions, and also holding a following 11-seat round in 0.011% ([`ladder_survival.csv`](data/ladder_survival.csv)). At 30.7% of stake those figures are 25% and 13%.
4. **The leader rule matters a little.** With the uniform leader measured in 2.2, a group of minimum-stake validators leads as often as anyone once seated. Under the docs' stake-weighted leader its chance of majority-plus-leader would be about 30% lower (for example 7.15% instead of 10.0% at the 5-seat, 10% row).

### 3.4 Levers for mainnet

The two parameters that move the budget most, with the honest stake table held fixed ([`budget_levers.csv`](data/budget_levers.csv); share of total stake needed for a 1% / 50% chance at 5 seats):

| Minimum stake per validator | β = 0.5 (today) | β = 0.75 | β = 1 (linear) |
|---|---:|---:|---:|
| 42,000 GEN (today) | 5.5% / 30.7% | 7.5% / 39.5% | 10.7% / 49.4% |
| 84,000 GEN | 7.9% / 38.7% | 9.2% / 43.8% | 11.1% / 49.5% |
| 156,000 GEN (Bradbury's median stake) | 10.6% / 46.4% | 11.4% / 47.8% | 11.7% / 49.7% |

Both levers work by the same mechanism: they shrink the extra weight per GEN that splitting into minimum-size validators buys. A higher minimum costs nothing in fairness between existing validators, and raising β gives back some of the dilution of large holders that √ weighting provides. An operator-level identity, so that weight is computed over everything one operator runs, would remove the splitting premium without touching either.

## 4. Recommendations

**To GenLayer**

1. **Align the docs with the leader rule the chain runs** (uniform among the members), or change the contract if a stake-weighted leader was intended. Say which one mainnet will use. Rewards and the leader column of the security budget depend on it.
2. **State the lag explicitly.** "Epoch e uses the stake after epoch e−1's prime" fits; the same epoch and two epochs back are rejected. A sentence and a view function, such as stake-by-epoch or the `activeWeights()` call the ABI already has, would let anyone rerun this audit without replaying events.
3. **Publish a security budget alongside the mainnet parameters:** the stake share a single group would need for a 1% majority chance at each committee size. This study's code computes it from any stake table in seconds. Recomputing it each epoch and publishing it would turn stake concentration into a monitored number.
4. **Decide the splitting question deliberately.** With √ weights and a 42,000 GEN minimum, splitting stake into minimum-size validators is the cheapest way to selection weight. The levers in 3.4 (minimum stake, β, operator-level identity) price that trade-off.
5. **Treat the very largest appeal rounds separately.** A round that seats the whole active set behaves differently from a weighted draw. The details are kept out of this public write-up and will be shared with the team privately.
6. **Run this audit continuously.** With the collector's round-level data, the leader-by-epoch and appeal-jury tests become routine. They will be underpowered for appeals until appeals are far more frequent.

**To validators and delegators**

7. Expect seats in proportion to √stake (from the previous epoch's prime) and leader slots at one in five seats. On Bradbury, every validator's seat count is within the range chance allows.

## 5. Limits

- **One network, seven epochs.** Bradbury is a testnet in its second week, with validator stakes that grew more than threefold through inflation in that time. The method carries to mainnet; the numbers will not.
- **Leaders and activators use today's stakes only where the test needs them.** The leader test itself is conditional on seats and needs none. The activator presence rule is the full-history study's approximation.
- **Appeal juries are not yet tested per validator.** Section 1.2 describes the collector that fills this gap, and 2.3 explains why even complete appeal data give limited power.
- **Part 2 is a model of seat majorities** under assumptions A3 to A6. It is not a model of correctness, collusion in practice, bribery, or finalization; [mechanism-abm](../mechanism-abm/) covers incentives and [committee-capture](../committee-capture/) the consecutive-committee and named-group cases. The probabilities are not observations: nothing in the data suggests that any committee was captured or that any validators vote as a bloc.
- **Unknowns that would change Part 2:** a supermajority rule, a cap or gate on registration, delegated stake (α then matters), and committee sizes above 23 (undocumented).
- **Exact means exact for the model.** The quadrature is accurate to about 10⁻¹² for every row here. It degrades to about 10⁻⁶ only when a group's validators are 10 to 50 times heavier than every honest one, a case the cheapest budgets never reach.

## Reproduce

```bash
cd research/jury-fairness
pip install -r requirements.txt
./run_all.sh            # analysis (about 4 minutes), charts, 43 tests
./run_all.sh --quick    # smaller Monte Carlo, about 2 minutes
```

To add round-level data: open [`collector/index.html`](collector/index.html) in a browser, press *Collect*, save the JSON into `data/collected/`, and run `./run_all.sh` again. The coverage of whatever was collected appears in `data/summary.json` under `collected`.

| File | What it holds |
|---|---|
| [`data/summary.json`](data/summary.json) | Every figure quoted above, with sources and parameters |
| [`data/seat_fit_by_validator.csv`](data/seat_fit_by_validator.csv) | Observed and expected seats, z, exact p, Holm and BH, detectable bias (anonymous IDs) |
| [`data/seat_fit_by_epoch.csv`](data/seat_fit_by_epoch.csv), [`data/lag_sensitivity.csv`](data/lag_sensitivity.csv), [`data/beta_profile.csv`](data/beta_profile.csv) | Per-epoch fit, stake-lag comparison, exponent profile |
| [`data/leader_fit_by_validator.csv`](data/leader_fit_by_validator.csv) | Seats, first leads, per-seat rate, the docs-rule prediction |
| [`data/budget_ladder.csv`](data/budget_ladder.csv), [`data/budget_curves.csv`](data/budget_curves.csv), [`data/budget_levers.csv`](data/budget_levers.csv), [`data/ladder_survival.csv`](data/ladder_survival.csv) | Part 2: budgets with Monte Carlo checks, curves, levers, multi-round survival |

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
