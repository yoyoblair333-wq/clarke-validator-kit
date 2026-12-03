# Every consensus event on chain 4221: 738,244 events, 60,440 transactions, and what they prove

> **Scope note, Dec 3:** this report covers the deployments I knew about when I wrote it. A later scan found 17 staking contracts on chain 4221, not three. See the [chain census](../chain-census/).

**A full-history study of GenLayer's testnet chain. I pulled every consensus event the three deployments have ever emitted (block 0 to 807,454, Oct 22 – Dec 3, 2026) and used them to test GenLayer's documented rules against what the contracts actually did.**

Data: [`data/stats.json`](data/stats.json), [`data/bradbury_stable.json`](data/bradbury_stable.json). Collector: [`collect.js`](collect.js) (about 5 minutes in a browser). Statistics: [`fit.py`](fit.py).

This supersedes the small-sample parts of my earlier [Bradbury study](../bradbury-consensus/) (238 transactions) and explains the "third deployment" from my [three-deployments survey](../three-deployments/).

---

## TL;DR

1. **The live selection parameters are on chain, and they differ by deployment.** `SetValidatorWeightParams` events give α = 0.6 everywhere, **β = 0.5 on Bradbury and Clarke, but β = 0.4 on the third deployment**. The docs give only 0.5.
2. **Bradbury's selection follows its on-chain parameter.** Linear stake is rejected outright. With today's stakes the seats look steeper than `stake^0.5` (best fit 0.60–0.65), but that is an artefact: stakes grew unevenly during the window. Using stakes rebuilt epoch by epoch, **β = 0.5 fits well (p = 0.85)**. See the [stake-economics study](../stake-economics/). *(Corrected Dec 3: the first version of this report presented the 0.60–0.65 fit as a real gap.)*
3. **Leaders are chosen uniformly inside the committee, not by stake.** Uniform fits (p = 0.35); stake-weighted and √stake-weighted are both rejected (p < 0.0001). The docs describe leader selection as stake-weighted. Activators are uniform, as documented (p = 0.36).
4. **The "third deployment" is a retired network, and its history is a case study in how one contract can stall consensus.**
   - It ran Oct 22 – Nov 30 and handled **55,452 transactions**, eleven times Bradbury's total.
   - From Nov 1, **two contracts deployed one block apart caused 99% of 77,174 leader timeouts**. Every validator timed out on them at the same 65–72% rate, so the cause was the contracts, not the nodes.
   - 23,797 transactions used up three leader attempts each and finalized unaccepted. About two thirds of all leader activations in that period ended in a timeout.
5. **Appeals behave differently from the docs.**
   - Appeal validators are always fresh (0 overlaps in 4,931 appeal seats), as documented.
   - On the retired network, **60% of 7-validator appeals overturned the result** (353 of 588). The next round then seated **43–49 validators, apparently the entire set**, not 11.
   - Appeal bonds recorded on chain are 1,400–13,800 base units. If that is GEN wei, appealing is effectively free.
   - Bradbury: 33 appeals, none overturned.
6. **Bradbury's reliability problems are stable and concentrated.** With 20× the data of my first study, the same validators time out: StakingCabin 22%, blockscope 21%, Finoa 19%, RubyNodes 10% of their votes, against a network rate of 1.2%.
7. **Clarke has never run a transaction.** Zero consensus events in its whole history.

---

## 1. Dataset

| | Bradbury | Third deployment ("d3") | Clarke |
|---|---:|---:|---:|
| First consensus event | Nov 25, block 705,773 | Oct 22, block 48,833 | none |
| Last consensus event | live | Nov 30, block 748,232 | none |
| Transactions | 4,988 | 55,452 | 0 |
| Accepted | 4,938 | 22,380 | |
| Votes revealed | 24,992 | 131,494 | |
| Leader timeouts | 80 | 77,626 | |
| Undetermined | 7 | 5,133 | |
| Cancelled | 1 | 4,568 | |
| Appeals | 33 | 648 | |

Method: `eth_getLogs` on the three ConsensusMain contracts for 19 event types (`NewTransaction`, `TransactionActivated`, `TransactionReceiptProposed`, `VoteCommitted`, `VoteRevealed`, `AppealStarted`, `TransactionLeaderTimeout` and others). Vote types were checked empirically against round results: type 1 and type 2 (finished with return / with error) both count as agree, 3 is timeout, 4 is disagree.

## 2. The weight parameters are on chain

| Deployment | Set at block | α | β |
|---|---:|---:|---:|
| d3 | 48,380 | 0.6 | **0.4** |
| Bradbury | 695,044 | 0.6 | 0.5 |
| Clarke | 714,456 and 714,804 | 0.6 | 0.5 |

GenLayer's docs define validator weight as `(α·self + (1−α)·delegated)^β` with defaults 0.6 and 0.5. The retired deployment ran a flatter curve (0.4), which matters there because 96.5% of its stake is delegated. Anyone modelling rewards should read these events, not the docs.

