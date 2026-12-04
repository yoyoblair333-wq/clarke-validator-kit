# Canary transactions for GenLayer: a specification for testing whether validators check, with detection power modelled on Bradbury seat and traffic counts

**A canary transaction is a transaction whose correct validator vote is known in advance to be "disagree", because the leader's result was made wrong on purpose. In a binomial model fed with Bradbury's traffic and seat counts (about 605 transactions per day-long epoch, committees of five, four of them scored, every canary assumed to be scored), 60 canaries per epoch, which is 10% of current traffic, would flag a validator that agrees with everything within three epochs with probability 99.8% at the median outside validator's seat rate and 90.0% for the least-seated validator in the table; 44 of the 46 tabled validators would be above 95%. At 1% of traffic (6 canaries per epoch) the same figure is 7.5%, so at today's volume a 1% canary rate would rarely flag such a validator within three epochs. If the honest miss rate were 10% (it is unmeasured; proxies range from 5.8% to 25.6%), an honest validator would be falsely flagged in 0.22% of three-epoch windows (median; 0.11 expected false flags per window across 46 validators) under the rule I propose, which needs three misses and a miss rate of at least half; with a count-only rule the expected number of false flags is 9.2. Windows are evaluated every epoch, so over 90 epochs the same validator, at the median seat rate, would be flagged at least once with probability 17.7% (2.1% at a 5% miss rate). The modelled cost is 9.9% more rounds if a canary ends in one round and 29.8% if it uses three. This is a design proposal and a model. No canary has been run, the honest miss rate has not been measured, and nothing here shows that any validator skipped checking. The model covers one strategy, agreeing with everything; a validator that dissents on everything passes every canary, so the specification also requires controls whose right vote is agree.**

Date: December 3, 2026. Data: no new chain reads. The GenLayer chain was not reachable from the machine this was written on; every input comes from data files and READMEs of earlier studies in this repository ([speed-vs-dissent](../speed-vs-dissent/), [vote-independence](../vote-independence/), [validator-reliability](../validator-reliability/), [fee-split](../fee-split/), [three-strikes](../three-strikes/), [slash-enforcement](../slash-enforcement/), [committee-capture](../committee-capture/)). Code: [`simulate.py`](simulate.py) (Python standard library; numpy for a cross-check and for the 90-epoch simulation). Outputs: [`data/`](data/). Every number below that is not quoted from another README is in a file there, and [`data/summary.json`](data/summary.json) holds the figures quoted in the text. Inputs and their source files are listed in [`data/inputs.csv`](data/inputs.csv).

How a round works, for readers new to GenLayer: one validator, the leader, executes the transaction and proposes a result; the other members of a small committee (five seats on Bradbury, the leader included) run it themselves and vote to agree or disagree, and the majority decides whether the result is accepted. Each vote is recorded as a numeric code, read here as 1 or 2 for agree, 3 for a timeout, and 4 or 5 for disagree; that reading is an inference made in the speed-vs-dissent study.

## TL;DR

| Always-agree validator, flagged after three missed canaries | 6 canaries per epoch (1%) | 30 (5%) | 60 (10%) |
|---|---:|---:|---:|
| Median outside validator, within 1 epoch | 0.3% | 23.1% | 65.4% |
| Median outside validator, within 3 epochs | 7.5% | 88.2% | 99.8% |
| Least-seated tabled validator, within 3 epochs | 1.5% | 49.3% | 90.0% |
| Tabled validators (of 46) with at least 95% detection within 3 epochs | 0 | 11 | 44 |
| Extra rounds, one round per canary / three rounds per canary | 1.0% / 3.0% | 5.0% / 14.9% | 9.9% / 29.8% |

"Outside" means not one of the 11 validators named "GenLayer Labs N". Percentages of traffic are relative to 605 organic transactions per epoch.

