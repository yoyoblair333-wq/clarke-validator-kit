# When is it rational to be honest? An agent-based mechanism audit of GenLayer's validator incentives

> **Note for reviewers.** This is a model of incentives, not a report of misbehaviour: no validator was observed copying, nothing here probes or attacks the network, and every input comes from public chain data and GenLayer's own docs. Its purpose is to help tune rewards before mainnet, with the strongest fix (canary rounds using the idleness ban GenLayer already has) costed out. Several inputs are assumptions and are labelled as such, chiefly the GEN value of an appeal bond on Bradbury; if the team can confirm that figure or would like any wording changed, I will update this repository the same day.

**I simulated Bradbury's 48 validators under GenLayer's documented and measured rules, calibrated and checked against on-chain data from earlier studies here. In this model, nothing Bradbury pays rewards running the LLM. Inflation, effectively all validator income, follows stake, not votes, and fees are near zero. So a validator that agrees with the leader without checking earns as much as one that checks, and saves its LLM bill: the break-even LLM cost is about zero. This covers LLM (non-deterministic) work; deterministic-violation tribunals, which the model leaves out, add a cost to copying deterministic results. Of the changes tested, canary rounds enforced with the existing idleness ban helped most: 6 per epoch raised the break-even to 53 GEN per call. They do not deter bribery, and their rate of false flags on honest validators is unmeasured. No validator was observed copying.**

Date: December 3, 2026. Data: no new chain reads; every input is a file from an earlier study in this repository. Code: [`abm.py`](abm.py) (the model), [`calibration.py`](calibration.py) (inputs and validation), [`experiments.py`](experiments.py) (all runs), [`charts.py`](charts.py), [`tests/`](tests/) (16 tests). Outputs: [`data/`](data/); [`data/summary.json`](data/summary.json) holds the validation figures, every lever result and the review's sensitivity checks ([`data/sensitivity.csv`](data/sensitivity.csv)). Units: stake, slashes, bonds, bribes and inflation are testnet GEN, which has no market price. The LLM cost `c` is GEN per call and is a free parameter; I also express it relative to the inflation paid per organic seat, `u` = 883,369 GEN ÷ (605 × 5) = 292 GEN.

For readers new to GenLayer: in each round one validator, the leader, runs a transaction (usually with an LLM) and proposes a result; the committee of five, leader included, commits votes blind and then reveals them, and a majority accepts or rejects. An accepted result can be appealed to seven fresh validators for a bond; if they overturn it, the appellant gets 2.5 times the bond back and eleven fresh validators recompute. Validators earn inflation every epoch (a flat share plus a share proportional to √stake) and a fee per seat; missed duties are strikes, and three strikes in an epoch mean a ban.

## Key numbers

| Question | Answer in this model | Where |
|---|---|---|
| Is lazy copying profitable at current parameters? | Yes, at any positive LLM cost: the break-even is about zero. It is −0.11 GEN per call (CI −0.15 to −0.06) with the assumed 500 GEN appeal bond, and −2×10⁻¹¹ GEN with a fee-sized bond | [levers.csv](data/levers.csv), [sensitivity.csv](data/sensitivity.csv) |
| Why? | Inflation follows stake, not votes; fees are ~10⁻⁹ GEN per seat; the only other vote-linked flow, failed appeal bonds, goes to appeal voters who agree with the original result, which slightly favours agreeing if bonds are sizeable | §4.1 |
| What happens over time | At c = 1% of `u` (2.9 GEN) honest share falls to 0.46 (CI 0.35 to 0.58) after 150 epochs; at 10% of `u`, 0.05 | [evolution_grid.csv](data/evolution_grid.csv) |
| What that costs in correctness | Organic transactions finalized with a wrong result: 0.77% all-honest, 1.48% all-lazy (under the labelling assumption in §2) | levers.csv |
| Which cartel size flips outcomes? | Subtle manipulation: none; any cartel that leads gets 81–99% of its own proposals through. Gross manipulation: a cartel-led target passes 50% of the time at 20% of stake, or at under 2.5% if half the other validators are lazy | [cartel.csv](data/cartel.csv) |
| Does a cartel pay a penalty? | Not under today's non-deterministic rules: it pays no vote-linked penalty, and with the assumed 500 GEN bond it also collects failed appeal bonds (net +56 GEN per capture at 10% of stake) | [cartel_penalty.csv](data/cartel_penalty.csv) |
| Does the appeal mechanism deter griefing? | Yes: an indiscriminate appeal succeeds 0.17% of the time and loses 99.6% of its bond. It turns profitable only when about 90% of validators vote at random | [griefing.csv](data/griefing.csv) |
| Does it reward correct appeals? | Not enough, if Bradbury's contested rounds are real errors (the labelling assumption): an appeal of such a result succeeds 26% of the time, below the 40% a 2.5× payout needs; with 25% lazy validators, 13% | griefing.csv |
| Best single change tested | Canaries enforced with the idleness ban: break-even 53 GEN per call at 6 per epoch, 232 at 30, 267 at 60. Not sensitive to the bond or to copier timeouts; honest false flags rise with the unmeasured honest miss rate (1.3 per epoch across 48 validators at 60 per epoch and a 25% miss rate) | levers.csv, sensitivity.csv |
| Against bribery | Canaries: no effect (reservation bribe −10.6 GEN, below zero only because of the assumed bond). Overturn slash of 5% with every dissent appealed: 839 GEN per vote | [bribery.csv](data/bribery.csv) |

