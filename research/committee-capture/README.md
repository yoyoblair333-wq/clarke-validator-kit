# Committee capture on GenLayer: how often a stake-splitting entrant would hold a committee majority under square-root-of-stake selection

**In a model of the selection rule on Bradbury, GenLayer's current testnet deployment (5 validators drawn one at a time without replacement, weight √stake; the weight is documented, the drawing scheme is assumed), an entrant who brings 10% of total stake and splits it into 24 validators (the most the 42,000 GEN minimum allows, about 43,400 GEN each) holds a majority of a committee in 5.3% of draws, against 0.8% if weight were linear in stake. With 20% of stake it is 24.5%. On this stake snapshot a fully split entrant holds half of all selection weight at about 31% of stake, and beyond that point enlarging a single committee stops lowering its majority chance in the large-pool approximation. For the 10% entrant, holding the first 5 and then a 7-seat appeal committee drawn from the remaining validators has probability 0.11%. These figures assume that anyone can register any number of validators, and the amounts are testnet GEN, which has no market price. The model is not rejected by a count already on chain: validators named "GenLayer Labs 1" to "11" held three or more of five seats in 885 of the 3,503 timed ordinary rounds of epochs 4 to 10 (25.3%, 95% interval 23.9% to 26.7%; model 24.0%). These are probabilities of holding a committee majority, not of getting a wrong result accepted or finalized. This is a model of selection, not an observation of an attack: nothing in the data shows that any committee was captured or that any operator voted as a bloc.**

Three events are kept apart in this report. (i) **Holding a committee majority**: the attacker's validators fill more than half the seats. This is what the study models. (ii) **Getting an incorrect result accepted**: this also needs a wrong proposal to be put to the committee and voted through. The study covers it in part, through the "majority and the leader seat" columns and the honest-agreement table. (iii) **Getting it finalized**: this also needs the result to survive the appeal window, any appeals and any recomputation. The study does not model it; that needs the protocol's full state machine. No figure below is a probability of a finalized attack.

For readers new to GenLayer: in a round, one committee member, the leader, proposes a result from running an LLM-backed contract, and the other members vote to agree or disagree; a majority accepts the result, and an appeal draws a further committee. An "ordinary round", as the consensus-timing study uses the term, is a transaction with one leader and one proposal, no rotation (the leader being changed during the transaction), no replacement (a validator or activator being swapped out) and no appeal, accepted once and finalized. The intuition for the main result is that √a + √b is larger than √(a + b), so the same stake split into more validators carries more total selection weight. Where a table speaks of what a probability "needs" or "costs", it means GEN that must be staked; no dollar value is implied.

Date: December 3, 2026. Bradbury is the deployment on chain 4221 that has been live since November 25, 2026. Data: no new chain reads. Stakes and round counts come from earlier studies in this repository ([bradbury-consensus](../bradbury-consensus/), [stake-economics](../stake-economics/), [consensus-timing](../consensus-timing/), [full-history](../full-history/)). Code: [`capture.py`](capture.py) (Python, numpy). Outputs: [`data/`](data/). Every probability below is in a file there; [`data/summary.json`](data/summary.json) holds the figures quoted in the text.

## TL;DR

| | √stake (documented weight; sampling scheme assumed) | Linear in stake (counterfactual) |
|---|---|---|
| Largest name group today (the 11 validators named "GenLayer Labs N", 43.8% of stake; common control assumed): expected seat share | 31.8% | 42.4% |
| Same group: majority of a 5-seat committee | 17.4% | 34.9% |
| Same group: majority of the 5, then of a 7 drawn from the rest | 0.89% | 4.9% |
| Entrant with 10% of stake, one validator: majority of 5 | 0 (one seat at most) | 0 |
| Entrant with 10% of stake, 24 validators (maximum split): seat share | 19.9% | 10.4% |
| Same entrant: majority of 5 | 5.3% | 0.8% |
| Entrant with 20% of stake, 55 validators: majority of 5 | 24.5% | 5.9% |
| Entrant with 33% of stake, 109 validators: majority of 5 | 54.8% | 21.1% |

Majority means more than half the seats (3 of 5). That is an assumption: the docs say "required majority" and give no number. "Maximum split" is the largest number of validators that keeps each at or above the 42,000 GEN minimum. "Largest name group" means the 11 validators named "GenLayer Labs N"; treating them as one operator is an assumption.

1. **Square-root weighting halves the largest name group's chance of a majority and multiplies a splitting entrant's.** The first effect is the documented purpose. The second is the same arithmetic in reverse: stake split into k validators carries √k times the weight.
2. **The floor on identity size is what limits the attack.** A validator at the 42,000 GEN minimum carries 2.23 times the selection weight per GEN of Bradbury's existing validators. A new identity stops being better than the existing set only at about 208,700 GEN.
3. **A 1% chance of a majority needs 546,000 GEN staked in 13 validators (5.5% of stake); 10% needs 1,428,000 GEN (13.2%); 50% needs 4,200,000 GEN (30.9%).** This is testnet GEN with no market price, and the stake is locked, not spent. The percentage of stake is more portable than the GEN amount, but it too depends on the stake distribution, the minimum, admission and the active-set size. The 13-validator row is the first point on the curve above 1%; its simulated probability is 1.10%, which at Bradbury's traffic (about 644 transactions a day) would be one expected majority committee per 91 transactions, about 0.14 days.
4. **Also holding the appeal committee is unlikely at low stake and likely at high stake.** The chance of holding the first 5 and then a 7 drawn from the remaining validators is 0.11% at 10% of stake, 5.0% at 20%, 30.8% at 33% and 72.4% at 50% (entrant run; the separate consecutive-committee run in section (c) gives 72.2% for the last, within Monte Carlo error). This is the chance of two majorities in a row, not of a finalized result.
5. **The model is not rejected by committee make-up on chain.** Observed counts of Labs seats per committee in the timed ordinary rounds of epochs 4 to 10 are consistent with √stake sampling without replacement (χ² = 3.99, 5 df, p = 0.55) and reject linear and equal weights. The model predicts 24.0% Labs-majority rounds against 25.3% observed and is low in each of the 3-, 4- and 5-seat cells; on that one cell z = 1.74, two-sided p about 0.08.