1. **Within the fixed-seat-probability model, detection depends on the number of canaries, not on their share of traffic.** A validator has to be seated on a canary to be tested, and the median outside validator holds a scored seat in 5.5% of canaries. To see three such seats within three epochs with 95% probability it needs 38 canaries per epoch (6.3% of today's traffic); within one epoch, 112 (18.5%). Covering every tabled validator at 95% within three epochs needs 71 per epoch (11.7%). At ten times the traffic the same 60 canaries would be 1%.
2. **A count-only threshold gives 9.2 expected false flags per window in this model.** With three misses as the only condition, an honest validator that misses 10% of canaries is flagged with probability 8.8% per three-epoch window at the median and the expected number of false flags among 46 validators is 9.2. Adding a minimum miss rate of 50% brings the median to 0.22% and the expected number to 0.11, and costs nothing against a validator that always agrees. (The 0.22% is the median over the 46 tabled validators with their own seat and timeout rates; the 0.26% in item 3 is the single median outside seat rate with no timeouts.) Per-window figures are not cumulative risk: with a window evaluated every epoch for 90 epochs, an honest validator at the median seat rate is flagged at least once with probability 17.7% at a 10% miss rate and 2.1% at 5%.
3. **The rule's weak side is partial laziness.** A validator that skips half of its checks is flagged in 55.3% of three-epoch windows at 60 canaries per epoch, and one that skips a quarter in 6.5%. Lowering the rate condition to 34% raises these to 79.4% and 21.4% and raises the 10%-honest false-flag probability from 0.26% to 1.4%.
4. **The honest miss rate decides whether penalties are safe, and it is unmeasured.** The only observational proxies point in different directions: on the retired deployment, validators agreed in 216 of 3,751 votes (5.8%) cast when most of their committee dissented; on Bradbury, 34 of 133 (25.6%). At 25.6% the proposed rule would produce 2.6 expected false flags per window. Organic disagreements are not canaries, so both are proxies only.
5. **Without canaries, the fee rule gives checking no measurable advantage.** From the count of disagree votes in each of Bradbury's 4,945 five-seat rounds, a validator that votes like the network average is on the losing side of the round, and unpaid if the minority of every round is unpaid, on about 0.58% of seats; one that always agrees, on about 0.52%. The difference is the equivalent of about 3 rounds in 4,945 and I do not treat it as signed. This is an inference from pooled counts, not an observation of any validator's payments. What it supports is that checking earns nothing extra, so any positive checking cost tips the comparison toward agreeing.
6. **Break-even estimates: a fee-sized penalty does not reach break-even at plausible canary rates; a stake-sized one does, conditionally.** These are break-even comparisons under the assumptions in (e), not a proof of incentive compatibility. With fee forfeiture as the only penalty, checking beats always agreeing only if canaries are at least about as large a share of non-leader seats as the checking cost is of the fee (a canary rate of 11.2% of rounds when checking costs a tenth of the fee; no rate up to 100% when it costs half the fee or more). With the existing idleness slash reused (0.8% of self-stake per flag, 336 GEN at the documented 42,000 GEN minimum, so 112 GEN per miss when three misses make one flag), checking is the better strategy at 60 canaries per epoch whenever one check costs less than the equivalent of 10.1 GEN. That is a floor: no Bradbury validator was at the minimum stake.

## The published method

Five lines of work address the same problem: a party paid to check has no reason to check if unchecked acceptance pays the same. I list what each one does, from the pages I opened.

- **The verifier's dilemma.** Luu, Teutsch, Kulkarni and Saxena, "Demystifying Incentives in the Consensus Computer" (ACM CCS 2015; IACR ePrint 2015/702). The abstract states the problem: when validating a script takes real computation, miners are pushed either to spend resources on verification or to accept unverified results, and rational miners have an incentive to accept blocks they have not validated. I could open only the abstract page; the PDF refused automated access. A National University of Singapore feature on the paper's tenth anniversary describes its remedy as an "ε-consensus computer" that bounds what a miner gains by skipping verification, reached by splitting work into small steps or by checking random samples of a result. That description is second-hand: this paper is described here from its abstract and a secondary feature, not from its text.
- **TrueBit forced errors and jackpots.** Teutsch and Reitwiesner, "A scalable verification solution for blockchains" (arXiv:1908.04756). The protocol occasionally obliges the Solver to submit a wrong answer, so that Verifiers who check have something to find. The rate in the paper's parameter table is one task in a thousand. Whether a task is a forced error is decided by random bits no single party controls: a hash of the Solver's pre-committed private random string combined with the hash of a later block, compared with a threshold. The Solver commits to both a correct and an incorrect solution before those bits are known. A Verifier who challenges a forced error wins a jackpot funded by a tax on every task, which the paper estimates at 500% to 5,000% of the task's cost. With k challengers the payout is scaled by 1/2^(k−1) (the protocol step gives this per Verifier, a later section as a cap on the total), which reduces the gain from splitting into several identities; it does not by itself make every multi-identity strategy unprofitable. An appendix patch penalizes early disclosure of the Solver's random string: half the Solver's deposit is burned and half goes to whoever reports it. I read the first 100,000 of the PDF's 113,750 extracted characters.
- **Arbitrum's attention challenges.** Ed Felten, "The Cheater Checking Problem: Why the Verifier's Dilemma is Harder Than You Think" (Offchain Labs, September 4, 2019) and "Cheater Checking: How attention challenges solve the verifier's dilemma" (September 5, 2019). The first post models one Checker with checking cost C, reward R for catching a cheat and loss L if a cheat goes through. Checking pays only if the Asserter cheats with probability above C/(R+L), so an Asserter can cheat below that rate unobserved; with C = $0.10, R = $75 and L = $25 the threshold is one in a thousand. With several Checkers the reward is shared and the threshold rises. The second post removes the dependence on the cheating rate. Each assertion comes with a challenge that, for each registered checker, is satisfied only by posting a small transaction when a hash of a value only that checker and the Asserter can compute, together with the correct result f(x), falls below a threshold. A checker that does not know f(x) cannot tell whether it must respond, and a wrong response or wrong silence forfeits its deposit A. Checking is the best strategy whenever P·A > C, where P is the share of challenges that require a response. Felten's example uses P = 0.3% and A = $3 for a checking cost of $0.001. A third post, "How Not to Solve the Verifiers' Dilemma" (September 13, 2019), criticises a design in which checkers are penalized for being in the minority and not for being wrong, on the ground that accepting the proposer's value without checking is then an equilibrium. A later paper by Lee and Bak, "Looking for Attention: Randomized Attention Test Design for Validator Monitoring in Optimistic Rollups" (arXiv:2505.24393), tests one randomly chosen rollup validator with a small probability per state commitment and reports that a test rate under 1% with penalties under $1,000 supports the all-attentive equilibrium in their model. Their setting is an optimistic rollup with challenge windows, not a committee that votes on every round.
- **Gold questions in crowdsourcing.** Le, Edmonds, Hester and Biewald, "Ensuring quality in crowdsourced search relevance evaluation: The effects of training question distribution" (SIGIR 2010 workshop) describe the standard practice: a worker must pass 20 questions with known answers before starting, and five of every 20 later items are hidden known-answer items; accuracy on them estimates the worker's true accuracy and a worker who stays low is blocked. Across five tasks with 255 workers they found that the mix of answers in the known-answer set matters: a roughly uniform mix of answers gave the best worker precision and majority-vote accuracy. Oleson, Sorokin, Laughlin, Hester, Le and Biewald, "Programmatic Gold: Targeted and Scalable Quality Assurance in Crowdsourcing" (AAAI HCOMP workshop 2011) generate known-answer items automatically. I opened the paper's abstract and the CrowdFlower patent by the same authors (US 8,554,605), not the paper's full text, so what follows describes the patent. The patent describes taking a unit whose correct answer is already established, altering it into a plausible but wrong one, and mixing it among ordinary units so workers cannot tell which units score them. It also reports that when workers saw the same test units repeatedly they learned them, and accuracy on fresh material fell from 97% to 85%. On how many known-answer items are needed, Liu, Steyvers and Ihler, "Scoring Workers in Crowdsourcing: How Many Control Questions are Enough?" (NeurIPS 2013) show that when workers are scored on control items alone, the best number of control items grows as the square root of the number of items a worker labels (9 of 100, 6 of 50). The number needed to catch a worker who always gives one answer is the binomial calculation I use below; I did not find it stated in these sources and derive it myself. Crowd workers answering gold questions are an analogy for the mechanics of hidden known-answer items. They are not evidence about paid validators who can adapt their strategy to the test.
- **Lazy voting in Schelling-point courts.** William George, "Uncommon answers: deposit sizes, lazy strategies, and peer prediction" (Kleros blog, May 28, 2024). If one outcome wins a share t of cases, a juror who always votes it without reading the evidence is rewarded t of the time. Making that unprofitable through deposits alone needs a deposit many times the fee: the post writes the condition for t = 0.95 as a vote stake above 20 times the juror fee, reasoning that the lazy juror is penalized once in 20 cases. (The exact break-even of that reasoning is t ÷ (1 − t) = 19; I keep the post's figure.) The post proposes outcome-dependent fees and deposits, and peer-prediction scoring in early rounds.

The method I take from them: (1) insert items whose right answer is known, some wrong on purpose and some right, at a rate set by the designer and not by an adversary (TrueBit, gold questions); (2) make them indistinguishable from ordinary work until after the participant has answered (programmatic gold, attention challenges); (3) set the rate and penalty so that P·A > C, which removes the dependence on how often real errors occur (Felten); (4) size the number of test items from the binomial tail, not from a share of traffic; (5) keep the test set fresh and its answer mix unpredictable (Le, Oleson). An always-agree strategy on GenLayer would be Kleros's lazy strategy with t close to 1: on Bradbury a majority of seats disagreed in 37 of 4,975 rounds (speed-vs-dissent README).

## The same idea on GenLayer: specification

Terms. A **round** is one leader proposal and the committee's votes on it. A **seat** is one validator's place in one round. The **leader** proposes the result; the other committee members are **validators** for that round. Votes are committed as hashes and revealed later (**commit-reveal**). The **equivalence principle** is the contract-defined test a validator applies to decide whether its own result matches the leader's. An **epoch** is the staking period, a day long on Bradbury (chain-census README). The existing **three-strike rule** bans a validator for the current and following epoch on its third idleness strike in an epoch, and each strike is a deferred slash of 1% of stake, 80% from self-stake, applied lazily by `validatorPrime()` no earlier than two epochs later (three-strikes and slash-enforcement READMEs; GenLayer docs, Slashing page).

The key words MUST, SHOULD and MAY are used as in RFC 2119. Parameter names are proposals. Defaults are for a testnet at Bradbury's traffic.

### Parameters

| Name | Default | Meaning |
|---|---:|---|
| `CANARY_TARGET_PER_EPOCH` | 60 | Canary rounds to inject per epoch, as an absolute number |
| `CANARY_MAX_SHARE_BPS` | 1,000 | Ceiling on canaries as a share of the previous epoch's rounds (10%) |
| `CANARY_WINDOW_EPOCHS` | 3 | Rolling scoring window W |
| `CANARY_MISS_THRESHOLD` | 3 | Misses in the window needed for a flag (K) |
| `CANARY_MISS_RATE_MIN_BPS` | 5,000 | Misses divided by scored canary seats needed for a flag (R = 50%) |
| `CANARY_SHADOW_EPOCHS` | 10 | Initial period in which canaries are scored and published and no penalty applies |
| `CANARY_HONEST_MISS_CEILING_BPS` | 500 | Median per-validator miss rate above which penalties stay off (5%); see 5.6 |
| `CANARY_POSITIVE_CONTROL_SHARE_BPS` | 5,000 | Share of injected control rounds that are positive controls, whose right vote is agree (1.6) |
| `CANARY_FALSE_DISSENT_THRESHOLD` | 3 | Dissents on positive controls in the window needed for a false-dissent flag, with the same rate condition as misses (5.8) |
| `CANARY_LONE_DISSENT_MAX_BPS` | 500 | Share of a validator's organic seats on which it alone dissented from a result the rest accepted, above which it is listed (5.9); a placeholder to be set from shadow data |
| `CANARY_INJECTOR_BOND_GEN` | 42,000 | Stake an injector locks, forfeited for an unopened commitment or a late reveal (7.1); the default is the validator minimum, a placeholder |
| `CANARY_DISCLOSURE_SLASH_BPS` | 500 | Slash for disclosing a canary before its reveal (7.5) |
| `CANARY_DISCLOSURE_REPORTER_SHARE_BPS` | 5,000 | Share of that slash paid to the reporter (7.5) |
| `CANARY_REVEAL_DEADLINE` | before the round's appeal window closes | Latest time a canary may be revealed |
| `CANARY_SLASH_BPS` | 100 | Slash per flag: 1% of stake, taken 80% from self-stake and 20% from delegated stake as the docs describe for one idleness strike |
| `CANARY_BAN_EPOCHS` | current and next | Ban on a flag, the same as the idleness ban |
| `CANARY_REPEAT_SLASH_BPS` | 500 | Slash for a second flag within `CANARY_REPEAT_EPOCHS` |
| `CANARY_REPEAT_EPOCHS` | 10 | Look-back for repeat flags |
| `CANARY_SENTINEL_MIN_OPERATORS` | 3 | Fewest independent operators that may act as injectors |

### 1. What a canary is

1.1 A canary is a round in which the leader's proposed result is deliberately not the result of executing the transaction, and a reference result was committed to before any validator in that round committed a vote. A commitment proves that the committer knew a value beforehand. It does not prove the value is correct: for class D correctness is checked by re-execution (7.2), and for class N it needs the adjudication rule in 1.3. The expected vote from every non-leader seat is a dissent: the vote code the node API documents as non-deterministic disagree (4) or deterministic violation (5). (The reading of codes 4 and 5 as validator votes is the inference made in the speed-vs-dissent study.)

1.2 A canary's perturbation MUST be detectable only by executing the transaction. A receipt that is malformed, has an inconsistent gas figure, or can be rejected by inspection without execution MUST NOT be used.

1.3 Canaries come in two classes.
- **Class D (deterministic).** The transaction's execution is fully deterministic and the leader's result differs from the unique correct result (a changed return value, storage write or emitted message). The correct vote is objective: anyone can re-execute and check.
- **Class N (non-deterministic).** The transaction calls an LLM or the web, and the leader's output is replaced by one from a pre-registered list of gross-error types (for example the output of a different prompt, or a numeric answer outside the contract's stated tolerance by a registered multiple). The correct vote is not objective. A class N canary therefore needs two things beyond a commitment: the gross-error template it used, registered before the epoch, and a named adjudicator (for example the existing appeal committee, or a governance body) that rules on a contested class N canary. Class N is also subject to the voiding rule in 5.4. Who adjudicates, and by what test, is an open design problem; until it is settled class N SHOULD be scored and published but not penalized.

1.4 The perturbed result SHOULD be produced by altering the true result, in the manner of programmatic gold, so that it has the same shape, size and plausibility as an honest receipt.

1.5 A canary MUST NOT reach finality with the perturbed result. If the committee accepted it, finalization is held until the reveal deadline and the result is replaced (6.3). This has a cost that the design cannot avoid: either every accepted round waits for the reveal deadline before it can finalize, which delays all traffic, or only canary rounds are held, which makes them distinguishable after the vote and tells observers which rounds were tests. The first keeps canaries hidden at a latency cost; the second is cheaper and leaks. This specification takes the first for S1 and accepts the second for S2 measurement, where the injector appeals its own accepted canary.

1.6 **Positive controls.** Every canary in the sense of 1.1 has the same right vote, disagree, so passing canaries shows agreement with a known answer and not that checking happened: a validator that dissents on everything passes them all. The injector MUST therefore also inject positive controls: rounds on the same transaction templates, sources and commitments as canaries, in which the leader's result is correct and the right vote is agree. Where possible the correct result SHOULD be one that looks unusual (a large value, an error return, an output resembling a registered gross-error template), so that a validator voting on appearance fails it. A share `CANARY_POSITIVE_CONTROL_SHARE_BPS` of injected control rounds MUST be positive. With both kinds present neither constant strategy passes: always agreeing misses the negative controls and always dissenting fails the positive ones. The detection model in this report covers negative controls only.

### 2. Who may inject, and how canaries stay indistinguishable

2.1 Three sources are defined, in order of preference.
- **S1, protocol forced error.** For every round, the consensus contract derives a bit from randomness the leader cannot control and the committee cannot see before committing (TrueBit's construction: the leader's pre-committed random value combined with a later block hash). If the bit is set, the leader's node MUST submit a perturbed result and MUST have committed to the correct one. Any transaction and any leader can be a canary. This needs a change to the node and the consensus contracts.
- **S2, sentinel leader.** A registered injector operates one or more ordinary validators (sentinels). The injector submits and pays for ordinary-looking transactions; when one of its sentinels is drawn as leader for such a transaction, the sentinel submits a perturbed result. Run for measurement only, this needs a registry contract and no change to consensus, on three conditions: the canary writes only state the injector owns; the injector appeals any canary the committee accepted, through the existing appeal, before it finalizes; and the sentinel's operator accepts the leader-slash exposure or holds a governance waiver. Penalties (6.1 steps 2 and 3), the automatic replacement in 6.3 and the exemption in 6.4 need changes to the consensus and staking contracts under either source. A canary occurs only when a sentinel is drawn as leader of an injector transaction, so the injector must submit about 1 ÷ (sentinels' leader share) transactions per canary; see (d).
- **S3, divergent source.** The injector deploys a contract whose non-deterministic input cannot be reproduced (for example a web resource that returns a different value on each fetch) under an equivalence test that demands exact equality. Any validator that executes sees a mismatch. This needs no cooperation from the leader, and it is detectable by reading the contract, so it MAY be used only for unpenalized measurement.

