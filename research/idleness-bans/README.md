# Idleness bans on chain: 230 bans checked against the three-strike rule

> **Scope note, Dec 3:** this report covers the deployments I knew about when I wrote it. A later scan found 17 staking contracts on chain 4221, not three. See the [chain census](../chain-census/).

**GenLayer's docs say a validator is banned after three idleness strikes in an epoch, for the current and the following epoch. This study checks every ban event on two deployments of chain 4221 against that rule: 6 on Bradbury and 224 on the retired third deployment. (The chain has 1,016 ban events in all; the others are on contracts I found later.) The rule holds for every ban on Bradbury and for 147 of 149 first bans on the retired deployment, and strikes are on chain as their own event.**

> **Updated Dec 3 (second version).** The first version counted strikes indirectly, from replacement events and slash sizes, and recommended that the protocol emit a strike event. One already exists: the slashing contract emits `SlashedFromIdleness` for every strike. This version uses it. The earlier conclusions hold, and the Bradbury strikes the first version couldn't see are now identified.
>
> **Follow-up, Dec 3:** the three exceptions on the retired deployment below are resolved in the [three-strikes study](../three-strikes/). Counting strikes by the epoch they are recorded in, not by the event's epoch field, all 149 first bans there fall on the third strike.

Data: [`data/stats.json`](data/stats.json). Ban and consensus events come from the scan used in the [full-history study](../full-history/), head block 807,573. Strike events are a separate scan of the whole chain for the `SlashedFromIdleness` topic.

---

## TL;DR

1. **Strikes are emitted as on-chain events.** The slashing contract emits `SlashedFromIdleness(validator, txId, epoch, percentage, type)` and on Bradbury the count of these events matches the slashes exactly. The genlayer-js source at 1.1.8 defines it with four fields in an unexported ABI, and the 2.2.0 release doesn't define it at all; the deployed contracts emit five fields. The fifth appears to be the kind of duty that was missed.
2. **On Bradbury, all six bans fired on exactly the third strike of the epoch,** in the same block as that strike and naming its transaction.
3. **On the retired deployment, 147 of 149 first bans fired on exactly the third strike.** The other two fired on the second. All 224 bans there are in the same block as a strike and name its transaction.
4. **On Bradbury, each strike cost 0.8% of self-stake** (the documented 1%, of which 80% comes from self-stake). There are 24 strike events and 12 slashes: six validator-epochs with three strikes paid 2.4% and six with one strike paid 0.8%. That accounts for every slash applied on Bradbury up to the scan.
5. **The strikes my first version couldn't see were type-1 strikes with no consensus event.** Three of them (blocks 706,411, 706,738 and 706,841) appear only in the idleness and slashing contracts' logs.
6. **Banned validators stopped appearing.** The four validators banned in Bradbury's epoch 2 had 35 to 52 commits or leader activations before the ban, one between them after it, and none in epoch 3, when the network recorded 3,733. All were back in epoch 4.
7. **Three more contracts on this chain emit the same strike event** (1,193, 204 and 10 strikes). I have not identified them: they could be further deployments or earlier slashing contracts of the known ones.

---

## 1. What the docs say

From the slashing page:

- a missed activation, proposal, commit or reveal duty leads to the idle participant being replaced or rotated;
- repeated idleness or failure to reveal adds epoch strikes; a failure to reveal a committed vote records a slash and a strike;
- the ban threshold is a configured default, currently three strikes in an epoch;
- a ban excludes the validator for the current and following epoch;
- the slash is 1% of stake per idleness or non-reveal, drawn 80% from self-stake and 20% from delegated stake, and these values "can differ by deployment".

## 2. Method

- **Bans.** Each `ValidatorBannedIdleness` event, as decoded from the deployed contracts, carries the validator, a transaction id, the epoch the ban starts and the epoch it ends. Each is paired with a `ValidatorQuarantined` event (230 of 230).
- **Strikes.** I scanned the whole chain for the `SlashedFromIdleness` topic (`0x8bff456e…`, the five-field signature; the four-field signature in the SDK matches nothing). Five contracts emit it. Bradbury's is `0x3927c3a6…` (24 events) and the retired deployment's is `0x9c301896…` (702 events). The percentage field is 100 basis points in every event.
- **Join.** For each ban I counted the strike events for the same validator and epoch up to the ban's block.
- **Types.** The fifth field takes the values 1 to 4 on Bradbury. Matching them to consensus events on Bradbury gives: 1 = activator did not activate, 2 = leader idle, 3 = validator replaced before committing, 4 = committed and did not reveal. This mapping is my inference from the 24 Bradbury strikes; it is not documented. 21 of the 24 coincide with an independent consensus event of the matching kind in the same block. The other three are the type-1 strikes below.