## The method, and where it comes from

Committee security is a sampling problem with a published literature. Five sources, and what each one computes:

- **Ethereum's Sharding FAQ (Buterin).** A committee of N is sampled from validators of which a fraction p is the attacker's. The FAQ tabulates the binomial probability that the attacker fills at least half the sample (the text says "more than 50%"; the tabulated values match "at least half"), for p = 0.4, 0.33, 0.25, 0.2 and N = 50 to 250, and uses it to justify samples of about 150. The script reproduces four of its cells to within 0.3% ([validation.csv](data/validation.csv)). An ethresear.ch thread ("Security level of random sampling with sharding") extends this to many committees at once, Y = 1 − (1 − X)^M, and gives 2.2 × 10⁻¹⁴ for a 128-seat committee, a one-third attacker and a two-thirds threshold. The two sources use different thresholds: one half in the FAQ table, two-thirds in the thread.
- **Algorand (Gilad, Hemo, Micali, Vlachos, Zeldovich, SOSP 2017).** Sortition selects each unit of currency independently, so a user's seats are binomial in their balance and splitting a balance across keys changes nothing. For ordinary steps the paper uses an expected committee size of 2,000 with a threshold of 68.5% of that expected size, and a separate final-step committee (expected 10,000, threshold 74%); it reports a 5 × 10⁻⁹ failure probability for its safety conditions when 80% of money is honest. These are the paper's example parameters, not universal constants. Its safety and liveness events are not a simple majority of one committee, so its sizes are not directly comparable with the figures here.
- **OmniLedger (Kokoris-Kogias, Jovanovic, Gasser, Gailly, Syta, Ford, IEEE S&P 2018).** Shard failure is a cumulative binomial for an unbounded validator pool and a hypergeometric for a finite group. The paper gives the shard size needed for a 10⁻⁶ failure probability at each adversary share (600 validators at 25%). These are the paper's example parameters, not universal constants. Its failure event is a Byzantine threshold being crossed in a shard, across many shards and repeated assignments, which is a different event from one committee majority.
- **Kleros (white paper).** Jurors are drawn in proportion to staked tokens, and one juror can be drawn more than once. Each appeal seats twice the previous jury plus one, so the number of seats, and with it the fee to appeal, grows with the round. That growth is mechanical; I do not infer from it how the cost of bribing a jury grows.
- **Budish, "The Economic Limits of Bitcoin and the Blockchain" (NBER w24717, 2018; published as "Trust at Scale: The Economic Limits of Cryptocurrencies and Blockchains", Quarterly Journal of Economics 140(1), 2025).** Security is an equilibrium condition: the flow cost of being able to attack must exceed the one-off value of attacking. This study takes only the question from it, what control requires set against what one captured decision is worth. Computing the stake needed does not reproduce that argument; it is not reproduced here.

The method taken from them: (1) write the seat draw as an explicit sampling model; (2) compute the tail probability that the attacker holds the deciding share, exactly where a closed form exists; (3) repeat across escalation rounds; (4) convert the probability into the stake that buys it and the number of decisions before one expected majority committee.

## The same measurement on GenLayer

**What the docs state.** The first normal round uses 5 validators. A validator appeal seats N + 2 entirely fresh validators (7), and if their majority differs from the original majority the transaction is recomputed in a larger normal round of 11; "later rounds continue growing", with no further sizes given. Selection weight is (0.6·self-stake + 0.4·delegated stake)^0.5, and the validator minimum is 42,000 GEN. Successive draws exclude identities "already consumed by that selection". The docs do not state a numeric majority threshold or the sampling algorithm.

**What is assumed.** (a) The exponent 0.5 is the documented default (the staking page gives alpha = 0.6 and beta = 0.5), and the [bradbury-consensus](../bradbury-consensus/) and [stake-economics](../stake-economics/) studies found seat frequencies consistent with it. The sampling scheme is assumed: one validator at a time, each draw proportional to weight among validators not yet drawn. The docs say only that successive draws exclude identities already consumed. The check below does not reject this scheme; no alternative scheme was tested. (b) A majority is more than half the seats (3 of 5, 4 of 7, 6 of 11). (c) All Bradbury stake is self-stake, as the earlier studies report, so weight is √stake. (d) The attacker's validators always vote together and honest validators never vote with them, except in the sensitivity table at the end. (e) Anyone can register any number of validators at the minimum stake. The staking page says a maximum active-set size is governance-configurable; I did not read its current value, and I do not know who controls admission to Bradbury. A binding cap or a gate on entry would rule out the larger entrant rows. In each committee one member, the leader, proposes the result and the others vote on it; "the leader seat" below means that position.

**Computation.** Monte Carlo with 200,000 draws per point (1,000,000 for the largest-name-group and seat-cap rows), 225 points, each with its own generator seeded `[20261203, index]`; the index is in the CSV rows. The binomial draws in the honest-agreement table use a separate seed, `[20261203, 900000 + index, 1000·q]`. Each validator gets a random key, an exponential variate divided by its weight, and the n smallest keys form the committee; this is equivalent to drawing one at a time in proportion to weight among those left. Exact checks: the hypergeometric distribution for equal stakes, and a dynamic programme for two weight classes. All 12 Monte Carlo checks contain the exact value inside their 95% interval, with a largest absolute difference of 0.001 ([validation.csv](data/validation.csv)). That is a sanity check, not strong evidence: a correct sampler passes 12 independent 95% checks about 54% of the time (0.95¹²). A simulated zero is not a mathematical zero. Where a table shows 0 of 200,000 draws, the 95% upper bound is about 0.002%: 0.0015% is the one-sided 95% bound (rule of three, 3/200,000), and 0.0019% is the upper end of the two-sided Wilson interval stored in the CSV files. Zeros that hold by construction are marked as such.