## 3. Bradbury selection, with 12,520 seats

Bradbury started on Nov 25 with only GenLayer Labs validators (7–11 for the first two days). Partners joined around block 720,000, and the set has been stable at 46–48 since block 740,000. All tests below use that stable window: 2,554 proposals, 45 validators present throughout, stakes from the current snapshot.

**Seats** (5 distinct validators per proposal, simulated without replacement):

| Exponent β in `stake^β` | χ² (df 44) | p |
|---|---:|---:|
| 0.40 | 150.5 | <0.0001 |
| **0.50 (on-chain parameter)** | 67.1 | **0.014** |
| 0.55 | 45.9 | 0.39 |
| **0.60** | 34.9 | 0.84 |
| **0.65** | 32.1 | 0.91 |
| 0.70 | 47.8 | 0.32 |
| 1.00 (linear) | 393.5 | <0.0001 |

The table above uses **today's stakes**, and that is its flaw. Bradbury's stakes more than tripled through inflation rewards during this window, and unevenly, so today's snapshot understates how far apart validators were earlier. The [stake-economics study](../stake-economics/) rebuilds every validator's stake at every epoch from staking events and refits: **β = 0.5 fits (best p = 0.85)** and 0.6 no longer wins, though it isn't excluded. The seats are consistent with the configured parameter. Linear stake is rejected under every variant.

**Leader** (first leader of each transaction, 2,538 cases):

| Rule for choosing the leader among the 5 | χ² (df 44) | p |
|---|---:|---:|
| **Uniform** | 47.1 | **0.35** |
| ∝ stake^0.5 | 112.9 | <0.0001 |
| ∝ stake | 372.6 | <0.0001 |

So a validator's chance of leading is its chance of being seated times one fifth. The docs say the leader is picked by stake weight. In effect the stake weighting is applied once (committee), not twice.

**Activator** (2,506 cases): uniform fits (p = 0.36), √stake is rejected. This matches the docs.

**What this means for operators:** expected leader fees scale with seats, not with stake a second time. And since leader choice is uniform, a small validator that gets seated leads as often as a large one.

## 4. Post-mortem of the retired deployment

Its activity in 50,000-block buckets:

| Blocks from | New txs | Accepted | Leader timeouts | Undetermined | Cancelled |
|---|---:|---:|---:|---:|---:|
| 50,000 | 2,509 | 2,740 | 5 | 1 | 16 |
| 100,000 | 2,423 | 2,583 | 83 | 11 | 21 |
| 150,000 | 2,542 | 2,623 | 72 | 11 | 12 |
| **200,000** | 3,996 | 2,044 | **4,820** | 77 | 340 |
| 250,000 | 6,405 | 1,154 | **12,147** | 11 | 953 |
| 300,000 – 600,000 (7 buckets) | 36,273 | 9,700 | 60,207 | 207 | 3,222 |
| **650,000** | 5,935 | 1,227 | 240 | **4,602** | 4 |
| 700,000 | 501 | 247 | 52 | 213 | 0 |

**Phase A (Oct 22–31): healthy.** Leader timeout rate 1.9%. Of 160 timeouts, 128 belong to one validator named "not-so-honest-validator", which timed out on all 128 of its leader slots. That looks like a deliberate fault-injection test.

**Phase B (Nov 1 – ~Nov 21): two contracts absorb the network.**
- Contracts `0x29d54f6f…` and `0x1b42d1d0…` first appear at blocks 221,068 and 221,069.
- They received 34,116 of the phase's 46,674 new transactions and caused **76,415 of 77,174 leader timeouts (99.0%)**.
- Only 505 of their transactions were ever accepted.
- The other 1,764 contracts were fine: 1,641 of them had zero leader timeouts.
- Every leader failed on them at about the same rate (65–72% across the ten busiest leaders), so no operator was at fault.
- Typical fate: **three leader timeouts, then finalized without acceptance** (23,797 transactions), or one timeout then cancelled (4,495).

Each such transaction used up three leader activations. Of 114,758 leader activations in this phase, about two thirds ended in a timeout.