## 3. Bradbury

### The six bans

| Validator | Epoch | Strikes, in order (block: type) | Ban block | Slash for that epoch |
|---|---:|---|---:|---:|
| …78a75e | 2 | 706,411: activation · 706,485: leader idle · 706,494: replaced | 706,494 | 2.4% |
| …89d3cf | 2 | 706,647: leader idle · 706,655: leader idle · 706,670: replaced | 706,670 | 2.4% |
| …afc13a | 2 | 706,738: activation · 706,751: replaced · 706,761: replaced | 706,761 | 2.4% |
| …8ba4e3 | 2 | 706,841: activation · 706,851: replaced · 706,858: activation | 706,858 | 2.4% |
| …d12821 | 4 | 722,724: replaced · 722,752: replaced · 723,137: replaced | 723,137 | 2.4% |
| …84ad2d | 8 | 780,507: leader idle · 780,708: no reveal · 780,743: activation | 780,743 | 2.4% |

Every ban is in the block of the validator's third strike and carries that strike's transaction id.

### Validator-epochs with one strike

| Validator | Epoch | Strike (block: type) | Banned? | Slash |
|---|---:|---|---|---:|
| …ccd6c5 | 2 | 706,391: replaced | no | 0.8% |
| …958f78 | 2 | 706,563: replaced | no | 0.8% |
| …27e9f1 | 2 | 706,809: activation | no | 0.8% |
| …8a1514 | 2 | 706,916: replaced | no | 0.8% |
| …c14449 | 6 | 746,893: no reveal | no | 0.8% |
| …84ad2d | 7 | 774,218: no reveal | no | 0.8% |