**Stake table.** 48 Bradbury validators with stake at epoch 10, 9,376,822 GEN in total, from 53,481 to 453,936 GEN (mean 195,350, median 156,281).

### The model against committee make-up already on chain

The [consensus-timing study](../consensus-timing/) counted, for the 3,503 ordinary rounds in epochs 4 to 10 that it could timestamp, how many of the five seats went to validators outside GenLayer Labs. Ordinary means one leader and no rotation, replacement or appeal; 79 further ordinary rounds had no timestamp, and all non-ordinary rounds are excluded. The table is in [consensus-timing/data/stats.json](../consensus-timing/data/stats.json). That gives the distribution of Labs seats per committee, which a selection model must reproduce jointly and not only on average. The model uses each epoch's stakes ([bradbury_epochs.json](../stake-economics/data/bradbury_epochs.json), stake after the previous epoch's rewards were credited, validators with at least one seat in the epoch), weighted by rounds per epoch.

| Labs seats of 5 | Observed rounds | Observed | √stake model | Linear model | Equal-weight model |
|---:|---:|---:|---:|---:|---:|
| 0 | 316 | 9.0% | 9.1% | 2.4% | 22.8% |
| 1 | 1,051 | 30.0% | 30.5% | 14.9% | 41.5% |
| 2 | 1,251 | 35.7% | 36.4% | 33.3% | 26.9% |
| 3 | 700 | 20.0% | 19.3% | 33.0% | 7.7% |
| 4 | 170 | 4.9% | 4.4% | 14.3% | 1.0% |
| 5 | 15 | 0.4% | 0.3% | 2.1% | 0.04% |
| **3 or more** | **885** | **25.3%** | **24.0%** | 49.4% | 8.8% |
| χ² (5 df), p | | | 3.99, 0.55 | 1,643, <0.0001 | 1,841, <0.0001 |

The observed majority share has a 95% interval of 23.9% to 26.7%. With same-epoch stakes instead of the previous epoch's, the √stake model gives 23.7% (χ² = 5.62, p = 0.34). On the 3-or-more cell alone the model is 1.3 points low (z = 1.74, two-sided p about 0.08). Under the same scheme, active set and lag, an exponent of 0.4 gives 20.0% and χ² = 85, and 0.6 gives 28.4% and χ² = 40, both rejected ([makeup_exponent_sensitivity.csv](data/makeup_exponent_sensitivity.csv); the 0.5 row there is a second run with other seeds, χ² = 3.85). Sources: [labs_committee_makeup_observed_vs_model.csv](data/labs_committee_makeup_observed_vs_model.csv).

Two readings. First, the sampling model used in the rest of this report is not rejected by how Bradbury seats committees. Second, validators sharing one name prefix held a majority of the committee in a quarter of the timed ordinary rounds of that period. That is a statement about seats. The validators are grouped by their on-chain names, the network is a testnet in its second week, and I have no data on how those validators voted relative to each other.

### (a) Majority probability

**The largest name group on the current stake table** (the 11 "GenLayer Labs N" validators; common control is assumed) ([largest_operator.csv](data/largest_operator.csv), 1,000,000 draws per row):

| Weighting | Weight share | Seat share | Majority of 5 | Majority and the leader seat | All 5 seats |
|---|---:|---:|---:|---:|---:|
| √stake | 32.4% | 31.8% | 17.4% | 11.0% | 0.17% |
| Linear | 43.8% | 42.4% | 34.9% | 22.9% | 0.81% |
| Equal | 22.9% | 22.9% | 7.2% | 4.5% | 0.03% |

The √stake figure (17.4%, interval 17.3% to 17.4%) is below the 25.3% observed over epochs 4 to 10 because the group's share of stake has been falling as other validators' rewards compound; the per-epoch model above tracks that. "Majority and the leader seat" matters because in this model the attacker gets a wrong result in front of the committee by proposing it as leader. Holding the leader seat is sufficient for that, not necessary: an honest leader can also propose a wrong result. The [full-history study](../full-history/) found the leader is uniform within the committee. For comparison, the group's observed seat share over that study's stable window (from about block 740,000, when the validator set settled at 46 to 48) is 34.8% (4,441 of 12,770 seats).

**An entrant.** An attacker adds stake A to Bradbury so that A is a fraction f of the new total, split equally into k validators. X% of stake means X% of the total after the entrant joins: 2,344,206 GEN is 20% of 9,376,822 + 2,344,206. No cap on the active set and no gate on entry are assumed. The existing 48 validators are treated as honest ([entrant_capture_bradbury.csv](data/entrant_capture_bradbury.csv)).

| f | Stake (GEN) | k | Seat share | Majority of 5 | Majority and leader | Linear weighting, majority of 5 |
|---:|---:|---:|---:|---:|---:|---:|
| 5% | 493,517 | 11 (max) | 10.4% | 0.75% | 0.46% | 0.10% |
| 10% | 1,041,869 | 3 | 7.9% | 0.11% | 0.07% | 0.21% |
| 10% | 1,041,869 | 10 | 13.8% | 1.7% | 1.0% | 0.70% |
| 10% | 1,041,869 | 24 (max) | 19.9% | 5.3% | 3.3% | 0.82% |
| 20% | 2,344,206 | 10 | 19.1% | 4.2% | 2.6% | 4.8% |
| 20% | 2,344,206 | 55 (max) | 36.0% | 24.5% | 15.9% | 5.9% |
| 33% | 4,618,435 | 10 | 24.5% | 8.6% | 5.3% | 17.8% |
| 33% | 4,618,435 | 109 (max) | 52.5% | 54.8% | 37.9% | 21.1% |
| 50% | 9,376,822 | 223 (max) | 69.2% | 82.9% | 63.1% | 51.1% |

"Max" is the largest k that keeps every validator at or above 42,000 GEN. With one or two validators the probability is zero by construction, since a majority needs three seats. Under √stake a concentrated attacker is weaker than under linear weighting (20% in 10 validators: 4.2% against 4.8%) and a split attacker about four times stronger (24.5% against 5.9%).