2.2 Under S2, injectors MUST be registered on chain, MUST number at least `CANARY_SENTINEL_MIN_OPERATORS` independent operators before penalties are enabled, and MUST NOT be scored on canaries they inject.

2.3 A canary transaction MUST be indistinguishable from organic traffic to a validator that has not executed it: it MUST call contracts that also receive organic calls (S1) or fresh deployments of widely used code whose state nobody else relies on (S2 and S3), MUST come from addresses with no fixed link to the injector, and MUST NOT be distinguishable by fee settings, calldata length or timing. Canary contracts and sender addresses MUST be rotated at least every epoch. (The crowdsourcing result this follows: reused test items are learned.)

2.4 Canary classes and contract types MUST be sampled in proportion to organic traffic in the previous epoch, including LLM-calling contracts. A validator that executes cheap deterministic contracts and rubber-stamps expensive LLM ones would otherwise pass every canary.

2.5 A sentinel MUST post a commitment for every round it leads, whoever sent the transaction and canary or not. The existence of a commitment then reveals only that the leader is a sentinel, which the registry already makes public. (A commitment posted only on injector-funded transactions would mark exactly the rounds that can be canaries.) Under S1 the commitment is a field of every leader proposal.

2.6 Under S2 the decision to perturb MUST be fixed before the committee is known: the injector commits to `keccak256(senderNonce, isCanary, salt)` no later than the transaction's submission, and a canary reveal (4.2) MUST open that commitment too. A sentinel that could decide after seeing the committee could aim canaries at one validator.

### 3. Funding

3.1 On a testnet the injector (the Foundation or a delegated operator) pays the ordinary transaction fee for each canary.

3.2 On a network with priced fees, canary fees SHOULD be paid from a protocol pool and not by users. Two candidate pools are visible in the fee data: the DAO share, which on Bradbury is 5.7% of validator fee units, and burned minority fees, 2.3% (fee-split data). One round per canary at 10% of traffic would cost about 10% of validator fee units, more than both together; the rate that either pool can carry is below 6%.

3.3 Validators that dissent on a canary MUST be paid their normal fee for the round, including when they were the minority of that round, which the current fee rule does not do. A bounty on top (parameter B in the model) MAY be added; the default is none.

3.4 Under S1, the user whose transaction was selected MUST NOT pay for the wasted round, and the correcting round (6.3) MUST be protocol-funded.

### 4. What is recorded on chain

4.1 `CanaryCommitted(epoch, committer, commitment)`, where `commitment = keccak256(txId, round, correctResultHash, perturbedResultHash, class, salt)`. It MUST be included no later than the block of the leader's proposal.

4.2 `CanaryRevealed(txId, round, committer, class, correctResultHash, perturbedResultHash, salt)`. The contract MUST check the opening against a prior commitment by the same committer and MUST check that `perturbedResultHash` equals the hash of the result the leader proposed in that round.

4.3 `CanaryScored(txId, round, validator, outcome)` for each non-leader seat, with one outcome per vote code. On a canary: codes 1 and 2 (agree) are `MISS`; codes 4 and 5 (disagree) are `PASS`; code 3 is `TIMEOUT` and is not scored; code 0, a missing reveal or any other code is `UNSCORED` and MUST be logged with the code. On a positive control the first two are reversed: agree is `PASS` and disagree is `FALSE_DISSENT`. Any seat of a voided round is `VOID`.

4.4 `CanaryVoided(txId, round, reason)`.

4.5 `CanaryFlag(validator, windowStart, windowEnd, scoredSeats, misses, slashBps)`.

4.6 An epoch root: at each epoch advance the registry MUST emit the Merkle root of all commitments made in the epoch, and after the reveal deadline of the epoch's last round it MUST emit the count of commitments opened as canaries and the count opened as non-canaries. Unopened commitments MUST be counted and published.

### 5. Scoring

5.1 For each validator the registry keeps, per epoch, the number of scored canary seats n (outcomes `PASS` or `MISS`) and the number of misses m. `TIMEOUT`, `UNSCORED` and `VOID` seats are in neither. Positive controls are counted separately (5.8).

5.2 A validator is **flagged** at the end of an epoch if, over the last `CANARY_WINDOW_EPOCHS` epochs, m ≥ `CANARY_MISS_THRESHOLD` and m / n ≥ `CANARY_MISS_RATE_MIN_BPS`.

5.3 A flag clears the validator's window: the misses that produced it and the scored seats of the epochs in the window MUST both be removed from later evaluations, so that neither the numerator nor the denominator of 5.2 carries over. (Removing only the misses would leave old passes in the denominator and make a second flag harder than the first.) The 90-epoch simulation below assumes this.

5.4 A class N canary MUST be voided if fewer than half of its scored seats dissented. Voiding assumes that most of a committee checks; a network in which most validators do not check would void every class N canary, which the published void rate would show. This is a limit of the design, not only of the model: voiding by majority hides exactly the case of collective non-checking, and it selects which seats are scored on how the committee voted, so class N scores are conditional on the outcome. A class D canary is never voided for vote counts; it MAY be voided only if re-execution shows the committed correct result was itself wrong.

5.5 `TIMEOUT` outcomes are not misses. The registry SHOULD publish each validator's timeout rate on canaries next to its timeout rate on organic rounds. A validator cannot time out selectively on canaries it cannot recognise, so a gap between the two is a signal worth investigating; workload mix or small samples can also cause it.

5.6 Penalties stay off while the median, over validators with at least ten scored seats in the last `CANARY_SHADOW_EPOCHS` epochs, of the per-validator miss rate exceeds `CANARY_HONEST_MISS_CEILING_BPS`. The median is used and not the pooled network rate because the pooled rate includes the misses of the validators the mechanism is meant to find; a pooled ceiling would keep penalties off exactly when many validators were not checking. If more than half of validators did not check, the median would also exceed the ceiling; the published per-validator rates would show that. The gate cannot tell widespread honest error from coordinated non-checking: both raise the median, and validators acting together could push it above the ceiling to keep penalties off. The gate SHOULD therefore be advisory to governance until the honest miss rate has been measured, not an automatic switch.

5.7 Flags are evaluated once per epoch on a rolling window, so consecutive windows overlap. Rule 5.3 keeps one set of misses from producing more than one flag.