Every interval is a 95% interval over Monte Carlo seeds (percentile bootstrap for ratios, normal approximation for means). Every run is seeded from `20261203`.

## 1. The method, and where it comes from

Two lines of work set the frame. The **verifier's dilemma** (Luu, Teutsch, Kulkarni and Saxena, CCS 2015, as described in this repository's [speed-vs-dissent](../speed-vs-dissent/) and [canary-transactions](../canary-transactions/) studies) says that when checking is costly and unchecked acceptance is paid the same, rational participants skip the check; Felten's attention-challenge posts (Offchain Labs, 2019, as summarised in the canary study) give the condition P·A > C for a penalty-based fix. **Evolutionary game theory** supplies the dynamics: the replicator equation (Taylor and Jonker, 1978) and pairwise-comparison imitation with a Fermi switching probability (Szabó and Tőke, 1998; Traulsen, Nowak and Pacheco, 2006), whose zero-noise limit is "imitate the better". I did not re-open these sources for this study; I use only the standard definitions.

What I take from them: (1) write down every payoff flow the protocol creates, and price checking as a cost `c`; (2) find the break-even `c*` at which a deviant out-earns an honest validator, holding everyone else fixed (the invasion test); (3) let strategies spread by imitation over many epochs to see where the population goes and how fast; (4) change one rule at a time and see how far `c*` moves. The model is calibrated on what this repository measured, and validated on aggregates it did not use for fitting.

## 2. The model

**Population.** The 48 Bradbury validators with their stake after the epoch-10 prime ([stake-economics](../stake-economics/data/bradbury_epochs.json); 9,376,822 GEN, all self-stake), each with its own measured timeout rate ([validator-reliability](../validator-reliability/data/bradbury.json); 1.1% for the two untabled ones). Stakes are held fixed during runs (no compounding), so payoffs are per-epoch flows.

**One epoch** ([`abm.py`](abm.py), `Model.run_epoch`):