**Phase C (from block 650,000): the same contract, a different failure.** `0x1b42d1d0…` sent 3,843 more transactions; 3,841 ended **Undetermined**, with almost no leader timeouts. Something changed around block 650,000 (a protocol or node upgrade, or the contract's own behaviour) that turned slow timeouts into fast "undetermined" results.

**Then it stopped.** The last consensus event is Nov 30. Bradbury's first is Nov 25, with 37 of the same operators. Today 55 of the retired network's validators show as quarantined, which is what you'd expect from a network nobody is running, and which explains the "quarantined and selectable" contradiction in my earlier survey. It still holds 603.6M GEN of stake.

**Why this matters for mainnet.** I can't tell whether those two contracts were a GenLayer stress test or a user's broken app. Either way the data shows the cost: a contract whose execution always times out consumes three leader slots per call, and the sender can repeat it tens of thousands of times. Whether the sender pays enough for that is the question the fee model has to answer; the [fee-simulator comparison](../gas-simulator-testnet/) shows rotations are paid at a reduced rate.

## 5. Appeals

| | Bradbury | d3 |
|---|---:|---:|
| Appeals | 33 | 648 |
| Distinct appellants | 5 | 7 |
| Appeal validators already used in that transaction | 0 of 228 | 0 of 4,703 |
| 7-validator appeals: upheld / overturned | 26 / 0 | 232 / 353 |
| Larger appeal panels seen | 13 | 11, 13, 21, 23 |

- **Fresh validators:** confirmed. No appeal validator had served earlier in the same transaction.
- **Escalation:** the docs describe 5 → 7 → 11. On d3, after a 7-validator appeal overturned a result, the next round seated **43 to 49 validators** (364 such rounds), apparently everyone available. Most of those rounds then voted unanimously to agree. Panels of 13 and 23 appear on repeat appeals.
- **Who appeals:** 7 wallets made all 648 appeals on d3, which suggests scripted testing, not organic disputes. That is worth knowing before reading the 60% overturn rate as a sign of bad first-round decisions.
- **Bonds:** the `bond` field holds 1,400 to 13,800 base units (most often 2,100). If the unit is GEN wei, the bond is economically zero and can't deter frivolous appeals. If it is another unit, the docs should say which.

## 6. Reliability on Bradbury (full history)

| Validator | Votes | Vote timeouts | Rate | Leader slots | Leader timeouts |
|---|---:|---:|---:|---:|---:|
| StakingCabin | 252 | 55 | 22% | 48 | 10 |
| blockscope | 207 | 43 | 21% | 34 | 9 |
| Finoa Consensus Services | 239 | 46 | 19% | 61 | 16 |
| Nodes.Guru | 54 | 16 | 30% | | |
| RubyNodes | 336 | 33 | 10% | 60 | 4 |
| *Whole network* | 24,992 | 301 | 1.2% | 5,034 | 80 |

Three validators account for 35 of the network's 80 leader timeouts. 25 leaders have never timed out. The same names topped my 238-transaction sample, so this is persistent, not noise.

Other Bradbury facts:
- 98.8% of rounds end in majority agree.
- 8 of 25,000 committed votes were never revealed (the docs attach a 1% slash and a strike to that).
- 7 transactions ended undetermined.

## 7. Docs vs chain: scorecard

| Documented rule | Chain says | |
|---|---|---|
| Weight = (0.6·self + 0.4·delegated)^0.5 | Parameters confirmed on Bradbury and Clarke, and Bradbury's seats fit β = 0.5 once stakes are rebuilt per epoch; **0.4 on d3** | ✓ / differs on d3 |
| Leader picked by stake weight | Uniform within the committee | **differs** |
| Activator picked uniformly | Uniform | ✓ |
| Appeal validators are fresh | 0 overlaps in 4,931 seats | ✓ |
| Committee grows 5 → 7 → 11 | 5 → 7 → 43–49 on d3 | **differs** |
| Non-revealed vote costs 1%, split 80/20, after a two-epoch delay | 0.8% of self-stake and 0.2% of delegated stake, two epochs later ([details](../stake-economics/)) | ✓ |
| Chain 4221 hosts Clarke and Bradbury | Also a retired deployment with 55,452 transactions and 603.6M GEN staked | **undocumented** |

## 8. Recommendations

1. **Document per-deployment parameters** and point to `SetValidatorWeightParams` as the source of truth.
2. **Expose stake by epoch.** Weights use stake from two epochs back (rewards confirm this to four digits); operators can't check their weight without replaying events.
3. **Correct the docs on leader selection** (uniform within the committee), or change the contract if stake-weighting was intended.
4. **Add a circuit breaker for contracts that always time out.** After N consecutive leader timeouts on one recipient, raise its fee or queue it. Two contracts should not be able to consume most of a network's leader slots.
5. **Clarify appeal escalation and bond units**, and state whether a whole-set round after a successful appeal is intended.
6. **Say what happens to the 603.6M GEN staked on the retired deployment**, and remove it from tooling that lists live validators.
7. **Contact the persistently timing-out operators.** The same names lead the list in the full history and in the latest nine hours.

---

## Limits

- The seat table in section 3 uses today's stakes; the per-epoch refit is in the stake-economics study. I did not fit d3, whose delegated stakes I could not rebuild reliably.
- "Retired", "stress test" and "scripted" are my readings of the pattern. The chain shows what happened, not why.
- Leader-timeout attribution assigns each timeout to the most recently activated leader of that transaction.
- Slashing and rewards are covered in the [stake-economics study](../stake-economics/).

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