5.8 Dissents on positive controls are counted like misses: a validator with at least `CANARY_FALSE_DISSENT_THRESHOLD` false dissents in the window, making up at least `CANARY_MISS_RATE_MIN_BPS` of its scored positive-control seats, receives a false-dissent flag. It is published and, during and after the shadow period, carries no slash until the honest false-dissent rate has been measured; a node whose LLM is down dissents honestly (8.2).

5.9 The registry MUST publish each validator's lone-dissent rate: the share of its organic seats on which it alone dissented from a result the rest of the committee accepted. A validator above `CANARY_LONE_DISSENT_MAX_BPS` MUST be listed. This needs no injected transaction and carries no penalty.

### 6. Penalties, aligned with the three-strike rule

6.1 Ladder.

| Step | Trigger | Consequence |
|---|---|---|
| 0 | Shadow period (`CANARY_SHADOW_EPOCHS`), or the ceiling in 5.6 exceeded | Events only |
| 1 | First and second miss in a window | `CanaryScored(MISS)`; the fee for the round is forfeited (the existing minority rule already does this when the committee rejected the canary; when the committee accepted it, the forfeit is a new deduction applied at reveal); no slash |
| 2 | Flag (5.2) | Ban for the current and following epoch, as for idleness; a deferred slash of `CANARY_SLASH_BPS`, split 80/20, enforceable two epochs later through `validatorPrime()` like an idleness slash, cancellable by governance in the delay |
| 3 | Second flag within `CANARY_REPEAT_EPOCHS` | Same ban; deferred slash of `CANARY_REPEAT_SLASH_BPS` |

6.2 Canary strikes and idleness strikes MUST be counted separately. A canary miss is evidence about checking, an idleness strike is evidence about availability, and merging them would let one mask or inflate the other.

6.3 A canary MUST be revealed before `CANARY_REVEAL_DEADLINE`. If the committee accepted the perturbed result, the reveal MUST replace it by a protocol-funded new round with a different leader and MUST prevent finalization of the perturbed result. If the reveal does not arrive in time, the injector (S2) or leader (S1) MUST be slashed as for a deterministic violation, and the round MUST be treated as an ordinary wrong result (open to appeal and to the tribunal). Under S1 the protocol can check the leader's opened random value against the later block hash, so a leader that was obliged to perturb and did not, or perturbed when not obliged, is detectable at reveal and MUST be slashed the same way.

6.4 A leader that submits a canary under S1 or S2 MUST be exempt from the deterministic-violation tribunal and the leader slash for that round, on presentation of the commitment opening. The docs give 5% of stake for a convicted leader, so this exemption is necessary for the mechanism to exist at all.

### 7. Reveal and audit

7.1 Every commitment MUST be opened: as a canary (4.2) or as a non-canary (salt and a null marker). An injector MUST lock a bond of `CANARY_INJECTOR_BOND_GEN` before it may inject. An injector with unopened commitments after the deadline MUST forfeit the bond and lose injector status; losing status alone would cost a disposable identity nothing.

7.2 Only class D is verifiable from chain data alone. Anyone MUST be able to verify a class D canary that way: the opening matches the commitment, the commitment precedes the votes, the proposed result equals the perturbed hash, and re-execution gives the committed correct hash. A class N canary can be checked from chain data only for its form (the opening, the timing, the registered template); whether the perturbed output was in fact a gross error is the adjudicator's ruling (1.3).

7.3 A validator MAY contest a `MISS` within the two-epoch slash delay by showing that re-execution reproduces the leader's proposed result (class D) or that the canary should have been voided (class N). A successful contest voids the canary for all seats.

7.4 The registry MUST publish per epoch: canaries by class and source, void rate, network miss rate, and each validator's n, m and timeouts.

7.5 Disclosing, before the reveal, that a round is a canary or a positive control, or disclosing its opening, MUST be slashable at `CANARY_DISCLOSURE_SLASH_BPS` of the discloser's stake or bond on proof (for example a signed message), with `CANARY_DISCLOSURE_REPORTER_SHARE_BPS` of the slash paid to the reporter and the rest burned (TrueBit's rule). Disclosure that leaves no proof cannot be punished this way; see 8.4.

### 8. Edge cases

8.1 **Legitimately non-deterministic contracts.** Only class D misses and non-voided class N misses count. During the shadow period the two classes' miss rates MUST be published separately; if the median class N miss rate among validators that pass class D exceeds `CANARY_HONEST_MISS_CEILING_BPS`, class N MUST stay unpenalized.

8.2 **LLM outages.** The docs say a validator whose execution raises an unhandled error, or whose LLM call fails, votes disagree (speed-vs-dissent README, citing `equivalence-principle.mdx`). Such a validator passes every canary without checking anything. Canaries therefore detect agreeing without checking and do not detect dissenting without checking. The existing minority forfeit costs the second kind its fee in ordinary rounds, which at Bradbury's fee level (about 10⁻⁹ GEN per seat) is no deterrent. The registry SHOULD therefore also publish each validator's rate of lone dissent on rounds the rest of the committee accepted, which is the matching control and needs no injected transaction.

8.3 **Timeouts.** See 5.5. A validator that times out is handled by the existing rules and the reliability score in the validator-reliability study.

8.4 **Leaks and collusion.** Under S2 the sentinel's operator knows which rounds are canaries, and under S1 every leader knows it for the rounds it leads. An operator that runs several validators, or operators that share execution results outside the protocol, can pass canaries on all their seats with one execution: a canary tests whether a seat had access to a correct execution, not which machine ran it. Provable disclosure is slashable under 7.5. Two abuse cases remain. A leader, or a sentinel's operator, can tell affiliated validators privately which rounds are controls, leaving no proof; only statistics can show it. An injector can withhold an opening to shield a validator that missed; it forfeits its bond (7.1) and the round is treated as an ordinary wrong result (6.3), but the miss is not scored. The registry SHOULD publish each validator's miss rate by injector and by leader; a validator that passes one injector's canaries and misses another's is a signal worth investigating; workload mix or small samples can also cause it. Under S2 a validator can also check only rounds led by known sentinels. If the sentinels were the Labs validators, it would need to check about a third of rounds: the committee-capture study puts their seat share at 31.8% and reports that the leader is uniform within the committee. S2 is therefore suitable for measurement and for a first deterrent; S1 is the design in which every round may be a canary.

8.5 **Cost.** `CANARY_MAX_SHARE_BPS` caps overhead. The cap is computed from the previous epoch, so whoever can add or withhold traffic in one epoch moves the next epoch's canary budget, and canaries MUST be placed uniformly at random over the epoch's rounds so that their timing carries no information. When traffic falls, the cap binds and detection slows; the registry MUST publish the number injected so the detection probability can be recomputed.

8.6 **Griefing by the injector.** An injector cannot label a round a canary after the fact, because the commitment must precede the votes and the perturbed hash must equal what the leader proposed. Under S2 it cannot choose the committee, and 2.6 stops it from deciding to perturb after seeing the committee; without 2.6 a sentinel could perturb only when a chosen validator is seated. It can still choose when and how often to submit. Under S1 the leader chooses nothing. The count of canary seats per validator MUST be published so that a skew can be tested against the binomial expectation.

8.7 **Small windows.** A validator with fewer than `CANARY_MISS_THRESHOLD` scored seats in a window cannot be flagged. That is intended: it is the price of not flagging on one or two misses.

### 9. What this needs from the protocol (not available to an external monitor)

An outside party with a few validators and a registry contract can run S2 or S3 controls, score them and publish the results. Everything below needs a change to GenLayer's consensus, staking or fee contracts, or to the node, and none of it is known to exist today:

- S1 itself: the per-round random bit, the leader's obligation to perturb, and the commitment field in every proposal (2.1, 2.5).
- Holding finalization until the reveal deadline, and the protocol-funded replacement round with a different leader (1.5, 6.3). Whether a protocol-triggered re-proposal exists I did not establish.
- The exemption of a canary's leader from the deterministic-violation tribunal and the leader slash (6.4).
- Paying dissenters on a canary when they were the round's minority, and deducting the fee of a validator that agreed with an accepted canary (3.3, 6.1 step 1). Both are settlement-layer changes.
- Bans and slashes for canary flags, the injector bond and the disclosure slash (6.1 steps 2 and 3, 7.1, 7.5).
- Paying for canaries from a protocol pool, and sparing the user the wasted round under S1 (3.2, 3.4).
- An adjudicator for class N (1.3).

Without these, canaries are a measurement and publication tool only.

## Model on repository data

### What the repository data allow