| Step | Rule | Source |
|---|---|---|
| Traffic | 605 organic transactions | fee-split: mean of full epochs 2–9 |
| Committee | 5 validators drawn without replacement, weight √stake; leader a uniformly random seat | docs; full-history (uniform leader); committee-capture (scheme) |
| Proposal | An honest leader's result falls in one of three classes: acceptable (98.52%), split (1.24%), rejected (0.24%) | validator-accuracy three-class fit to 4,731 Bradbury rounds (a fit to vote patterns; the two-class version is rejected there) |
| Honest vote | Disagree with probability 0.0011, 0.396 or 1.0 by class; time out at the validator's own rate | validator-accuracy; validator-reliability |
| Majority | 3 of 5 agree accepts, 3 disagree rejects; otherwise, or on rejection, a new leader and committee, up to 3 rounds | **Assumption:** docs say "majority" without a threshold; rotation count and committee renewal assumed |
| Fees | Majority-side seats get the fee; the minority and timeouts get nothing; the leader gets one extra fee on acceptance. Fee per seat 10⁻⁹ GEN | speed-vs-dissent (minority unpaid, 50 rounds), fee-split (fee size, leader share) |
| Appeal | Filed with probability 0.25 on an accepted round with any disagree vote and 0.003 on a unanimous one; 7 validators not used in the round re-check the original proposal; 4 of 7 disagree overturns | docs (N + 2, fresh, "majority differs"); **assumption:** filing rates, tuned to Bradbury's 33 appeals per 4,988 transactions; 4 of 7 with timeouts counted against |
| Appeal money | Bond 500 GEN. Overturn: appellant +1.5 bonds, original round's fees withdrawn, 11 fresh validators recompute and that result is final. Upheld: appellant −1 bond, split among appeal voters who agreed with the original result. The appellant's separate induced-work funding is not modelled | docs and appeal-economics (1.5× profit in 365 of 365; failed bond to majority-aligned appeal voters in 206 of 207; first round unpaid in 312 of 356). **Assumption: the 500 GEN bond** (docs CLI example `500gen`). Bradbury's bond events are in the same units as fee payouts (fee-split adds forfeited bonds into validator payouts), which at fee-split's implied price would make a 4,200-unit bond about 10⁻⁸ GEN; the units are unreconciled, so §4.1 reports both |
| Idleness | A missed duty is a strike; each strike slashes 0.8% of self-stake; three in an epoch ban the validator for that epoch and the next, with no inflation in either. A vote timeout is not a strike (Bradbury recorded 24 strikes against roughly 270 timed-out seats); copiers never time out by default (`copier_timeouts` switches this) | docs slashing page; three-strikes, stake-economics (0.8% = 80% of 1% with no delegators) |
| Inflation | Pool 883,369 GEN; one sixth equal per non-banned validator, the rest by √stake; no dependence on votes | docs economic model (75% to stake pools by selection weight, 15% to validator owners); stake-economics (this rule reproduces every Bradbury reward within 0.3% from stake alone); validator-earnings |
| Canaries (when on) | n rounds per epoch whose leader result is wrong on purpose, plus n positive controls whose result is right; the four non-leader seats are scored; flag on 3 misses and a 50% miss rate in a rolling 3-epoch window; a flag costs 0.8% of self-stake and, by default, the idleness ban | canary-transactions specification (a proposal, not implemented). **Assumptions:** honest miss rate 5% (the canary study's proxies range from 5.8% to 25.6%; 10% and 25% are in sensitivity.csv), false-dissent rate 1%, copiers cannot tell canaries from organic traffic, and a flag triggers the idleness ban |

**Strategies.** *Honest*: executes every seat (one LLM call each) and votes as above. *Lazy copier*: as a non-leader always agrees with the leader and makes no call; as leader it executes. Commit-reveal means it cannot copy other votes, so copying the leader is the only copying available. *Random voter*: no call, votes agree or disagree with equal probability. *Flaky*: honest, but misses each duty with probability 5%. *Cartel*: a block of new validators at the 42,000 GEN minimum (as in committee-capture) that, when one of its members leads a target transaction (10% of traffic), proposes a wrong result and votes for it, and otherwise behaves honestly. *Bribe-taker*: honest, except on a briber's target transactions, where it proposes (as leader) or votes for the briber's wrong result for a fee per vote and makes no call. *Griefer*: an outside appellant that appeals a share of all accepted results at random.

**What "wrong" means.** Bradbury has no ground truth. I label the split and rejected classes of the validator-accuracy fit as rounds whose leader result is wrong, and the acceptable class as right. That study warns that its classes are inferred from vote patterns and that its two-class model is rejected; this labelling is the main assumption behind every correctness figure, though not behind the payoff comparisons in §4.1, which depend on it only through appeals. A cartel's or briber's wrong result is either *subtle* (honest validators object with the split-class probability, 40%) or *gross* (95%).

**Payoffs.** For each validator and epoch: fees + bond shares + bribes − `c` × calls − slashes + (inflation received − inflation it would have received had nobody been banned). The last term is zero unless bans occur; it captures the zero-sum effect of a ban.

**Invasion test.** Paired runs with the same seed: the whole population honest, and the same population with 8 randomly chosen validators switched to the deviant strategy (40 seeds × 30 epochs). For those 8, `c*` = (payoff as honest − payoff as deviant, at `c` = 0) ÷ (calls as honest − calls as deviant). The deviant out-earns honesty when `c` > `c*`. The *re-entry* threshold runs the same test the other way: in an all-lazy population, an honest validator out-earns the copiers when `c` is below it.

**Evolution.** Each epoch every validator revises with probability 0.1. With probability 0.02 it mutates to a random strategy; otherwise it compares its smoothed payoff per expected seat with a random peer's and copies the peer with probability 1 / (1 + exp(−Δ/κ)), κ = 0.01 `u`. 24 seeds × 150 epochs per cell; I report the mean of the last 30 epochs.

## 3. Calibration and validation

What was fitted, and what was checked against data the fit did not use:

| Check | Observed | Simulator | Used in fitting? |
|---|---|---|---|
| Labs-named seats per 5-seat committee, epochs 4–10 (3,503 rounds) | 25.3% with 3 or more | 24.0%; χ² = 3.5 on 5 df, p = 0.63 | No (selection rule only) |
| Reward Gini among earners, epoch 10, run forward with compounding from the epoch-4 stakes | 0.1157 | 0.1156 | No |
| Stake Gini, epoch 10, same forward run | 0.263 | 0.263 | No |
| Per-validator reward, epochs 5–10, rule on recorded lagged stakes | | largest error 0.33%, median 0.008% | No |
| Labs-named group holds a 5-seat majority, epoch-10 table (committee-capture) | 17.4% (model there) | 17.4% | No (independent code) |
| Entrant with 10% of stake in 24 validators holds a majority (committee-capture) | 5.3% (model there) | 5.2% | No |
| Always-agree validator flagged within 3 epochs, canary study's binomial | 99.8% (60/epoch), 7.5% (6/epoch) | formula gives 99.77% and 7.47%; at this table's median outside seat rate, simulated 100%, 96.5% and 16.8% against analytic 99.99%, 97.2% and 15.5% (400 runs each) | No |
| Disagree-vote counts per complete 5-seat round | 98.08% unanimous agree | 98.07% | **Yes** (in-sample) |
| Share of disagree votes cast in the minority, complete rounds | 40.7% | 40.8% | Implied by the same counts |
| Appeals per 4,988 transactions | 33 | 29.7 | **Yes** (filing rate tuned) |
| Overturned appeals per 4,988 transactions | 0 | 2.4 | No: a tension (Poisson probability of 0 given 2.4 is about 9%) |

![Validation](charts/validation.png)

The selection and reward modules reproduce the chain closely. The vote module reproduces the split counts because it is fitted to them; it cannot be validated on votes without per-validator vote records, which the repository does not hold (validator-accuracy, section "What data exist"). The overturn count points the same way as the appeal-economics finding that Bradbury's 33 appeals produced no overturn: either fewer appeals target split rounds than assumed, or split rounds are less often wrong than the labelling says, or the appeals were tests.

## 4. Results

### 4.1 Lazy copying is profitable at current parameters

At Bradbury's rules the break-even LLM cost is **about zero**: a copier earns what a checker earns and keeps its LLM bill, so it earns more at any positive cost. With the assumed 500 GEN bond the break-even is slightly below zero, **−0.11 GEN per call (CI −0.15 to −0.06)**; with a fee-sized bond (10⁻⁸ GEN, the reading the fee-split units suggest) it is −2×10⁻¹¹ GEN, which is zero for any practical purpose ([sensitivity.csv](data/sensitivity.csv)). The sign of the headline does not depend on the bond; only the small negative part does. Three facts produce this:

- **Inflation does not depend on votes.** The docs route stake-pool inflation by selection weight and the operations share per validator; stake-economics reproduces every Bradbury reward to within 0.3% from stake alone. It is 883,369 GEN per epoch against fees of about 10⁻⁹ GEN per seat ([fee-split](../fee-split/), [validator-earnings](../validator-earnings/)). A vote can change a validator's inflation only through a ban, and votes do not cause bans.
- **The minority forfeit is too small to matter, and points both ways.** A checker loses the fee when it dissents alone; a copier loses it when the majority rejects or an appeal overturns (the docs' "forfeit the applicable reward or receive a negative fee adjustment"). At 10⁻⁹ GEN either way, neither counts.
- **The only other vote-linked flow rewards agreeing.** A failed appeal's bond goes to the appeal voters who sided with the original result (docs; appeal-economics, 206 of 207). Most appeals fail, so a copier, which never dissents, collects slightly more bond shares than a checker. This is the whole of the negative break-even and scales with the bond: 50 GEN gives −0.011, 50,000 GEN gives −13. Sharing a failed bond among all revealing appeal voters removes it (−0.03, CI −0.08 to +0.01) but adds no reward for checking.

**What the result depends on.** It needs the copier to see the leader's proposal before it commits, which the protocol provides (validators compare against the leader's result), and nothing to observe that it skipped the call. I checked the existing mechanisms that could notice: idleness strikes do not (a copier answers instantly; letting copiers time out at their own measured rate leaves the break-even at −0.11, sensitivity.csv); leader rotation does not (as leader, the copier executes); appeals cost it only the negligible fee when they overturn. One documented mechanism the model leaves out is the **deterministic-violation tribunal** (docs, Consensus v0.6): when a leader's deterministic result hash is convicted, jurors who agreed with it are slashed 1%. That prices copying on deterministic work, but only when a leader is wrong, and it does not apply to non-deterministic LLM output, where the cost of checking lies; a validator that executes deterministic code and skips its LLM calls is not exposed. Whether tribunals ran on Bradbury is not measured in this repository.

The **random voter** is worse off than the copier under today's rules (break-even −5.0 GEN), because it dissents in upheld appeals and loses bond shares. The **flaky** validator pays heavily: its bans and slashes outweigh saved calls unless an LLM call costs more than 724 GEN (CI 714 to 734).

**Over time.** Imitation carries the population to copying. At `c` = 1% of `u` (2.9 GEN) the honest share after 150 epochs is 0.46 (CI 0.35 to 0.58) and still falling; at 10% of `u` (29 GEN) it is 0.05, with copiers at 0.72. As copiers spread, the share of organic transactions finalized with a wrong result rises from 0.77% (all honest) to 1.44% at `c` = 10% of `u` and 1.49% at 50%, close to the 1.48% of an all-copier network, which accepts every wrong proposal it sees.

![Evolution](charts/evolution.png)

The direction is robust; the speed is not. With weaker selection (κ = 0.1 `u`) or slower revision and mutation (0.05 and 0.005), the honest share at `c` = 1% of `u` is still 0.88–0.97 after 150 epochs ([evolution_robustness.csv](data/evolution_robustness.csv)), because copiers appear rarely and spread slowly. The invasion test, not the trajectory, is the result to rely on: under these rules no payoff pulls the population back toward checking.

**In the fee-dominated counterfactual** (fee per seat equal to the inflation per seat, roughly what a network with priced traffic might look like) the copier still wins at any `c` ≥ 0 (break-even −5.3 GEN), because a checker that dissents alone forfeits a fee that now matters. Making fees matter does not reward checking while the minority is unpaid. Paying the minority does not help either (−0.14): it removes a penalty on dissent without creating a reward for it.

### 4.2 Cartels

A cartel enters with x% of total stake, split into validators at the 42,000 GEN minimum (the most damaging case in [committee-capture](../committee-capture/)), and corrupts the transactions it leads among the 10% it targets.

![Cartel](charts/cartel.png)

- **Subtle manipulation has no threshold.** If honest validators object only as often as they do in Bradbury's contested rounds (40%), a cartel leader needs two of four honest votes and usually gets them: 81% of its own proposals are finalized at 2.5% of stake and 90% at 10%. Its capture of all target transactions then tracks its share of leader seats: 4.2% at 2.5% of stake, 18% at 10%, 35% at 20%.
- **Gross manipulation has a threshold, and copiers remove it.** With honest others, a cartel-led target passes 3% of the time at 2.5% of stake, 20% at 10%, 50% at 20% and 91% at 40%. With half the other validators copying, the same figures are 70%, 84%, 94% and 99%.
- **The cartel pays no vote-linked penalty for its captures.** Under today's rules for non-deterministic work nothing charges it, and with the assumed 500 GEN bond it also collects failed bonds from honest appellants: its net from fees, bonds and slashes is +56 GEN per captured transaction at 10% of stake, +192 if every dissent is appealed. Fees are negligible and there are no slashes without an overturn slash, so with a fee-sized bond this net is about zero (not separately run). A 5% overturn slash with every dissent appealed turns that into a cost of 381 GEN per capture at 10% (617 at 5%, 161 at 20%).
- **In the evolutionary run** with a 10% gross-manipulating cartel and `c` = 1% of `u`, the cartel's capture rate rises from 4.2% to 11.3% (CI 9.1 to 13.4) of its targets as copiers spread to 0.29; with 60 canaries per epoch it stays at 4.3% and copiers stay below 1% ([evolution_adversaries.csv](data/evolution_adversaries.csv)).

### 4.3 Appeals and griefing

![Griefing](charts/griefing.png)

- **Indiscriminate griefing is deterred.** An appeal against a random accepted result is overturned 0.17% of the time in an honest population and loses 99.6% of the bond on average. The bond goes to the appeal voters, so griefing subsidises them. It becomes profitable only when about 90% of validators vote at random (expected return +0.01 bonds per appeal at 90%, +0.27 at 100%).
- **Correct appeals may not be rewarded enough.** The 2.5× payout breaks even at an overturn probability of 1 ÷ 2.5 = 40%, before the appellant's induced-work funding, which the model leaves out and which only raises that bar. An appeal of a result that is wrong (in the labelling above) is overturned 26% of the time (CI 21 to 31%) by seven honest validators and returns −0.35 bonds on average. Calibrated honest validators dissent on a split-class result only 40% of the time each, so a 4-of-7 majority against it is uncommon. This finding rests on the labelling assumption: if split-class rounds are mostly reasonable disagreements rather than errors, they should not be overturned, and Bradbury's zero overturns in 33 appeals (§3) lean that way. Read it as: for errors that calibrated validators catch only some of the time, the payout does not cover the appellant's risk.
- **Copiers weaken the correction path.** With 25% copiers the overturn rate for wrong results falls to 13%, with 50% to 8%, and with all copiers to zero, because a copier on an appeal committee upholds the original result.

### 4.4 Bribery

A briber pays a fee per vote to bribe-takers, who propose or vote for its wrong result on 10% of transactions. The reservation bribe is the payment at which bribe-taking breaks even with honesty at `c` = 0.

| Rule set | Reservation bribe (GEN per vote) |
|---|---|
| Bradbury rules | −9.0 (−10.0 to −8.0): bribe-takers out-earn honest validators even unpaid, through bond shares under the assumed 500 GEN bond; about zero with a fee-sized bond, since nothing else is at stake (not separately run) |
| Every dissent appealed | −27.5 |
| Overturn slash 1% | 46.5 (37.4 to 55.7) |
| 60 canaries per epoch | −10.6: canaries do not see bribery, since bribe-takers check canaries honestly |
| Overturn slash 5%, every dissent appealed | 839 (773 to 905) |

In the evolutionary run at `c` = 1% of `u` and 100 GEN per vote, bribe-takers reach 0.33 of validators, 0.41 even with 60 canaries per epoch, and 0.01 under the 5% overturn slash with every dissent appealed.

### 4.5 Which single change helps most

![Levers](charts/levers.png)

| Single change | Lazy break-even `c*`, GEN per call (95% CI) | Random-voter `c*` | Honest re-entry below | Wrong finalized, all honest |
|---|---|---|---|---|
| Bradbury rules | −0.106 (−0.147 to −0.064) | −4.97 | 0.088 | 0.77% |
| Fees = inflation per seat | −5.32 (−7.4 to −3.24) | 144 | −9.87 | 0.76% |
| Pay minority voters | −0.141 (−0.176 to −0.104) | −4.96 | 0.080 | 0.81% |
| Appeal bond 50 GEN | −0.011 (−0.016 to −0.006) | −0.50 | 0.010 | 0.81% |
| Appeal bond 50,000 GEN | −13.2 (−17.0 to −9.5) | −501 | 8.58 | 0.76% |
| Failed bond shared by all appeal voters | −0.035 (−0.083 to 0.014) | −9.80 | 0.17 | 0.80% |
| Every dissent appealed | −0.48 (−0.55 to −0.41) | −20.2 | 0.35 | 0.67% |
| Dissent reward 10,000 GEN on overturn | 1.29 (0.95 to 1.63) | −6.26 | 0.11 | 0.81% |
| Dissent reward 100,000 GEN on overturn | 22.9 (18.8 to 27.4) | −17.4 | 1.13 | 0.76% |
| Same, every dissent appealed | 77.9 (69.1 to 86.3) | −71.9 | 1.95 | 0.65% |
| Overturn slash 1% of stake | −0.02 (−0.28 to 0.23) | −4.90 | 0.097 | 0.79% |
| Overturn slash 5% of stake | 1.0 (−0.5 to 2.5) | −4.76 | 0.076 | 0.80% |
| Canaries 6/epoch, ban + slash | 53.1 (50.0 to 56.1) | 20.4 | 67.7 | 0.82% |
| Canaries 30/epoch, ban + slash | 232 (228 to 236) | 171 | 566 | 0.79% |
| Canaries 60/epoch, ban + slash | 267 (265 to 268) | 209 | 798 | 0.81% |
| Canaries 60/epoch, slash only | 22.4 (21.5 to 23.2) | 12.0 | 23.2 | 0.81% |
| Canaries 6/epoch, slash only | 3.17 (2.87 to 3.47) | −3.36 | 3.25 | 0.78% |
| Committee of 7 | −0.118 (−0.148 to −0.091) | −4.50 | 0.060 | 0.83% |

![Honest share](charts/honest_share_heatmap.png)

- **Canaries win, and the ban does most of the work.** A canary flag that bans the validator for two epochs costs it about two epochs of inflation (a median validator receives about 17,000 GEN per epoch), against 0.8% of self-stake for the slash alone. That is why 60 canaries per epoch with a ban give a break-even twelve times higher than with the slash alone (267 against 22 GEN per call), and why even 6 per epoch with a ban (53 GEN) beat 60 without one. The canary study's slash-only estimate (10.1 GEN at the 42,000 GEN minimum) is the same calculation at a smaller stake; it noted that it left the ban out.
- **Under canaries the cheapest deviation is random voting**, not copying: its break-even is lower (209 against 267 GEN at 60 per epoch), because it passes half the canaries and half the positive controls. In the heatmap, at costs between the two thresholds random voters take over first (at 6 per epoch and `c` = 10% of `u`, random voters reach 0.60). Positive controls are what make random voting costly at all; without them it would pass every negative control half the time at no risk.
- **Above the ceiling nothing in the tested range holds.** When a call costs about as much as the inflation per seat (`c` ≥ `u`), even 60 canaries leave honest validators at 0.42 or fewer.
- **Rewards for vindicated dissent need appeals to happen.** A 100,000 GEN reward reaches 23 GEN of break-even, 78 if every dissent is appealed: it pays only in the rare rounds where a dissent is appealed and overturned.
- **Outcome-linked slashes barely move copying** (1.0 GEN at 5%) because copiers lose only when an organic wrong result is appealed and overturned, but they are the only tested lever that prices **bribery** and **cartel capture**.
- **Honest collateral depends on an unmeasured rate.** With a 5% honest canary miss rate, honest validators were flagged 0 to 0.035 times per epoch across the 48. At 10% the figure is 0.014 (6 per epoch) and 0.076 (60 per epoch); at 25%, the top of the canary study's proxy range, it is 0.15 and 1.3, which at 60 per epoch means more than one honest validator banned per epoch ([sensitivity.csv](data/sensitivity.csv)). The copier's break-even barely moves (53 to 54 and 266 to 267 GEN). That is why a shadow period that measures the honest miss rate comes first.
- **The canary result does not depend on the bond or on copier timeouts.** With a fee-sized bond and copiers that time out at their own rates, the break-evens are 53 (6 per epoch) and 265 GEN (60 per epoch).

## 5. Recommendations

1. **Consider canaries enforced with the existing idleness ban.** In this model, 6 canaries per epoch (1% of traffic) raise the cost at which copying pays from about zero to 53 GEN per call; 30 per epoch to 232 GEN. Run them in a shadow period first, as the [canary-transactions](../canary-transactions/) specification proposes, because the honest miss rate that decides false flags is unmeasured, and the gain relies on copiers not being able to tell canaries apart.
2. **Inject positive controls with every canary.** Under canaries the most profitable deviation is random voting; positive controls are what make it costly.
3. **Pair canaries with an outcome-linked penalty.** Canaries do nothing against bribery or cartels, whose members check canaries honestly. The deterministic-violation tribunal already does this for deterministic results; for non-deterministic results, an overturn slash with appeals that actually happen (for example, protocol-funded appeals of rounds with dissent) raised the reservation bribe to 839 GEN per vote and turned the 10% cartel's net from +56 to −381 GEN per capture in this model.
4. **Consider sharing failed bonds among all revealing appeal voters.** Paying them only to agreeing voters gives a small premium to never dissenting; sharing them removed it in this model (break-even from −0.11 to −0.03, CI including zero). This matters only where bonds are economically sizeable, which on Bradbury they may not be.
5. **Check the 2.5× payout against how often real errors are overturned.** Under the labelling assumption, appeals of wrong results succeeded 26% of the time against a 40% break-even. If measurement confirms a gap, refunding the bond when an appeal is filed on a round with recorded dissent is one way to make correcting real errors at least break even.
6. **Publish the parameters this model had to assume:** the majority threshold, the number of funded rotations, the GEN value of the bond on Bradbury, whether tribunals are active there, and who is expected to file appeals.

## 6. Reproduce

```
cd research/mechanism-abm
python3 -m pytest -q tests/         # 16 tests, about a second
python3 experiments.py              # full run, about 10-15 minutes; writes data/
python3 experiments.py --sensitivity  # review sensitivity checks only, about 2 minutes
python3 charts.py                   # writes charts/*.png
python3 experiments.py --quick      # smoke run, about 30 seconds
```

Python 3 with numpy and scipy (matplotlib for the charts). Inputs are read from the sibling study folders: `stake-economics`, `validator-reliability`, `validator-accuracy`, `vote-independence`, `consensus-timing`, `validator-earnings`. All generators are seeded from 20261203, so a rerun reproduces every file.

## 7. Limits

- **This is a model.** It shows what the documented and measured rules imply for profit-maximising agents. Nothing here shows that any validator copies, votes randomly, colludes or takes bribes, and testnet operators are not profit-maximising in testnet GEN.
- **"Wrong" is a label, not a measurement.** Correctness figures depend on treating the split and rejected classes of a rejected latent-class model as wrong results. The payoff comparisons in §4.1 depend on it only through appeals.
- **Undocumented protocol details are assumed:** the 3-of-5 and 4-of-7 majorities, three funded rounds per transaction, a new committee on rotation, that the leader votes like any seat, that the 11-seat recomputation is final (the docs give it a fresh appeal window), the appeal filing rates, the bond of 500 GEN, the source of the appellant's 1.5× profit, and that a rejected or tied appeal round upholds the result. The appellant's induced-work funding is left out.
- **Deterministic-violation tribunals are not modelled.** The docs (Consensus v0.6) slash jurors who agreed with a convicted leader's deterministic result by 1%. That would add a small cost to copying deterministic work when leaders err; it does not reach non-deterministic LLM output.
- **The bond's GEN value on Bradbury is unknown.** Every bond-driven number (the negative break-evens, the cartel's +56 GEN, the negative reservation bribes) assumes 500 GEN. The headline's sign does not.
- **The vote model is fitted, not validated.** Without per-validator vote records, honest votes are drawn independently within a class; timeouts are independent per validator, although [vote-independence](../vote-independence/) shows they cluster.
- **Bradbury's single fact about overturns disagrees with the model** (0 observed against 2.4 expected).
- **Canaries are not implemented on GenLayer.** Their honest miss rate (5%) and false-dissent rate (1%) are assumptions, and 5% is below the canary study's proxies (5.8% to 25.6%); at 25%, 60 canaries per epoch flag 1.3 honest validators per epoch. The model also assumes copiers cannot recognise canaries; a copier that could would check only canaries.
- **The ban term dominates the canary result.** It assumes a flag costs two epochs of inflation, as an idleness ban does; a canary design without a ban sits near the slash-only rows.
- **Evolutionary dynamics are one family.** The direction of the main result comes from the invasion test; the speed depends on revision, mutation and noise rates (§4.1).
- **Stakes are fixed at the epoch-10 table**, there is no delegation (as on Bradbury), and payoffs are not discounted for the two-epoch slash delay.
- **Adversaries are simple.** The cartel corrupts only the transactions it leads and votes honestly otherwise; it does not censor, appeal or coordinate with copiers. The briber pays per vote regardless of outcome. The griefer is not a validator.
- **One deployment, one window.** All inputs come from Bradbury's first ten epochs.