**Stylised checks.** With equal stakes the draw is hypergeometric. Eleven attacker validators among 48 equal ones win 3 of 5 with probability 7.16% (exact; Monte Carlo 7.18%); 20 among 100 win with 5.32%. These and the two-weight-class cases are in [validation.csv](data/validation.csv).

### (b) What splitting buys

Stake A in one validator has weight √A. Split into k validators it has weight k·√(A/k) = √k·√A. The raw gain is √k, limited only by the minimum stake.

| 10% of stake (1,041,869 GEN) in | Raw weight gain | Share of all weight | Seat share | Seat share ÷ stake share |
|---|---:|---:|---:|---:|
| 1 validator | 1.00 | 4.7% | 4.4% | 0.44 |
| 2 | 1.41 | 6.6% | 6.4% | 0.64 |
| 5 | 2.24 | 10.0% | 10.0% | 1.00 |
| 10 | 3.16 | 13.6% | 13.8% | 1.38 |
| 24 (max) | 4.90 | 19.6% | 19.9% | 1.99 |

- At the maximum split the attacker's seat share is 2.09, 1.99, 1.80 and 1.59 times its stake share for f = 5%, 10%, 20% and 33%.
- A validator at 42,000 GEN has 2.23 times the weight per GEN of the existing set taken together. This ratio and the break-even size below are for the epoch-10 stake table and use each validator's total stake as that table gives it. The documented alpha (0.6 on self-stake, 0.4 on delegated stake) is not applied in the script: weight is taken as √stake. If all stake is self-stake, as the earlier studies report, the factor is the same for every validator and cancels. The self/delegated split is not in the data used here; any existing stake that is delegated would carry less weight than modelled, which would raise the ratio for a self-staked entrant.
- A new identity has the same weight per GEN as the existing set only at 208,711 GEN. Of the 48 existing validators, 37 are below that size.
- At the minimum stake, 31.0% of stake is half of all selection weight on this stake snapshot. Under independent draws from a large pool, an attacker with more than half the weight gains from a larger committee. That is an asymptotic statement, not a theorem for sampling without replacement from a finite pool. In the two-class finite-pool calculation at 33% of stake the majority chance does rise with size, from 54.5% for 5 seats to 63.8% for 21 ([committee_size_finite_pool_exact.csv](data/committee_size_finite_pool_exact.csv)), while the chance of several majorities in a row still falls with each added committee (section (c)).

### (c) Consecutive committees: a stress test, not a transaction path

This section asks how likely the attacker is to hold a majority of several committees in a row, each drawn from validators not yet used for the transaction. That event is well defined, but it is not the protocol's path for one transaction, and none of these figures is the probability of a finalized attack. In the documented flow, an appeal of a 5-seat result seats 7 validators. If the 7 side with the original result, the appeal fails and the 11-seat round does not follow. If they side against it, the transaction is recomputed in a round of 11. So the documented routes for a wrong result are two:

- **It survives one appeal.** The attacker holds a majority of the 5 and then of the 7. This is the "then 7" column.
- **It is overturned and comes back.** The attacker wins the 5, loses the 7, and then holds a majority and the leader seat of the 11-seat recomputation. For the largest name group this has probability 0.055%. Whether the 11 are all drawn from unused validators is not documented; this assumes they are.

The columns from 11 onward are a stress test of how fast repeated draws exhaust an attacker. They would describe a real path only if a result that survives one appeal can be appealed again before a larger committee, which the docs do not say. Sizes 5, 7 and 11 are documented. Sizes beyond 11 are not, so 13 (N + 2 applied to 11) and 23 (a doubling rule, 2N + 1, as Kleros uses) are assumptions shown for sensitivity. A committee the docs call "fresh" is not statistically independent of the earlier ones: it is drawn conditional on the identities already used, and the simulation draws it that way. Probability that the attacker holds a majority of every committee so far ([appeal_ladder.csv](data/appeal_ladder.csv), 200,000 draws per case):

| Case | 5 | then 7 | then 11 | then 13 (assumed) | then 23 (assumed) |
|---|---:|---:|---:|---:|---:|
| Largest name group, 11 validators | 17.5% | 0.89% | 0 (by construction) | 0 (by construction) | pool too small |
| Entrant, 10% in 24 | 5.2% | 0.11% | 0.0005% (1 draw) | 0 draws (below 0.002%) | 0 draws (below 0.002%) |
| Entrant, 20% in 55 | 24.6% | 5.0% | 0.74% | 0.10% | 0.008% |
| Entrant, 33% in 109 | 54.8% | 30.8% | 18.3% | 11.5% | 8.9% |
| Entrant, 50% in 223 | 82.9% | 72.2% | 67.1% | 63.9% | 63.5% |

(First-column values differ slightly from the tables above because each table is a separate run; the differences are within Monte Carlo error, as is 72.2% here against 72.4% in the entrant run. The 13 and 23 columns come from a second run of the same cases. "Below 0.002%" is the 95% upper bound for 0 of 200,000 draws; the single draw has a 95% interval of 0.0001% to 0.0028%.)