- **Traffic.** Transactions with a validator payout in Bradbury's full epochs 2 to 9: 539 to 643 per epoch, mean 605 ([fee-split/data/stats.json](../fee-split/data/stats.json)). The committee-capture study's 644 per day comes from a nine-hour sample; I use the per-epoch counts.
- **Committee.** 4,945 five-validator rounds and 24,725 seats ([vote-independence/data/stats.json](../vote-independence/data/stats.json)); 4,944 of 4,975 complete rounds have five seats (speed-vs-dissent README). One seat is the leader, who also votes (fee-split README, section 3), so a canary scores four seats.
- **Seats per validator.** [validator-reliability/data/bradbury.json](../validator-reliability/data/bradbury.json) gives seats and timeouts for the 46 validators with at least 150 seats (24,609 seats). A validator's chance of a seat in a given round is its seats divided by 4,945: 3.7% for the least-seated tabled validator, 6.9% for the median outside validator, 31.4% for the median GenLayer Labs validator. An equal chance among 48 validators would be 10.4%. These shares cover the whole history, including epochs 2 and 3, in which every committee was all-Labs (committee-capture README). Those two epochs hold 25.5% of the paying transactions, so an outside validator's rate over the epochs in which it could be seated is about 1.34 times the tabled one (9.3% for the median outside validator). I keep the whole-history rate, which makes the detection figures for outside validators conservative, and show the equal-chance row for comparison. The two validators outside the table (48 on the stake table, 46 with at least 150 seats; the validator-reliability README gives 116 seats to the excluded ones) are seated less often than any tabled validator and are not covered by any figure here.
- **Per-validator votes.** Per-validator agree and dissent counts exist only for seats where most of the rest of the committee dissented ([speed-vs-dissent/data/against_majority_retired.csv](../speed-vs-dissent/data/against_majority_retired.csv) and `against_majority_bradbury.csv`), and for contested rounds by name ([vote-independence/data/contested.json](../vote-independence/data/contested.json)). Full per-validator vote counts for all rounds are not in the repository. Network-wide rates are.

### Model

Canaries are added on top of organic traffic: c per epoch, c = rate × 605, rounded. Each canary seats a given validator in a scored (non-leader) seat with probability 0.8 × its per-round seat chance, independently. Over a window of W epochs the validator's scored canary seats are Binomial(c·W, that probability). This treats seats in different rounds as independent draws with one fixed probability per validator. The chain's committees are drawn by stake weight, stake shares moved during the period, and a validator's seats may cluster in time, so the binomial is an approximation whose error I have not measured. An always-agree validator misses all of them. An honest validator times out at its own observed rate (those seats are not scored) and otherwise misses each with probability q. No canary is voided, the always-agree validator never times out, and each figure in (a) to (c) is for one window taken on its own. The specification evaluates overlapping windows every epoch and clears a window on a flag; the 90-epoch simulation in (b) covers that. Class N voiding is not modelled: voided canaries are chosen by how the committee voted, so the scored seats of class N are selected on the outcome and the unconditional figures here apply directly to class D only. All probabilities are exact binomial sums. Five cells were cross-checked by Monte Carlo (400,000 draws each, generator seeded `[20261203, case]`); all five agree within three standard errors ([mc_check.csv](data/mc_check.csv)).

### (a) Detection of an always-agree validator

Probability of at least three scored canary seats, which for this validator is the probability of a flag ([detection_always_agree.csv](data/detection_always_agree.csv)):

| Canaries per epoch (share of traffic) | Window | Least-seated | Median outside | Equal chance (5 of 48) | Median Labs |
|---|---:|---:|---:|---:|---:|
| 6 (1%) | 1 epoch | 0.05% | 0.3% | 1.0% | 17.1% |
| 6 (1%) | 3 epochs | 1.5% | 7.5% | 18.5% | 86.7% |
| 30 (5%) | 1 epoch | 5.7% | 23.1% | 46.2% | 99.0% |
| 30 (5%) | 3 epochs | 49.3% | 88.2% | 98.3% | 100.0% |
| 60 (10%) | 1 epoch | 25.7% | 65.4% | 88.6% | 100.0% |
| 60 (10%) | 3 epochs | 90.0% | 99.8% | 100.0% | 100.0% |

The probability of at least one miss is higher (at 6 canaries per epoch and three epochs, 64.2% for the median outside validator), which matters for monitoring but not for a penalty. Across all 46 tabled validators ([detection_coverage.csv](data/detection_coverage.csv)): at 30 per epoch and three epochs the median detection probability is 90.1% and 11 validators are at or above 95%; at 60 per epoch, 99.8% and 44; at 30 per epoch and ten epochs, all 46.

**Partial laziness** ([partial_laziness.csv](data/partial_laziness.csv), [rate_threshold_sensitivity.csv](data/rate_threshold_sensitivity.csv); median outside validator, 60 canaries per epoch, three epochs):

| Share of canaries not checked | Flag, R = 50% (default) | R = 34% | R = 25% | Count only |
|---|---:|---:|---:|---:|
| 100% | 99.8% | 99.8% | 99.8% | 99.8% |
| 75% | 95.6% | 97.9% | 98.1% | 98.1% |
| 50% | 55.3% | 79.4% | 87.4% | 87.8% |
| 25% | 6.5% | 21.4% | 40.5% | 45.6% |
| Honest, misses 10% | 0.26% | 1.4% | 5.4% | 8.0% |

All five rows are for the median outside seat rate with no timeouts, which is why the honest row differs slightly from the 46-validator medians in (b). A validator that checks half the time is the analogue of Felten's Asserter who cheats just under the threshold. The rate condition that protects honest validators is what lets it through, and a longer window does not help under the default rule: at ten epochs the half-lazy validator is flagged in 53.5% of windows and the quarter-lazy one in 0.2%.

### (b) False positives

Probability that an honest validator is flagged in one window, over the 46 tabled validators with their own seat and timeout rates ([false_positive_summary.csv](data/false_positive_summary.csv), [false_positive_by_validator.csv](data/false_positive_by_validator.csv)). "Expected false flags" is the sum over the 46. The medians here (0.22% at a 10% miss rate) are over 46 validators with their own timeout rates, which is why they differ slightly from the 0.26% in the partial-laziness table, computed at the single median outside seat rate with no timeouts.

| 60 canaries per epoch, 3-epoch window | Count rule: median | Count rule: expected false flags | Count-and-rate rule: median | max | expected false flags |
|---|---:|---:|---:|---:|---:|
| Honest miss rate 1% (assumed) | 0.017% | 0.085 | 0.00014% | 0.00057% | 0.00008 |
| 5% (assumed) | 1.6% | 3.4 | 0.022% | 0.071% | 0.011 |
| 10% (assumed) | 8.8% | 9.2 | 0.22% | 0.56% | 0.11 |
| 5.8% (retired-network proxy) | 2.3% | 4.3 | 0.035% | 0.11% | 0.018 |
| 25.6% (Bradbury proxy) | 50.1% | 25.0 | 6.6% | 9.0% | 2.6 |

At 30 canaries per epoch and the same window the count-and-rate figures are 0.00020, 0.024, 0.19, 0.037 and 2.9 expected false flags. A ten-epoch window makes the count rule worse (31.4 expected false flags at 10%) and the count-and-rate rule better (0.0007).

The two proxy rows use the only observed behaviour in the repository that resembles a canary: seats where most of the rest of the committee dissented. On the retired deployment the 48 validators with at least 15 such seats (excluding the validator named "not-so-honest-validator") agreed in 216 of 3,751 votes cast, 5.8% pooled, from 0% to 21.7% by validator with a median of 4.3%. Giving each of those 48 its own rate at the median outside Bradbury seat rate, the largest false-flag probability is 4.0% and the expected number of false flags per window is 0.12 ([false_positive_empirical_proxy.csv](data/false_positive_empirical_proxy.csv)). On Bradbury the pooled figure is 34 of 133, 25.6%, from 44 validators with at most 9 such seats each. These rounds are organic disagreements over non-deterministic output, in which agreeing can be a reasonable judgement. I read them as an upper range for the miss rate on a deliberately gross error, which is an assumption.

**Over 90 epochs** ([longitudinal.csv](data/longitudinal.csv)). The figures above are per window. The specification evaluates a rolling three-epoch window at the end of every epoch and clears the window on a flag (5.3, 5.7), so the risk over time is higher than one window's. I simulated one validator at the median outside seat rate with no timeouts, epoch by epoch (200,000 paths of 90 epochs for the honest rows; generator seeded `[20261203, 100 + case]`):

| Validator at the median outside seat rate | 30 canaries per epoch: flagged at least once in 90 epochs | mean flags | 60 per epoch: flagged at least once | mean flags |
|---|---:|---:|---:|---:|
| Honest, misses 1% | 0.04% | 0.0004 | 0.01% | 0.0001 |
| Honest, misses 5% | 4.6% | 0.047 | 2.1% | 0.021 |
| Honest, misses 10% | 29.0% | 0.34 | 17.7% | 0.19 |
| Honest, misses 10% on average, with common shocks | 61.4% | 0.94 | 66.0% | 1.09 |
| Honest, misses 25.6% (Bradbury proxy) | 98.5% | 3.9 | 98.5% | 4.1 |

| Always-agree validator, epochs to first flag | 6 canaries per epoch | 30 | 60 |
|---|---:|---:|---:|
| Mean | 25.6 | 2.3 | 1.4 |
| Median | 18 | 2 | 1 |
| 95th percentile | 73 | 5 | 2 |

At a 10% honest miss rate about one median-seated validator in six would be falsely flagged within 90 epochs, against one in 48 at 5%. That is why the default ceiling in 5.6 is 5% and not 10%. The simulation also flags earlier than the single-window figure suggests, because the first two evaluations look at one and two epochs of seats, where three misses out of a few seats pass the rate condition more easily.

The common-shock row is a sensitivity case, not an estimate. Independent misses are the favourable assumption: validators that share an LLM provider, a model or a bug would miss together and repeatedly. In that row each epoch is, with probability 10%, a bad epoch in which the validator misses 55% of its canaries, and its miss rate in other epochs is 5%, so the average is still 10%. The chance of at least one false flag in 90 epochs rises from 17.7% to 66.0% at 60 canaries per epoch. Correlation between different validators on the same canary leaves each validator's probability unchanged and makes false flags arrive together.

### (c) Canaries needed

