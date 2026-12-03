# Idleness bans on chain: 230 bans checked against the three-strike rule

**GenLayer's docs say a validator is banned after three idleness strikes in an epoch, for the current and the following epoch. This study checks every ban event on chain 4221 against that rule: 6 on Bradbury and 224 on the retired third deployment. The rule holds, and the slash amounts show how to count strikes that leave no event.**

Data: [`data/stats.json`](data/stats.json). Events come from the scan used in the [full-history study](../full-history/), head block 807,573. Slash percentages are from my [stake-economics study](../stake-economics/).

---

## TL;DR

1. **Three strikes is the rule on Bradbury, and the slashes prove it.** All six banned validators were slashed 2.4% of self-stake for the epoch of their ban, which is three strikes at the documented 0.8% each.
2. **Strikes are only partly visible in events.** Four of the six bans fired on the validator's second visible incident. The third strike left no event naming the validator; for one of them it is identifiable as an unrevealed vote.
3. **One strike, one slash, no ban.** The four Bradbury validators with exactly one visible incident in an epoch were not banned, and each was slashed exactly 0.8%. This explains four slashes my earlier study listed as having no known cause.
4. **No first ban anywhere was preceded by more than three visible incidents:** 0 to 3 in all 155 validator-epochs with a ban, on both deployments.
5. **The exclusion is enforced.** The four validators banned in Bradbury's epoch 2 had 35 to 52 commits or leader activations before the ban, one between them after it, and none in epoch 3, when the network recorded 3,733. All were back in epoch 4. On the retired deployment, none of 93 bans before epoch 24 shows any activity in the following epoch.
6. **Ban length matches the docs in all 230 events:** the rest of the current epoch plus the whole of the next.

---

## 1. What the docs say

From the slashing page:

- a missed activation, proposal, commit or reveal duty leads to the idle participant being replaced or rotated;
- repeated idleness or failure to reveal adds epoch strikes; a failure to reveal a committed vote records a slash and a strike;
- the ban threshold is a configured default, currently three strikes in an epoch;
- a ban excludes the validator for the current and following epoch;
- the slash is 1% of stake per idleness or non-reveal, drawn 80% from self-stake and 20% from delegated stake, and these values "can differ by deployment".

## 2. Method

- Each `ValidatorBannedIdleness` event, as decoded from the deployed contracts, carries four values: the validator, a transaction id, the epoch the ban starts and the epoch it ends. (The genlayer-js 1.1.8 ABI lists only three, without the transaction id.) Each ban is paired with a `ValidatorQuarantined` event (230 of 230).
- I joined every ban to the consensus events of its transaction and to the same block.
- A **visible incident** is an event that names the validator as the one who failed a duty: `ValidatorReplaced`, `ActivatorReplaced`, or a leader-idle event. I count them per validator per epoch, one per block and transaction.
- A failure to reveal produces no event naming the validator, so it is not a visible incident.
- For Bradbury I cross-check the count against the size of the validator's slash for that epoch: 0.8% of self-stake per strike.

## 3. Bradbury

### The six bans

| Block | Validator | Epoch | Visible incidents that epoch, in order | Ban fired on | Slash for that epoch |
|---|---|---:|---|---|---:|
| 706,494 | …78a75e | 2 | leader idle, validator replaced | 2nd | 2.4% |
| 706,670 | …89d3cf | 2 | leader idle, leader idle, validator replaced | 3rd | 2.4% |
| 706,761 | …afc13a | 2 | validator replaced, validator replaced | 2nd | 2.4% |
| 706,858 | …8ba4e3 | 2 | validator replaced, activator replaced | 2nd | 2.4% |
| 723,137 | …d12821 | 4 | validator replaced ×3 | 3rd | 2.4% |
| 780,743 | …84ad2d | 8 | leader idle, activator replaced | 2nd | 2.4% |

- Every ban fired in the same block as its last incident.
- All six were slashed 2.4% (1,008 GEN on a 42,000 GEN stake for the first five), three times the per-strike rate. So each had three strikes, whether or not all three are visible.
- For …84ad2d the missing strike is identifiable: my stake-economics scan recorded an unrevealed vote by this validator at block 780,631, between its two visible incidents.
- For the other three second-incident bans I have not found the third strike. The docs say an unrevealed vote is a strike, so that is the likeliest source.

### The four validators with one incident

| Block | Validator | Incident | Banned? | Slash for epoch 2 |
|---|---|---|---|---:|
| 706,391 | …ccd6c5 | validator replaced | no | 0.8% |
| 706,563 | …958f78 | validator replaced | no | 0.8% |
| 706,809 | …27e9f1 | activator replaced | no | 0.8% |
| 706,916 | …8a1514 | validator replaced | no | 0.8% |