## How this was reviewed

An adversarial review on December 3, 2026, before submission, by a separate agent instructed to find anything wrong or overstated.

**What was checked.**
- *Reproduction.* The 15 original tests pass. A full rerun of `experiments.py` reproduced every file in `data/` byte for byte (all CSVs and `trajectories.json`; `summary.json` differs only in elapsed time). The headline numbers in this README match `levers.csv`, `evolution_grid.csv`, `griefing.csv`, `bribery.csv` and `cartel_penalty.csv`.
- *Inputs against sources.* Traffic (605 per epoch), the inflation pool (883,369 GEN), the flat share (15/90), the 0.8% strike slash (1% split 80/20 with no delegators), two-epoch bans, the 2.5× appellant payout, failed bonds to majority-aligned appeal voters, fresh N + 2 appeal committees and the 11-seat next round were checked against the earlier studies and the GenLayer docs (`genlayer-docs` at its November 26, 2026 commit: economic model, slashing, appeals, deterministic violations and tribunals).
- *Sign and meaning of the break-even.* `c*` = (honest payoff − copier payoff at zero cost) ÷ (calls saved); the copier earns more when `c` > `c*`, so a negative `c*` means it earns more even at zero cost. The re-entry threshold is the mirror test. Both are computed correctly.
- *Whether rewards depend on votes.* They do not on Bradbury: the docs route inflation by selection weight and per validator, and the stake-only rule reproduces every reward within 0.3%.
- *Whether existing mechanisms would catch a copier.* Idleness strikes, leader rotation and appeals were checked (§4.1); the tribunal was found to be documented and not modelled.