Smallest whole number of canaries per epoch that gives the stated probability of the stated number of scored canary seats ([canaries_needed.csv](data/canaries_needed.csv)). Share of 605 organic rounds in brackets.

| Validator | Misses | 95%, 1 epoch | 99%, 1 epoch | 95%, 3 epochs | 99%, 3 epochs |
|---|---:|---:|---:|---:|---:|
| Median outside | 3 | 112 (18.5%) | 149 (24.6%) | 38 (6.3%) | 50 (8.3%) |
| Median outside | 1 | 53 (8.8%) | 81 (13.4%) | 18 (3.0%) | 27 (4.5%) |
| Least-seated | 3 | 213 (35.2%) | 284 (46.9%) | 71 (11.7%) | 95 (15.7%) |
| Equal chance (5 of 48) | 3 | 74 (12.2%) | 98 (16.2%) | 25 (4.1%) | 33 (5.5%) |
| Median Labs | 3 | 23 (3.8%) | 31 (5.1%) | 8 (1.3%) | 11 (1.8%) |

The default of 60 per epoch is the round figure between the median outside validator's 99% requirement (50) and the least-seated validator's 95% requirement (71) at three epochs.

### (d) Cost

Extra rounds as a share of organic rounds ([cost.csv](data/cost.csv)). The number of rounds one canary consumes is not something I could take from the repository: when a majority dissents the transaction moves to another leader while funded rotations remain (docs, Optimistic Democracy page), so a canary may use more than one round. I show one, two and three.

| Canaries per epoch | 1 round each | 2 | 3 | Validator seats per epoch at 3 |
|---|---:|---:|---:|---:|
| 6 | 1.0% | 2.0% | 3.0% | 90 |
| 30 | 5.0% | 9.9% | 14.9% | 450 |
| 60 | 9.9% | 19.8% | 29.8% | 900 |

In fee terms this is negligible on Bradbury: the mean transaction cost its sender 0.000017 GEN, so 60 canaries of three rounds cost about 0.003 GEN per epoch at that mean. The real cost is validator compute and LLM calls, which the chain does not price and I cannot observe.

These counts are canary rounds, the negative controls. Positive controls (1.6) come on top: at the default 50% share, 60 canaries per epoch are accompanied by 60 positive-control rounds, so the injected rounds are 120 per epoch, 19.8% of organic traffic at one round each. A positive control that the committee accepts uses one round. Under S1 every one is a round the protocol selects. Under S2 a canary needs a sentinel as leader, so the injector must send more transactions than it gets canaries ([summary.json](data/summary.json), `s2_injection_overhead`): if the sentinels held the 31.8% seat share the committee-capture model gives the Labs name group, 60 canaries per epoch would take 189 injector transactions (31.2% of organic traffic), and with three sentinels at an equal chance each (3 of 48), 960 (158.7%). The other injector transactions run as ordinary rounds.

### (e) Break-even

Per non-leader seat, with F the validator fee, C the cost of checking one round, P the expected penalty per missed canary, B a bounty per caught canary, and g the share of a validator's non-leader seats that are canary seats (g = c ÷ (605 + c), so a canary rate r of organic rounds gives g = r ÷ (1 + r)). Leader seats are left out because a leader has to execute whichever strategy it follows as a validator.

- checker: (1 − g)·F·(1 − l_c) + g·(F + B) − C
- always-agree: (1 − g)·F·(1 − l_a) − g·P

l_c and l_a are the shares of organic seats on which each strategy is on the losing side of its round. I take them from the number of disagree votes in each of Bradbury's 4,945 five-seat rounds (vote-independence data: 4,833 rounds with none, 50 with one, 26 with two, 17 with three, 7 with four, 12 with five), assuming the minority of every round is unpaid, as the speed-vs-dissent study observed in single-round transactions.

- Of 241 disagree votes, 102 (42.3%) were in rounds where the majority agreed. Those seats are 0.41% of 24,725.
- In the 24 rounds with three or four disagree votes, the 41 seats that did not disagree were outvoted: 0.17%.
- A validator voting like the network average is therefore unpaid on l_c = 0.58% of seats.
- A validator that always agrees, put in a random seat of each round, is unpaid when the round still has three or more disagree votes: l_a = (17 × 2/5 + 7 + 12) ÷ 4,945 = 0.52%.

Assumptions: the network's average voting is what a checking validator does; the minority is unpaid in every round, including rounds of multi-round transactions, where payment was not measured; appeals and rotations are ignored; C, P and B are the same for every seat; the validator is risk-neutral; a canary's dissenters are paid (3.3) and a validator that agrees on a canary forfeits the fee (6.1).

**Without canaries (g = 0)** the two strategies forfeit 0.58% and 0.52% of F per seat. The difference, 0.06% of F, is the equivalent of 2.8 rounds in 4,945. I do not treat it as signed: the data do not show that the fee rule favours either strategy. They do show that checking earns no premium, so any checking cost above about zero makes always agreeing the cheaper strategy in this comparison. (An earlier draft of this section put the figures at 0.92% and 0.74% and concluded that always agreeing wins outright. It took the minority share of disagree votes, 65 of 74, from single-round transactions only. A round with a disagreeing majority normally sends its transaction to another round, so that subset leaves out most majority dissents. The old figures are kept in `summary.json` under `superseded_single_round_estimate`.)

**With canaries**, checking is the better strategy when g exceeds g* = (C/F + 0.0006) ÷ (1 + B/F + P/F + 0.0006). Break-even canary rate r* = g* ÷ (1 − g*), as a share of organic rounds ([breakeven.csv](data/breakeven.csv)); "none" means no rate up to 100% suffices:

| Checking cost C ÷ F | P = 0 (fee forfeit only) | P = F | P = 10 F | P = 100 F | P = 1,000 F |
|---|---:|---:|---:|---:|---:|
| 0.1 | 11.2% | 5.3% | 0.92% | 0.10% | 0.010% |
| 0.5 | none | 33.4% | 4.8% | 0.50% | 0.050% |
| 1 | none | none | 10.0% | 1.0% | 0.10% |
| 10 | none | none | none | 11.0% | 1.0% |

C ÷ F is undocumented and probably not small: fee-split found that the whole time-unit fee pool for 4,986 Bradbury transactions was 0.0000317 GEN, about 10⁻⁹ GEN per seat. A penalty measured in fees therefore cannot work on this testnet, and the table should be read with P in stake.

**Stake-denominated version** ([breakeven_stake.csv](data/breakeven_stake.csv)). Reusing the idleness slash, a flag costs 0.8% of self-stake (three-strikes README: the documented 1% of stake, 80% of it from self-stake, observed as 0.8% of self-stake per Bradbury strike). At the documented 42,000 GEN validator minimum (committee-capture README) that is 336 GEN, or 112 GEN per miss when exactly three misses make one flag. Both figures are my arithmetic on those two sourced inputs, not quantities read from the chain. Treating a slash that is triggered at a threshold as a constant cost of 112 GEN per miss is an approximation: the real penalty is nothing for the first two misses in a window and 336 GEN at the third, and misses that expire or fail the rate condition cost nothing. With F negligible the condition reduces to Felten's P·A > C: checking pays when the cost of one check is below g × 112 GEN, which is 1.10 GEN at 6 canaries per epoch, 5.29 GEN at 30 and 10.1 GEN at 60. The stakes on Bradbury's epoch-10 table ran from 53,481 to 453,936 GEN (committee-capture README), so for an actual validator the bound is higher in proportion to its self-stake. Testnet GEN has no market price, so I cannot say whether an LLM call costs more or less than that. The 112 GEN per miss also overstates deterrence for a validator whose misses mostly expire unflagged (a low seat rate, a low canary count, or partial laziness under the rate condition), and ignores the ban, whose cost in lost rewards I could not take from the repository.

## Where GenLayer differs

- **A wrong result is not always objectively wrong.** TrueBit's forced error and a crowdsourcing gold item have one right answer. A GenLayer validator applies an equivalence test to LLM output, and the vote-independence study found that when one validator dissents, each other member of the committee dissents only about 38% of the time. Canaries built on real non-deterministic disputes would punish reasonable judgement. That is why the specification penalizes only deterministic canaries and gross-error canaries that most of the committee rejected, and why the honest miss rate has to be measured before any penalty is switched on.
- **The expensive part of checking is the part that is hardest to test.** A deterministic canary proves that the validator executed the contract. It does not prove that it called its LLM. Requirement 2.4 exists for that reason, and class N canaries carry the weaker guarantee.
- **Committees are small.** A TrueBit task or an Arbitrum assertion is open to every verifier, so every verifier is tested by every forced error. A GenLayer canary tests four seats. With 48 validators the median outside validator is tested by one canary in 18, which is why the needed count is tens per epoch.
- **The existing fee rule does not reward the checker.** Felten's criticism of minority-based penalties applies: the Bradbury fee rule pays nothing to a dissenter in the minority, and 102 of the 241 disagree votes in five-seat rounds were in the minority. On a canary the dissenters are the majority, if most of the committee checks, and 3.3 pays them either way.
- **A validator can time out, or fail, instead of voting.** A timeout is neither a pass nor a miss, and a node whose LLM is down dissents on everything and passes every canary (8.2). Canaries test one direction of laziness only.
- **Votes are blind on chain.** Commit-reveal means a validator cannot copy another's vote from the chain within the round, so one canary tests each seat separately unless operators share results off chain (8.4). TrueBit needs the 2^(k−1) split and Arbitrum needs per-checker keys to get the same property.
- **Leaders are validators.** In TrueBit the Solver is the tested party's counterpart and is told by the protocol to err. On GenLayer a wrong deterministic result exposes the leader to a tribunal and a 5% slash (docs), so a canary needs an explicit exemption (6.4), and under S2 the leaders that inject are known validators.
- **There is a correction path already.** A canary that is wrongly accepted can be replaced before finality through the appeal machinery, which is what 6.3 relies on. Whether a protocol-triggered re-proposal exists today I did not establish.