One incident, one strike, one 0.8% slash (989.52 GEN each). My stake-economics study listed these four slashes as an open question with "no cause found"; these replacements are the cause.

Together these ten validators account for 10 of Bradbury's 12 slashes. The other two are 0.8% slashes in epochs 6 and 7 that the stake-economics study traced to unrevealed votes.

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
- Rewards are a separate matter. The stake-economics study found banned validators still earning nothing in the epoch they return, because rewards follow stake from two epochs earlier.
- The single event after a ban (…78a75e) is probably a duty on a transaction it was already assigned to.
- …d12821 never responded in epoch 4: its three replacements were its only appearances.
- All six slashes were applied two epochs after the offence epoch, as documented.

## 4. The retired deployment

All 56 validators that were ever banned there were banned at least once in its final epoch. First bans per validator per epoch, by the number of visible incidents before them:

| Visible incidents before the first ban | Epochs 2–24 | Epoch 25 (final) |
|---:|---:|---:|
| 0 | 19 | 32 |
| 1 | 21 | 13 |
| 2 | 23 | 5 |
| 3 | 30 | 6 |
| 4 or more | 0 | 0 |
| Validator-epochs | 93 | 56 |

- Three is the ceiling in both columns. That is what a three-strike rule with partly invisible strikes produces.
- In epochs 2–24, among validators not banned in an epoch, 36 had one visible incident, 8 had two and none had three.
- Twelve of the 93 validator-epochs show more than one ban event (up to four), which accounts for the other 16 bans in those epochs. The ban event appears to fire again on each further strike: the stake-economics study found slashes of 3.2% to 4.8% (four to six strikes) on this deployment. I haven't checked whether the later strikes came from duties assigned before the first ban.
- For the 93 bans before epoch 24, no banned validator shows a commit or leader activation in the epoch after its ban (0 of 93), and in 59 the validator was active again in the epoch the ban ended.
- In 22 of the 224 bans the validator shows some activity more than 50 blocks after the ban and before it ended (50 blocks is my cutoff for in-flight duties). All of it falls within the ban's own epoch.

What the ban event coincided with, across all 224:

| Same-block event for the ban's transaction | Bans |
|---|---:|
| Validator replaced (banned validator) | 49 |
| Activator replaced (banned validator) | 45 |
| Leader rotation, banned validator was the leader | 40 |
| Leader rotation, banned validator was not the leader | 19 |
| No replacement or rotation naming the validator | 71 |

For the last two rows the triggering strike is not visible. The docs count a failure to reveal as a strike and no event names the validator for it, so reveal failures are the likeliest explanation. I have not matched these bans to unrevealed commits.

### The final epoch

Epoch 25 ran from block 446,826 to 736,562, about two weeks, and holds 115 of the 224 bans. It spans the second half of the timeout storm in the [full-history study](../full-history/) and the period after it. I show it in its own column because it is far longer than the other epochs, so per-epoch counts are not comparable.

## 5. Questions for the team

1. **Is there an event that names the validator when a non-reveal strike is recorded?** I found none, and it would close the gap between visible incidents and strikes.
2. **Is a repeat ban event in the same epoch intended** (one per strike past the threshold)?
3. **Why does the deployed ban event carry a transaction id that the SDK's ABI omits?**

## 6. Recommendations

1. **Emit a strike event** (validator, epoch, strike number, reason). I found no event or SDK view that exposes a validator's strike count, so an operator can't see how close it is to a ban.
2. **Publish the strike threshold per deployment.**
3. **Update the SDK's `ValidatorBannedIdleness` definition** to the four-value shape the contracts emit.

## 7. Limits

- Bradbury has only six bans, four of them in its first active epoch when about 11 validators shared all the work. Ten validator-epochs carry the Bradbury conclusions, and they are not independent.
- The strike count for a ban is inferred from the slash size. I matched the missing strike to an unrevealed vote for one validator only.
- "Activity" means commits and leader activations; other duties are not in the enforcement table.
- I join bans to incidents by block and transaction id and did not check log order inside a block.
- The changelog notes that node versions before v0.6.0 could give strikes wrongly to leaders and to validators seated by a rotation. Some strikes here, especially on the retired deployment, may come from those bugs and not from operator idleness.
- The retired deployment ran older code and scripted test traffic.
- This scan finds 56 distinct banned validators on the retired deployment; my stake-economics data file says 52. I haven't reconciled the two counts.
- Validators are identified by address only; nothing here is a judgement of operator quality.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