- **Repeated draws exhaust a group with few identities.** A group with 11 validators cannot fill 3 + 4 + 6 = 13 seats, so its three-in-a-row figure is zero by construction. That is a statement about this event only. It does not mean three rounds remove the risk from such a group: the two documented routes above remain (0.89% and 0.055%), and both depend on someone appealing. Given a first-round majority, the group holds the next 7 in 5.1% of draws.
- **Repeated draws stop helping when the attacker has most of the weight.** Later committees consume honest validators too. At 33% of stake the attacker's conditional chance rises each round (56% for the 7, 59% for the 11), and at 50% the fifth assumed round is won 99% of the time once the first four are.
- **Bradbury cannot seat the assumed 23.** Rounds of 5, 7, 11, 13 and 23 need 59 distinct validators and Bradbury has 48.
- **The attacker as appellant is not modelled.** An attacker who loses the first 5 can itself appeal and then needs the 7 to overturn an honest result, and after that the recomputation round. The chance of a majority of one 7-seat committee is about 2.7% for the 10% entrant and 21% for the 20% entrant (two-class approximation, [committee_size_finite_pool_exact.csv](data/committee_size_finite_pool_exact.csv)).
- **Bond.** The appellant, not the party whose result is challenged, posts the bond. The attacker still bears node operating cost, exposure to slashing and the opportunity cost of locked stake; none of these is modelled. The [appeal-economics study](../appeal-economics/) reports that 24 of Bradbury's 33 appeals carried 600 units per appeal validator (4,200 for a 7-seat appeal; "units" are raw amounts from the chain events, not reconciled with GEN), and that a failed appeal's bond goes to the appeal validators who voted with the majority. By inference, an attacker who also holds the appeal committee collects the honest appellant's bond.
- **Appeals are not automatic.** Someone has to notice and pay. Bradbury logged 33 appeals in the 4,988 transactions the [consensus-timing study](../consensus-timing/) scanned. That count describes ordinary testnet traffic; it cannot estimate how often a deliberately wrong result would be challenged. The figures above are conditional on an appeal being filed at every step.

### (d) Stake required

The amounts below are testnet GEN with no market price, and the stake is locked, not spent. The percentage of stake is more portable than the GEN amount, but it too depends on the stake distribution, the minimum, admission and the active-set size. Each row is the first scanned point at or above the target, so its actual simulated probability is a little higher (1.10% for the 13-validator row). Validators at exactly 42,000 GEN each, added to Bradbury ([cost_thresholds.csv](data/cost_thresholds.csv), [cost_curve_min_stake_identities.csv](data/cost_curve_min_stake_identities.csv)):

| Target chance per transaction | Majority of 5 | Majority of 5 and the leader | Majority of 5, then of the 7 |
|---|---|---|---|
| 1% | 13 validators, 546,000 GEN (5.5% of stake) | 16, 672,000 (6.7%) | 38, 1,596,000 (14.5%) |
| 10% | 34, 1,428,000 (13.2%) | 44, 1,848,000 (16.5%) | 70, 2,940,000 (23.9%) |
| 50% | 100, 4,200,000 (30.9%) | 155, 6,510,000 (41.0%) | 155, 6,510,000 (41.0%) |

The curve was scanned in steps of one validator up to 30, two up to 60 and five up to 200, so the grid resolution is two validators for rows above 30 and five for rows above 60. That is the spacing of the scan, not a statistical accuracy: each point also carries Monte Carlo error, and the 50% threshold for "5, then the 7" lies between 150 and 155 (the 150 point is just under 50%). The smallest possible attack, three validators and 126,000 GEN (1.3% of stake), wins a majority in 0.0055% of draws (11 of 200,000; 95% interval 0.0031% to 0.0098%), one in about 18,000 transactions.

**Transactions until one expected majority committee.** Bradbury settled 238 transactions in 8.87 hours in the [bradbury-consensus](../bradbury-consensus/) sample, about 644 a day ([expected_captures_per_day.csv](data/expected_captures_per_day.csv)):

| Stake share, maximum split | Transactions per expected majority | Expected majority committees per day | With the leader seat, per day |
|---:|---:|---:|---:|
| 5% | 133 | 4.8 | 2.9 |
| 10% | 19 | 33.9 | 21.0 |
| 20% | 4.1 | 157.9 | 102.5 |
| 33% | 1.8 | 353.0 | 244.2 |

In Budish's framing, the attacker's cost is stake that is locked and exposed, not spent, and the gain is the value of whichever transactions fall to a committee it holds, if it can also get a wrong result accepted and finalized there. The attacker does not choose the committee, but if it can submit transactions it can wait for a committee it holds. I have not estimated the value at risk per transaction or the loss of stake value after a visible attack, and this is a count of stake, not his equilibrium argument.

## Where GenLayer differs