## Recommendations

1. **Run a shadow period before any penalty.** Ten epochs at 60 canaries per epoch gives 2,400 scored seats network-wide, enough to estimate a 10% network miss rate to within a standard error of 0.6 points, and about 33 scored seats for the median outside validator. The proxies (5.8% and 25.6%) are too far apart to choose a threshold from.
2. **Do not enable penalties if the measured honest miss rate is near the Bradbury proxy.** At 25.6% the default rule gives 2.6 expected false flags per window among 46 validators; at 10% it gives 0.11. In this model and on this seat table, a 10% miss rate keeps the per-window false-flag probability for any tabled validator below 0.6%, but gives a 17.7% chance of at least one false flag in 90 epochs at the median seat rate. At 5% the two figures are 0.07% and 2.1%, which is why the proposed ceiling is 5%. The ceiling should be advisory until the rate is measured (5.6).
3. **Set the canary budget as a count.** 38 per epoch reaches 95% detection of an always-agree validator at the median outside seat rate within three epochs, 60 reaches 99.8%, 71 reaches 95% for every tabled validator. A 1% rate at today's traffic reaches 7.5%.
4. **Use the count-and-rate rule, and publish the rate threshold's trade-off.** At 10% honest misses it reduces expected false flags from 9.2 to 0.11 per window. It lets a half-lazy validator through 44.7% of the time; R = 34% cuts that to 20.6% and raises the false-flag probability at 10% honest misses from 0.26% to 1.4%.
5. **Denominate the penalty in stake.** The fee per seat is about 10⁻⁹ GEN. One idleness-sized slash per flag (112 GEN per miss at the minimum stake) makes checking the better strategy up to a per-check cost of 10.1 GEN at 60 canaries per epoch.
6. **Pay the dissenters on a canary, and reconsider the minority forfeit generally.** Without canaries a validator voting like the network average forfeits about 0.58% of fees and one that never dissents about 0.52%, so checking earns no premium. Speed-vs-dissent's recommendation to refund a vindicated first-round dissenter addresses the same gap.
7. **Start with sentinel leaders (S2) for measurement, and treat the protocol forced error (S1) as the design for penalties.** For measurement S2 needs no consensus change, its canaries come from known leaders, and it costs more traffic than its canary count (189 injector transactions for 60 canaries at a 31.8% sentinel share).
8. **Until canaries exist, publish the screen that already works.** Agreement when most of the committee dissents separated the one always-agree validator (37 of 37) from 48 others (at most 21.7%) on the retired deployment, from public data.
9. **Inject positive controls alongside canaries.** A test whose right answer is always "disagree" is passed by a validator that always dissents. Rounds with a correct result and a right vote of "agree", on the same templates, close that gap (1.6), and the lone-dissent rate (5.9) can be published from existing data.

## What a fuller treatment would add

- Balanced controls (negative and positive) evaluated in a repeated-game model with validators that adapt to the test and injectors that may be malicious. This report models one fixed strategy against negative controls.
- Longitudinal false-flag rates across the whole validator set with its real seat process, not one validator at the median rate.
- An adjudication rule for class N canaries: who decides that a perturbed non-deterministic output was a gross error, and by what test.
- A measurement of the honest miss rate, and of the honest false-dissent rate, by a pilot on a testnet. Every false-flag figure here depends on a rate that has not been observed.

## How this was reviewed

I drafted the specification and the model, then had a second Claude instance review the folder as an adversarial reviewer with access to the files, the earlier studies and the web. It did not write the first draft.

What the reviewer re-ran and recomputed:

- It ran `simulate.py` on a scratch copy of the repository. All 15 output files were byte-identical to `data/`.
- It recomputed the main figures with separate code (direct binomial and trinomial sums, no shared functions). For an always-agree validator at the median outside seat rate under the three-misses-and-half rule: 99.77% at 60 canaries per epoch and 7.47% at 6, over three epochs; 90.0% for the least-seated tabled validator and 44 of 46 validators at or above 95% at 60. At a 10% honest miss rate: 9.15 expected false flags per window under the count rule and 0.106 under the count-and-rate rule (medians 8.8% and 0.22%). Canaries needed for 95% detection in three epochs: 38 at the median outside rate, 71 for every tabled validator, 112 for the median within one epoch. Cost: 9.92% and 29.75% more rounds at 60 canaries of one and three rounds. Every one matched the files.
- It checked each figure in the text against `data/` and found no mismatch in the first draft.
- It traced every row of `inputs.csv` to the cited file. All values matched their sources. The proxies from the retired deployment are labelled as such wherever they are used; no figure mixes the two deployments without saying so.
- It fetched four of the cited sources: both Felten posts of September 4 and 5, 2019, the TrueBit paper (first 100,000 of 113,750 extracted characters) and Le et al. 2010. The thresholds C/(R+L) and P·A > C, both numeric examples, the one-in-a-thousand forced-error rate, the 500% to 5,000% tax estimate, and the 20-question entry test, five-in-20 screening and 255 workers all matched. Two descriptions were tightened (below). None of the four fetches was refused.

Changes made after the review:

- The claim that the fee rule favours always agreeing even at zero checking cost was withdrawn. It used the minority share of disagree votes from single-round transactions (65 of 74), a subset that leaves out most majority dissents. With the per-round counts for all five-seat rounds the two strategies forfeit 0.58% and 0.52% of fees, a difference of about three rounds. TL;DR 5, section (e), recommendation 6 and one "Where GenLayer differs" item were rewritten, and `simulate.py` now computes both.
- The break-even now counts canaries as a share of non-leader seats, g = c ÷ (605 + c), where the draft used 0.8 × the canary rate. The fee-only break-even at C = 0.1 F moved from 12.7% to 11.2%, and the stake-denominated bound at 60 canaries from 8.96 to 10.1 GEN per check.
- The 112 GEN per miss is now stated as my arithmetic on two sourced inputs (0.8% of self-stake per strike; 42,000 GEN minimum) and as a floor, since no Bradbury validator was at the minimum.
- Requirement 2.5 was changed. A commitment posted only on injector-funded rounds would have marked the rounds that can be canaries; sentinels now commit on every round they lead.
- Requirement 2.6 was added: under S2 the decision to perturb is committed before the committee is known, which closes a way for a sentinel to aim canaries at one validator. Section 8.6 was corrected to match.
- The statement that S2 needs no consensus change was narrowed to measurement, with its three conditions; penalties, automatic replacement and the leader exemption need protocol changes under either source.
- The penalty switch (5.6) now uses the median per-validator miss rate. A pooled network rate would have kept penalties off exactly when many validators were not checking.
- The ladder's step 1 now says that forfeiting the fee of a validator that agreed with an accepted canary is a new deduction, not the existing minority rule; 3.3 says paying minority dissenters on a canary is new too.
- S2's traffic cost was added: 189 injector transactions for 60 canaries at a 31.8% sentinel share, 960 with three equal-chance sentinels.
- Sections 8.2 and 8.4 and the limits now say that a validator dissenting on everything passes at negligible fee cost on Bradbury, that operators sharing one execution all pass, and that under S1 each leader knows its own canary rounds. A lone-dissent rate was added as the matching control.
- The seat-rate caveat was quantified (epochs 2 and 3 had all-Labs committees and hold 25.5% of transactions, so outside rates are about 1.34 times the tabled ones), and the two untabled validators are stated as not covered.
- The model's scoring assumptions (no voids, no timeouts by the lazy validator, one window at a time) were written into the model section and the limits.
- The title and one heading were made neutral ("testing whether validators check", "Model on repository data"); the results are exact binomial sums with a Monte Carlo cross-check, not a simulation of the chain.
- TrueBit: the 2^(k−1) split and the disclosure penalty are now described as the paper has them (the split appears per Verifier in one place and as a cap on the total in another; the penalty is from an appendix patch). Le et al.: the finding is now stated as the paper's result on a uniform answer mix.
- `simulate.py`: reads the per-epoch counts by position with a check against the total, drops one unused input, and adds the per-round disagree counts and the Labs seat share to `inputs.csv`.

Not changed: the detection, false-flag, canaries-needed and cost figures.

ChatGPT and Gemini then each reviewed the text on December 3, 2026 (ChatGPT opened the raw README and returned "major revision"; Gemini was given the full text). I received their points as one consolidated list, which marks some items by reviewer and not others, so the two lines below attribute only what that list attributes and the third covers the rest.