- These two tables hold all 24 of Bradbury's strikes (six rows of three, six rows of one) and correspond to all 12 of its slashes. Slash size is 0.8% of self-stake per strike in every case.
- Up to block 807,573, no validator on Bradbury has had exactly two strikes in an epoch.
- The first four rows are the slashes my [stake-economics study](../stake-economics/) listed as having no known cause.
- Three type-1 strikes in the first table (blocks 706,411, 706,738 and 706,841) have no event from the consensus contract in their block. In each of those blocks the idleness contract (`0xb33ddcdf…`, named Idleness in the docs' Bradbury manifest) logs an event carrying the transaction id, the struck validator and a second validator, next to the strike. I read that as a replacement recorded by the idleness contract. The other three type-1 strikes coincide with `ActivatorReplaced`. That is why the first version of this report saw only two incidents before those bans.

### Was the exclusion enforced?

Commits plus leader activations per epoch for each banned validator (the network total was 3,200 to 3,900 per full epoch):

| Validator | Ban epoch | Before the ban, same epoch | After the ban, same epoch | Next epoch | Epoch the ban ends |
|---|---:|---:|---:|---:|---:|
| …78a75e | 2 | 35 | 1 | 0 | 128 |
| …89d3cf | 2 | 35 | 0 | 0 | 118 |
| …afc13a | 2 | 52 | 0 | 0 | 110 |
| …8ba4e3 | 2 | 43 | 0 | 0 | 121 |
| …d12821 | 4 | 0 | 0 | 0 | 1 |
| …84ad2d | 8 | 12 | 0 | 0 | 28 |

- A ban recorded as "epoch 2 until epoch 4" covers the rest of epoch 2 and all of epoch 3. The validator votes again from epoch 4. This is the docs' "current and following epoch".
- Rewards are a separate matter. The stake-economics study found a validator banned in epoch 2 earning nothing in epochs 3 and 4, so rewards resume an epoch later than voting does.
- The single event after a ban (…78a75e) is probably a duty on a transaction it was already assigned to.
- …d12821 never responded in epoch 4: its three replacements were its only appearances.
- All six slashes were applied two epochs after the offence epoch, as documented.

## 4. The retired deployment

702 strike events and 224 bans. Counting, for each ban, the validator's strikes in that epoch up to the ban's block:

| Strikes at the first ban of a validator-epoch | Validator-epochs |
|---:|---:|
| 2 | 2 |
| 3 | 147 |

| Strikes in an epoch, validator not banned | Validator-epochs |
|---:|---:|
| 1 | 66 |
| 2 | 17 |
| 3 | 1 |

- So the three-strike rule describes 147 of 149 first bans, and 83 of the 84 validator-epochs without a ban stayed under three.
- The three exceptions (two bans on a second strike, one validator with three strikes and no ban) are all on this older deployment. I haven't explained them. Candidates: a strike credited to a neighbouring epoch, a different threshold or a reset on that deployment, the node bugs noted in Limits, or my block-level join missing the order of events inside a block.
- The other 75 ban events came later in an epoch that already had a ban: one on a third strike and 74 on a fourth to eighth. A ban event did not follow every further strike: the number of bans equals strikes minus two in 106 of the 149 validator-epochs.
- Strike types on this deployment: 268 replaced-before-commit, 232 leader idle, 159 missed activation, 4 no reveal, and 39 with values 9, 10 and 13 that Bradbury has not emitted. I apply Bradbury's type mapping to this older deployment without independent confirmation.
- All 56 validators ever banned there were banned at least once in its final epoch (115 bans), which spans the second half of the timeout storm in the [full-history study](../full-history/) and the period after it.
- For the 93 bans before epoch 24, no banned validator shows a commit or leader activation in the epoch after its ban (0 of 93), and in 59 the validator was active again in the epoch the ban ended.

## 5. Other contracts emitting strikes

The chain-wide scan found the same event from three more contracts:

| Contract | Strikes | Blocks |
|---|---:|---|
| `0x8ded63c3…` | 1,193 | 416,017 – 699,765 |
| `0x1c51d292…` | 204 | 757,754 – 764,988 |
| `0x0450e955…` | 10 | 539,714 – 542,690 |

My [three-deployments survey](../three-deployments/) found three consensus deployments on this chain. These contracts may belong to further deployments, or be replacement modules or test contracts; I have not looked at them beyond counting strikes.

## 6. Questions for the team

1. **Is the strike type the transaction's status code?** The seven values seen (1, 2, 3, 4, 9, 10, 13) match the documented status codes for phases in which someone owes a duty; see the [three-strikes study](../three-strikes/).
2. **Is a repeat ban event in the same epoch intended?** It happened in 12 validator-epochs outside the final epoch.
3. **What distinguishes the two kinds of type-1 strike?** Three of the six on Bradbury coincide with `ActivatorReplaced` and three have no consensus event in their block.

## 7. Recommendations

1. **Add the five-field `SlashedFromIdleness` event to the SDK** and document the type codes. The four-field definition in the 1.1.8 source has a different topic hash, so it decodes none of these events.
2. **Update the SDK's `ValidatorBannedIdleness` definition** to include the transaction id.
3. **Show strikes on the portal's validator page.** An operator with two strikes in an epoch is one missed duty from a two-epoch ban and a 2.4% slash. The node's health endpoint reports a ban once it has happened, but I found nothing in the docs or SDK that exposes a strike count.

## 8. Limits

- Bradbury has only six bans, four of them in its first active epoch when about 11 validators shared all the work.
- The meaning of the type field is inferred from 24 events, and type 4 from three.
- On the retired deployment the strikes and slashes are not reconciled: 702 strike events against 117 slashes worth about 219 strikes at 0.8% each. (Resolved Dec 3 in the [slash-enforcement study](../slash-enforcement/): the 117 slashes cover 223 strikes, and the other 479 are still pending because slashes are applied lazily at priming.) Slashes for the final epoch that were never applied probably explain much of the gap; I haven't checked.
- My other studies count more commits without a reveal than there are type-4 strikes (8 against 3 on Bradbury). Three of those are in epoch 10 and had no strike event by block 807,573; that transaction was appealed.
- On the retired deployment, 22 of the 224 bans show some activity between the ban and its end epoch, all within the ban's own epoch.
- I join bans to strikes by validator, epoch and block, and did not check log order inside a block.
- An event count can't prove that every internal strike emits an event. On Bradbury the event count matches slash sizes exactly, which is the evidence that none are missing there.
- "Activity" in the enforcement table means commits and leader activations; other duties are not counted.
- The changelog notes that node versions before v0.6.0 could earn strikes wrongly for leaders and for validators seated by a rotation. Some strikes here, especially on the retired deployment, may come from those bugs and not from operator idleness.
- The retired deployment ran older code and scripted test traffic.
- This scan finds 56 distinct banned validators on the retired deployment; my stake-economics data file says 52. I haven't reconciled the two counts.
- Validators are identified by address only; nothing here is a judgement of operator quality.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