- **Weight is concave in stake.** Algorand's sortition is additive, so splitting changes nothing, and Kleros draws in proportion to tokens. GenLayer's √stake makes splitting pay by √k. The staking page says the exponent "reduces concentration advantages" and does not discuss splitting. Sybil resistance therefore rests on the 42,000 GEN minimum, on any cap on the active set (the staking page says a maximum active-set size is governance-configurable; I did not read its current value), on whoever controls admission to Bradbury, and on the cost of running nodes. None of these is priced or modelled here: every entrant row assumes anyone can register any number of validators.
- **Committees are small.** The Sharding FAQ argues for samples of about 150 and OmniLedger for 600 at a 25% adversary; both concern different failure events from a single committee majority (see above), so the sizes are context, not a like-for-like comparison. GenLayer starts at 5. At a per-seat probability of 0.2, a 5-seat majority has probability 5.8%; for 50 seats the same strict-majority tail is 4.9 × 10⁻⁷ (the FAQ's table, which counts at least half, gives 2.09 × 10⁻⁶). The docs describe starting "with a small committee" and finalizing "an uncontested result after an appeal window".
- **The second line is optional and paid for by the defender.** Kleros also escalates on demand with juries of 2n + 1. GenLayer's documented growth is slower (5, 7, 11), appeal committees exclude validators already used, and the pool is small enough that repeated rounds run out of validators.
- **Majority, not supermajority.** The ethresear.ch figure above uses a two-thirds threshold and Algorand 68.5% of the expected committee; the Sharding FAQ table uses one half. Here a simple majority is assumed, three of five, and the leader's own seat counts.
- **Honest validators can be wrong together.** GenLayer validators run LLMs. The [vote-independence study](../vote-independence/) reports that a validator disagrees 37.5% of the time on Bradbury when at least one other validator in its round does, against a base rate near 1%; that 178 decisions across two deployments were settled by one vote; and that on the retired deployment (the earlier one on the same chain, which ran October 22 to November 30) the share of disagree votes on contested rounds ranged from 17% to 82% across validators. The [speed-vs-dissent study](../speed-vs-dissent/) reports that on the retired deployment validators agreed in 5.8% of votes cast when most of their committee dissented. An attacker therefore may not need three seats of its own. If each honest validator independently votes with a wrong result with probability q, the chance that the attacker leads and the result gets three of five votes is ([honest_agreement_sensitivity.csv](data/honest_agreement_sensitivity.csv)):

| Case | q = 0 | q = 0.058 | q = 0.20 |
|---|---:|---:|---:|
| Largest name group | 11.0% | 13.4% | 19.0% |
| Entrant, 10% in 24 | 3.2% | 4.8% | 8.8% |
| Entrant, 20% in 55 | 16.0% | 18.4% | 23.8% |

q has not been measured for a deliberately wrong result. 0.058 is the rate of agreeing with a minority outcome, which is not the same as agreeing with an objectively wrong one; 0.20 is illustrative; and the independence assumption is one the vote-independence study rejects (a validator disagrees 37.5% of the time when another in its round does). Independent draws understate that clustering, so these rows are a lower-variance baseline, not a prediction; the table shows direction only.

## Recommendations

These are of three kinds. Recommendations 5, 6 and 7 ask for publication and follow directly from gaps this study ran into. Recommendations 1 to 4 are protocol changes. Treat them as hypotheses: this study models committee majorities, and a protocol change should be tested first in a state-machine model of rounds, appeals and recomputation and in an economic model of how validators respond. Recommendation 8 is for contract builders.

1. **Cap one operator's seats below a majority (2 of 5).** For a declared operator this takes the single-operator majority from 17.4% to zero by construction. On the current table it would touch 17.3% of committees and remove 12.7% of the largest name group's seats; a cap of 1 would touch 51.7% and remove 45.2% ([operator_cap.csv](data/operator_cap.csv)). It needs an operator identity that the chain does not have today, and it does nothing against undisclosed common ownership, which is the case an attacker would choose.
2. **Decide what a new identity should cost.** The advantage of a minimum-stake identity over the existing set is √(208,711 ÷ minimum), on the epoch-10 stake table with weight taken as √(total stake) and alpha not applied. Holding it to 1.5 needs a minimum of about 92,800 GEN (3 current validators are below that); 1.25 needs about 133,600 GEN (9 below); removing it needs about 208,700 GEN (37 below). These are today's values of (ΣS ÷ Σ√S)² ÷ g² for an advantage factor g. Existing stakes grow each epoch, so a fixed minimum drifts out of date and the rule would have to be set relative to the stake table. A minimum of 208,700 GEN would put 37 of the 48 current validators below it, which is not practical as stated. A higher minimum also raises the bar for small honest validators and may reduce decentralisation. And the figures are computed against a fixed incumbent set: they are not an equilibrium result, since incumbents can split or restructure their stake too. The alternative is the exponent: with linear weight the 10% entrant's majority chance is 0.8% instead of 5.3%, at the price of the largest name group's rising from 17.4% to 34.9%. These pull in opposite directions, and the choice should be stated.
3. **Do not rely on committee size alone.** With no splitting gain, a large-pool binomial needs 5, 9 and 23 seats to hold a 10% attacker to 10⁻², 10⁻³ and 10⁻⁶; 13, 21 and 51 seats for 20%; 45, 79 and 185 for 33%. With the Bradbury splitting ratio, a 10% attacker needs 13, 21 and 51, a 20% attacker 65, 113 and 269, and a 33% attacker has a per-seat probability of 0.52, so no size works ([committee_size_needed.csv](data/committee_size_needed.csv)). With 48 honest validators set to Bradbury's mean weight (a two-class approximation; it gives 5.05% for 5 seats against 5.26% with real stakes), 11 seats hold a split 10% attacker to 0.77% and 21 seats to 0.026%; a split 20% attacker still wins 9.0% of 21-seat committees ([committee_size_finite_pool_exact.csv](data/committee_size_finite_pool_exact.csv)).
4. **Consider an automatic first appeal for a defined subset of transactions.** One 7-seat round drawn from the remaining validators multiplies the 10% entrant's probability by about 0.02 (5.3% to 0.11%) and the largest name group's by about 0.05 (17.4% to 0.89%). The factor is 0.20 at 20% of stake and 0.56 at 33%, so this helps only against small attackers. It is not free: a triggered transaction uses 12 seats in place of 5, which is 2.4 times the seats; compute, latency and fee cost need not scale the same way and were not measured. Candidate triggers for a protocol-funded second round: 3–2 results (which the vote-independence study already flags) and committees in which one operator holds the majority. A 3–2 trigger would cover most of a small attacker's majority committees if the honest validators dissent: 90% of the 10% entrant's majority committees have exactly three attacker seats, and 77% of the 20% entrant's ([majority_seat_counts_max_split.csv](data/majority_seat_counts_max_split.csv)). A trigger on transaction value is another option; it is not analysed here.
5. **Publish the selection algorithm and live parameters.** This report had to infer the sampling rule. A statement of the draw (sequential, weighted, without replacement, from which seed) and the current values of alpha, beta, the minimum stake and the maximum active-set size would turn the assumptions here into checks.
6. **Publish operator concentration per committee.** The share of rounds in which one operator holds a majority (25.3% of timed ordinary rounds in epochs 4 to 10, by name grouping, since the chain has no operator identity) is computable from public data and is a more direct decentralisation measure than stake share.
7. **Publish the committee sizes beyond 11 and what happens when the pool is exhausted.** With 48 validators, rounds of 5, 7, 11 and 13 use 36 of them.
8. **For builders.** At 10% of stake a split attacker would expect a majority committee every 19 transactions; a majority committee is not yet an accepted or finalized wrong result. A contract that moves value should treat an accepted 5-seat result as provisional until the appeal window closes, and that only protects it if someone appeals. For high values it should be designed so that someone has both the reason and the funds to appeal.

## What a fuller treatment would add

- **A protocol-faithful state-transition model.** Leader rotation, votes, timeouts, appeals and recomputation as a branching process, so that acceptance and finalization of a wrong result can be computed and not only committee majorities.
- **Constrained entry.** The deployed active-set cap, the admission policy and the two-epoch activation delay, in place of the open-entry assumption.
- **Identifying the sampler.** Tests of individual inclusion frequencies and of pairwise co-selection, which can tell sampling schemes apart where the Labs-seat count cannot.
- **A better make-up test.** An epoch-stratified parametric bootstrap in place of the pooled chi-square, and validation on a later epoch window that played no part in choosing the model.
- **Exact enumeration on small heterogeneous pools**, comparing the full distribution of committee composition with the simulation, beyond the equal-weight and two-class cases checked here.
- **Rare-event estimation by importance sampling** for the cells that now rest on zero or a handful of draws.

## How this was reviewed

Drafted from the files in `data/`, then reviewed by an independent Claude instance with access to the repository and the cited pages. That review re-ran `capture.py` and got byte-identical outputs; recomputed the hypergeometric cases exactly; recomputed the weighted cases with a different algorithm and seed at 1,000,000 draws (5.23% against 5.26% for the 10% entrant); traced the 885 of 3,503 count to `consensus-timing/data/stats.json`; and opened the GenLayer docs pages, the ethresear.ch thread and the Sharding FAQ mirror. It found no number in the text that disagreed with the data files. It required 17 changes, which were made. The substantive ones:

- The lead now says the 3,503 rounds are timed ordinary rounds of epochs 4 to 10, and the filter is listed as a limit.
- Open entry and no cap on the active set are stated as an assumption; the staking page says a cap is configurable.
- The exponent is described as documented and the sampling scheme as assumed; the claim that the test supports the without-replacement form was withdrawn.
- "Matches the chain" became "not rejected", with the 1.3-point shortfall on the majority cell stated.
- GEN amounts carry the note that testnet GEN has no market price and that stake is locked, not spent.
- The figures are marked as a snapshot of the epoch-10 stake table.
- Recommendation 2 says a fixed minimum drifts and that the largest value is impractical; recommendation 4 gives the weaker factors at 20% and 33% and its cost in seats, and the validator-age trigger was removed; recommendation 8 no longer says finality is enough.

The exponent 0.4 and 0.6 make-up models and the count of three-seat majorities were added to the script at the reviewer's request. The Algorand, OmniLedger, Kleros and Budish figures were not re-opened in that review.

ChatGPT review (December 3, 2026): it opened the published README and asked for a major revision; I applied all 10 of its points, three of them with a correction noted below:

- Holding a majority, getting a wrong result accepted and getting it finalized are now separated after the lead and in the recommendations.
- The appeal ladder is relabelled a consecutive-committee stress test, with the two documented routes (survives one appeal; overturned and recomputed) described first.
- The 31% statement is limited to this stake snapshot and to the large-pool approximation.
- The make-up test's limits are extended (outcome-defined active set, filtered rounds, time dependence, pooled epochs, mismatched denominators), and "upper bounds" was withdrawn.
- Simulated zeros carry a 95% upper bound, the 12-of-12 validation is described as a sanity check, and "accurate to" became grid resolution.
- Over-claims were removed or qualified: stake percentage "carries over", "costs the attacker nothing beyond stake", "simplest scheme that fits", "largest operator", the leader as necessary, the appeal count as a challenge rate, the 5.8% parameter, and the minimum-stake figures as an equilibrium.
- The Algorand, OmniLedger, Kleros and Budish descriptions were narrowed, and the published version of Budish's paper was added after I confirmed the reference.
- Recommendations are sorted into publication requests and protocol hypotheses, and a section on what a fuller treatment would add was written.

Corrections to its points: for 0 of 200,000 draws I quote the two bounds the files and the rule of three give, 0.0019% (two-sided Wilson) and 0.0015% (one-sided), not the review's rounded figure. It said the Sharding FAQ was described with two thresholds; the two-thirds figure is the ethresear.ch thread's, and the text now says which source uses which. It said a table still shows probabilities falling beyond 31%; the single-committee table at 33% rises with size, and the falling figures are for several committees in a row, so the text now states both. I did not adopt: none. No number in the data files changed.

Gemini review (December 3, 2026, given the full text): 8 points; applied 7:

- The honest-agreement table and the Limits now say its independent draws understate clustering and are a baseline, not a prediction.
- The two bounds for zero-hit cells are named: 0.0015% one-sided (rule of three) and 0.0019% two-sided Wilson.
- The 2.23 ratio and the √(208,711 ÷ minimum) formula are tied to the epoch-10 stake table, and the text says alpha is not applied and what that would change.
- The appeal finding is worded as what is computed, not as a strength of defence.
- The Algorand and OmniLedger figures are marked as the papers' example parameters, and Budish is described as an equilibrium condition that is not reproduced here.
- The Limits say a supermajority or quorum rule would change every majority figure.
- A paragraph for newcomers was added near the top: how a round works, what ordinary, rotation and replacement mean, why splitting adds weight, and that "cost" means GEN staked.

Rejected: the claim that the entrant-stake rows are inconsistent. They are shares of the post-entry total: 2,344,206 ÷ (9,376,822 + 2,344,206) = 20.0%, and likewise 493,517 gives 5.0%, 1,041,869 gives 10.0% and 4,618,435 gives 33.0%. I added a sentence saying so where the rows are introduced. No number in the data files changed.

## Limits

- **This is a model.** No committee is known to have been captured, and nothing here is evidence that any operator has voted as a bloc or misused a majority. The only observational result is the count of Labs seats per committee, which is about seats.
- **The sampling scheme is assumed.** The exponent is documented (beta = 0.5); the sampling scheme is not. Under this scheme the make-up test rejects exponents 0.4 and 0.6 (χ² = 85 and 40 on 5 df), which is tighter than the stake-economics fit, but that depends on the assumed active set and stake lag. Sequential weighted sampling without replacement is the scheme assumed. The make-up test does not reject it, but no competing scheme was tested and other schemes with similar marginals are possible. The contract source is not public.
- **The make-up test is approximate and not independent of the earlier fits.** It uses the same chain history that motivated the exponent, so it adds a check of the joint distribution, not new data. The active set in each epoch is defined from the same seat data. The excluded rounds (appeals, rotations, replacements, timeouts, missing timestamps) may depend on committee composition. Rounds are treated as independent, though consecutive rounds share stakes and conditions. Epochs have different stake tables and are pooled into one Pearson statistic, and the epoch weights use 3,582 ordinary rounds while the observed counts cover 3,503. For these reasons the chi-square reference distribution is only approximate, and I have not established the direction of the bias in the p-values. Two stake lags were tried (p = 0.55 and 0.34); with one degree of freedom removed for a fitted parameter these are 0.41 and 0.23. Non-rejection at n = 3,503 does not distinguish sampling schemes with the same marginals.
- **The observed count is filtered.** It excludes rounds with a leader timeout, rotation, replacement or appeal, and ordinary rounds without a timestamp. If the excluded rounds contain fewer Labs seats, 25.3% overstates the all-rounds share; I have not measured by how much. Epochs 2 and 3, where every committee was all-Labs, are also excluded.
- **"GenLayer Labs" is a grouping by on-chain name.** Common control is an inference from names. GenLayer Foundation (one validator, 142,408 GEN, 1.5% of stake) is counted as a separate, honest validator. Other operators may run several validators under different names, so "largest" means largest visible by name.
- **Majority threshold and ladder sizes.** A simple majority is assumed; the docs say "required majority" without a number. A supermajority or quorum rule on Bradbury would change every majority figure in this report. Sizes beyond 11, whether the recomputation round is entirely fresh, and whether a failed appeal can be followed by another appeal of the same result are not documented. The consecutive-committee table treats every round as a hurdle the attacker must clear and assumes an appeal is always filed; only its first two columns correspond to a documented path.
- **The entrant model is static.** Stake is added at once and is active immediately. The docs give a two-epoch activation delay, and the stake-economics study shows rewards changing every validator's stake each epoch. Other validators do not respond, split or delegate.
- **Delegation is ignored.** The script takes weight as √stake and does not apply alpha. The documented weight is (0.6·self + 0.4·delegated)^0.5, so delegated stake buys less weight per GEN than self-stake. An attacker using delegation would do worse than modelled; an attacker attracting honest delegations would do better.
- **Open entry is assumed.** Every entrant row assumes anyone can register any number of validators. A cap on the active set or a gate on admission would remove the rows that need more validators than it allows.
- **The figures are a snapshot.** Every GEN figure and the 2.23 ratio are for the epoch-10 stake table. The stake-economics study reports rewards of about 0.88M GEN per epoch on 9.4M of stake, about 9% per epoch, which raises the advantage of a minimum-stake identity each epoch.
- **Costs are in testnet GEN.** No price, no node running cost, no slashing and no loss of stake value after an attack are included. Stake is not spent by attacking in this model.
- **The traffic rate is a nine-hour sample** (238 transactions) and reflects testnet traffic.
- **Honest errors are drawn independently.** The honest-agreement table gives each honest validator the same independent chance q of voting with a wrong result. The vote-independence study rejects independence, and correlated errors would make both very good and very bad committees more common than the table implies. Its rows are a lower-variance baseline, not a prediction.
- **Only committee majorities are modelled.** Getting a wrong result accepted also needs a wrong proposal (from an attacker in the leader seat, reported separately, or from an honest leader that is wrong) and the votes for it. Getting it finalized also needs a transaction worth attacking and no successful appeal within the window. Neither is a figure in this report. An attacker with fewer seats can still delay or block rounds; that is not modelled.
- **Monte Carlo error.** Probabilities below about 10⁻⁴ rest on a handful of draws (the three-validator row is 11 draws of 200,000; the 10% entrant's third round is 1). A cell showing 0 of 200,000 draws means below about 0.002% at 95%, not zero. Thresholds in the cost table are read from a noisy curve; near 1% the standard error is about 0.02 percentage points.
- **Literature.** Each source was read through an automated extraction of the page, not line by line. The Sharding FAQ was read from a mirrored copy in which the formula is an image; its table was checked by reproducing four cells, which match a tail of "at least half" with p = 1/3 for the row labelled 0.33. Figures quoted from the papers should be checked against the originals before being relied on.

## Sources

- Buterin, "Sharding FAQ", read from a mirror: <https://www.github.com/elastos/Elastos.ELA.SideChain.ESC/wiki/Sharding-FAQ>
- "Security level of random sampling with sharding", ethresear.ch: <https://ethresear.ch/t/security-level-of-random-sampling-with-sharding/6230>
- Gilad, Hemo, Micali, Vlachos, Zeldovich. "Algorand: Scaling Byzantine Agreements for Cryptocurrencies." SOSP 2017: <https://people.csail.mit.edu/nickolai/papers/gilad-algorand.pdf>
- Kokoris-Kogias, Jovanovic, Gasser, Gailly, Syta, Ford. "OmniLedger: A Secure, Scale-Out, Decentralized Ledger via Sharding." IEEE S&P 2018: <https://eprint.iacr.org/2017/406>, <https://infoscience.epfl.ch/record/255586/files/omniledger.pdf?version=1>
- Kleros white paper: <https://kleros.io/whitepaper_long_en.pdf>
- Budish. "The Economic Limits of Bitcoin and the Blockchain." NBER Working Paper 24717, 2018: <https://www.nber.org/system/files/working_papers/w24717/w24717.pdf>. Published version: Budish, "Trust at Scale: The Economic Limits of Cryptocurrencies and Blockchains." Quarterly Journal of Economics 140(1), 2025, 1–62: <https://doi.org/10.1093/qje/qjae033>
- GenLayer docs, read December 3, 2026: [appeals](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/appeal-process), [staking](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/staking), [optimistic democracy](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy), [protocol randomness](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/protocol-randomness).
- Earlier reports in this repository: [bradbury-consensus](../bradbury-consensus/), [stake-economics](../stake-economics/), [full-history](../full-history/), [consensus-timing](../consensus-timing/), [appeal-economics](../appeal-economics/), [vote-independence](../vote-independence/), [speed-vs-dissent](../speed-vs-dissent/).

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