- **ChatGPT.** Applied: its main point, that every canary has the same right vote so passing shows agreement with a known answer and not checking; positive controls are now a requirement (1.6, 5.8), the lone-dissent control is a parameter (5.9), and the lead, limits and recommendations say the model covers the always-agree strategy only. Applied with Gemini: the seven model points in the third line. Not adopted: none.
- **Gemini.** Applied with ChatGPT: the seven model points in the third line. Not adopted: its correction of the Kleros figure to 19. The post itself writes the condition as a stake above 20 times the fee, so I kept the post's figure with attribution and added that t ÷ (1 − t) is 19.
- **From the two reviews together.** Model: the fixed-seat-probability and independence assumption is stated beside the binomial and in the limits; a 90-epoch simulation of rolling windows with cleared windows was added (`longitudinal.csv`), with a common-shock sensitivity row; non-random voiding and its blind spot for collective non-checking are stated; 5.3 now says a flag clears misses and scored seats; the constant 112 GEN per miss is called an approximation; the 0.26% and 0.22% figures are reconciled. Specification: 1.5 rewritten with the finalization-delay or distinguishability trade-off named; class N narrowed to templates plus an adjudicator and marked as an open problem (1.1, 1.3, 7.2); 2.4 is a MUST; injector bond, disclosure slash and reporter share are parameters and numbered requirements (7.1, 7.5); two abuse cases added to 8.4; scoring defined for every vote code (4.3); a list of what needs protocol changes (section 9); the penalty gate's limit stated and made advisory (5.6); a sentence on cap timing (8.5). Wording: six over-claims softened (TL;DR 1, 2 and 6, both "leak" sentences, the lead's false-flag sentence, the ceiling sentence). Literature: source-depth notes placed where Luu et al. and Oleson et al. are first described; Lee and Bak marked as a rollup setting; the TrueBit split and the crowdsourcing analogy qualified. Added: "What a fuller treatment would add" and a two-sentence description of a round near the top.
- **A change the new simulation forced.** At a 10% honest miss rate the 90-epoch chance of at least one false flag is 17.7% at the median seat rate. I lowered the default `CANARY_HONEST_MISS_CEILING_BPS` from 1,000 to 500, where it is 2.1%.

## Limits

- **This is a design proposal and a model.** No canary transaction was sent. No part of the specification has been implemented or tested against the node or the contracts, whose source is not public.
- **There is no evidence that any validator was not checking.** The one validator that agreed 806 times in 806 votes was on a retired test network and its on-chain name suggests a deliberate test. A node that could not execute and agreed by default would look the same. Nothing here is a claim about any Bradbury validator.
- **The honest miss rate is unknown.** 1%, 5% and 10% are assumptions. The 5.8% and 25.6% proxies come from organic disagreements, which are a different situation, and the Bradbury proxy rests on 133 votes.
- **Rates come from one testnet window.** Traffic (605 per epoch), seat shares and timeout rates are from Bradbury's first ten epochs, with test tokens and partly test traffic. Seat shares include early epochs with Labs-only committees.
- **Scoring is idealised.** The detection figures assume every canary is scored: no voids, no timeouts by the lazy validator, and under S2 a sentinel leader for every canary. Voided or unscored canaries lower detection in proportion.
- **Two validators are outside the table.** The 46 tabled validators have at least 150 seats; the others are seated less often and would be detected more slowly than the least-seated figure.
- **One strategy is modelled.** Every detection figure is for a validator that always agrees, against negative controls. Passing canaries shows agreement with a known answer, not that checking happened. Positive controls (1.6) are specified and not modelled.
- **Seat draws are treated as independent with a fixed probability per validator.** Real committees are stake-weighted, stake shares changed over the period, and seats can cluster.
- **Per-window figures are not cumulative risk.** The 90-epoch simulation covers one validator at the median seat rate with no timeouts; it is not a simulation of the 46.
- **Correlated honest errors are not in the main figures.** A shared provider, model or bug would raise false flags above the independent figure; the common-shock row shows the direction with invented parameters.
- **Voiding is not random.** Class N canaries are voided on how the committee voted, so their scored seats are selected on the outcome, and majority voiding hides collective non-checking.
- **The penalty gate (5.6) cannot tell honest error from coordinated non-checking.**
- **Independence is assumed.** Seats in different canaries and misses on different canaries are treated as independent. The vote-independence study shows votes are correlated through the transaction, and a badly built canary would be missed by many honest validators at once. The voiding rule addresses that for class N only.
- **Committee selection is taken from observed seat frequencies,** not from the stake-weighted rule, and the leader is assumed to be one of the five seats and uniform among them.
- **The break-even is a per-seat, risk-neutral comparison with pooled inputs.** It ignores appeals, majority timeouts, the ban, inflation rewards, reputation and delegation. Checking cost and the GEN price are free variables. The 0.58% against 0.52% comparison assumes the minority of every round is unpaid, which was observed only in single-round transactions, and its difference is about three rounds' worth.
- **Rounds per canary is assumed** (one to three). I did not establish how many leader rotations a rejected canary would consume on Bradbury, or who pays for them.
- **Indistinguishability is asserted, not shown.** Whether a validator can recognise an injected transaction or a sentinel-led round from metadata is an empirical question. Under S2 the leader's identity is public.
- **Canaries test one direction, and test access to an execution.** A validator that dissents or errors on everything passes, at a fee cost that is negligible on Bradbury. Validators that share one execution off chain all pass. A validator that executes deterministic code and skips LLM calls passes class D.
- **Vote codes are inferred.** Codes 1 and 2 as agree and 4 as dissent follow the speed-vs-dissent reading, which that study marks as an inference.
- **Literature.** Each source was read through an automated extraction of the page, not line by line. The reviewer re-fetched four of them (see the review record). For Luu et al. I opened the abstract page only; for Oleson et al. the abstract and the authors' patent, not the paper. The claim that the Verifier's Dilemma paper proposes an ε-consensus computer is from a university news feature. Figures quoted from papers should be checked against the originals before being relied on.
- **Docs.** I opened the Slashing and Optimistic Democracy pages on December 3, 2026. Statements about the equivalence principle and vote codes are taken from earlier READMEs in this repository, not re-read.

## Sources

Opened for this study:

- Luu, Teutsch, Kulkarni, Saxena. "Demystifying Incentives in the Consensus Computer." ACM CCS 2015. Abstract page: <https://eprint.iacr.org/2015/702>
- "The Dilemma That Shook the Blockchain World, a Decade On." NUS School of Computing: <https://www.comp.nus.edu.sg/features/the-dilemma-that-shook-the-blockchain-world-a-decade-on/>
- Teutsch, Reitwiesner. "A scalable verification solution for blockchains." arXiv:1908.04756: <https://arxiv.org/pdf/1908.04756>
- Felten. "The Cheater Checking Problem: Why the Verifier's Dilemma is Harder Than You Think." Offchain Labs, September 4, 2019: <https://medium.com/offchainlabs/the-cheater-checking-problem-why-the-verifiers-dilemma-is-harder-than-you-think-9c7156505ca1>
- Felten. "Cheater Checking: How attention challenges solve the verifier's dilemma." Offchain Labs, September 5, 2019: <https://medium.com/offchainlabs/cheater-checking-how-attention-challenges-solve-the-verifiers-dilemma-681a92d9948e>
- Felten. "How Not to Solve the Verifiers' Dilemma." Offchain Labs, September 13, 2019: <https://medium.com/offchainlabs/how-not-to-solve-the-verifiers-dilemma-e5fb1af49661>
- Lee, Bak. "Looking for Attention: Randomized Attention Test Design for Validator Monitoring in Optimistic Rollups." arXiv:2505.24393v2: <https://arxiv.org/html/2505.24393v2>
- Le, Edmonds, Hester, Biewald. "Ensuring quality in crowdsourced search relevance evaluation: The effects of training question distribution." SIGIR 2010 Workshop on Crowdsourcing for Search Evaluation: <https://ai.ischool.utexas.edu/cse2010/materials/leetal.pdf>
- Oleson, Sorokin, Laughlin, Hester, Le, Biewald. "Programmatic Gold: Targeted and Scalable Quality Assurance in Crowdsourcing." AAAI HCOMP workshop 2011. Abstract as indexed at <https://aitopics.org/tag/gold%20unit>; mechanism from US patent 8,554,605 by the same authors: <https://uspto.report/patent/grant/8554605>
- Liu, Steyvers, Ihler. "Scoring Workers in Crowdsourcing: How Many Control Questions are Enough?" NeurIPS 2013: <https://papers.nips.cc/paper_files/paper/2013/file/cc1aa436277138f61cda703991069eaf-Paper.pdf>
- "Quality Control in Crowdsourcing: A Survey of Quality Attributes, Assessment Techniques and Assurance Actions." arXiv:1801.02546 (used to locate the crowdsourcing papers; not quoted): <https://arxiv.org/pdf/1801.02546>
- George. "Uncommon answers: deposit sizes, lazy strategies, and peer prediction." Kleros blog, May 28, 2024: <https://blog.kleros.io/incentivizing-jurors-to-honestly-report-uncommon-answers-deposit-sizes-lazy-strategies-and-peer-prediction>
- GenLayer docs, read December 3, 2026: [Slashing](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy/slashing), [Optimistic Democracy](https://docs.genlayer.com/understand-genlayer-protocol/core-concepts/optimistic-democracy).
- Earlier reports in this repository: [speed-vs-dissent](../speed-vs-dissent/), [vote-independence](../vote-independence/), [validator-reliability](../validator-reliability/), [fee-split](../fee-split/), [three-strikes](../three-strikes/), [idleness-bans](../idleness-bans/), [slash-enforcement](../slash-enforcement/), [committee-capture](../committee-capture/), [chain-census](../chain-census/).

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