**What was changed.**
- The lead and §4.1 now say the break-even is about zero, and that its negative part comes only from the assumed 500 GEN bond. Before, the lead gave −0.11 GEN as the result.
- The appeal bond is labelled as an assumption, with the fee-split evidence that Bradbury's bonds are in fee units and may be far smaller. Other assumptions in the model table are now labelled as such (majority thresholds, filing rates, canary rates and canary recognisability).
- The deterministic-violation tribunal is described, the lead scopes the result to non-deterministic work, and recommendation 3 credits the tribunal.
- The correct-appeals finding is stated as conditional on the labelling assumption, with the zero-overturn evidence against it and the induced-work funding the model omits.
- Bond-driven figures (cartel net, negative reservation bribes) are marked as such.
- Code: a `copier_timeouts` switch in `abm.py` (default off, so every earlier number is unchanged), a `sensitivity()` block in `experiments.py` writing `data/sensitivity.csv` (bond size, copier timeouts, honest canary miss rates of 10% and 25%), and one test for the switch (16 tests pass). Charts were not affected and were not regenerated.
- Wording softened where it read as alarm ("disable", "nothing pushes back"); recommendations phrased as options to consider.

**What remains uncertain.**
- The GEN value of Bradbury's appeal bond, and so every bond-driven figure.
- Whether tribunals are active on Bradbury and how often leaders' deterministic results are convicted.
- The honest canary miss rate, which decides how many honest validators canaries would flag.
- The labelling of split-class rounds as wrong, which drives every correctness figure and the correct-appeals finding.
- The vote module is fitted, not validated, and the model predicts 2.4 overturns where Bradbury had none.

## Sources

- GenLayer docs (`genlayer-docs`, November 26, 2026 commit): Economic model, Staking, Slashing, Appeals, Deterministic Violations & Tribunals; also as quoted in the earlier studies of this repository.
- Earlier studies used as inputs: [stake-economics](../stake-economics/), [fee-split](../fee-split/), [appeal-economics](../appeal-economics/), [three-strikes](../three-strikes/), [slash-enforcement](../slash-enforcement/), [speed-vs-dissent](../speed-vs-dissent/), [committee-capture](../committee-capture/), [canary-transactions](../canary-transactions/), [validator-earnings](../validator-earnings/), [validator-reliability](../validator-reliability/), [validator-accuracy](../validator-accuracy/), [vote-independence](../vote-independence/), [consensus-timing](../consensus-timing/).
- Luu, Teutsch, Kulkarni, Saxena. "Demystifying Incentives in the Consensus Computer." ACM CCS 2015.
- Felten. "Cheater Checking: How attention challenges solve the verifier's dilemma." Offchain Labs, 2019.
- Taylor, Jonker. "Evolutionary stable strategies and game dynamics." Mathematical Biosciences 40, 1978.
- Szabó, Tőke. "Evolutionary prisoner's dilemma game on a square lattice." Physical Review E 58, 1998.
- Traulsen, Nowak, Pacheco. "Stochastic dynamics of invasion and fixation." Physical Review E 74, 2006.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
