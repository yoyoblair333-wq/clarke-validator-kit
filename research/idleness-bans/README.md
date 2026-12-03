# Idleness bans on chain: 230 bans checked against the three-strike rule

**GenLayer's docs say a validator is banned after three idleness strikes in an epoch, for the current and the following epoch. This study checks every ban event on chain 4221 against that rule: 6 on Bradbury and 224 on the retired third deployment.**

Data: [`data/stats.json`](data/stats.json). Events come from the scan used in the [full-history study](../full-history/), head block 807,573.

---

## TL;DR

1. **Ban length matches the docs in all 230 cases.** Each ban event gives a start epoch equal to the current epoch and an end epoch two later, and the vote record shows what that means: the validator is out for the rest of the current epoch and all of the next, and is back in the end epoch.
2. **No first ban was preceded by more than three visible incidents.** Counting the idleness events the chain shows (validator replaced, activator replaced, leader idle), the first ban a validator received in an epoch came after 0 to 3 of them, never 4 or more, in all 99 cases outside the retired deployment's final epoch.
3. **Many bans came after fewer than three.** On Bradbury, four of the six bans fired on the validator's second visible incident. Visible incidents are not the same as strikes, so this has several possible explanations (section 5), and events alone can't choose between them.
4. **On Bradbury so far, two visible incidents in an epoch has always meant a ban** (6 of 6), and one has not (0 of 4). That is ten validator-epochs, so it is an observation, not a rule.
5. **The exclusion is enforced.** The four validators banned in Bradbury's epoch 2 had 35 to 52 commits or leader activations in that epoch before the ban, one between them after it, and none in epoch 3, when the network recorded 3,733. All four were back in epoch 4. On the retired deployment, none of 93 bans before epoch 24 shows any activity in the epoch after the ban.
6. **The retired deployment's final epoch is a separate story:** 115 bans across 56 validators in one two-week epoch, during the timeout storm described in my earlier reports.

---

## 1. What the docs say

From the slashing page:

- a missed activation, proposal, commit or reveal duty leads to the idle participant being replaced or rotated;
- repeated idleness adds epoch strikes; the current default is three strikes in an epoch;
- a ban excludes the validator for the current and following epoch;
- the values are upgradeable and "can differ by deployment".

## 2. Method

- Each `ValidatorBannedIdleness` event carries the validator, a transaction id, the epoch the ban starts and the epoch it ends. Each one is paired with a `ValidatorQuarantined` event (230 of 230).
- I joined every ban to the consensus events of its transaction and to the same block.
- A **visible incident** is an event that names the validator as the one who failed a duty: `ValidatorReplaced`, `ActivatorReplaced`, or a leader-idle event. I count them per validator per epoch.
- Failing to reveal after committing produces no event naming the validator, so it is not in this count. That is the main gap in the method.

## 3. Bradbury: all six bans

| Block | Validator | Epoch | Visible incidents that epoch, in order | Ban fired on |
|---|---|---:|---|---|
| 706,494 | …78a75e | 2 | leader idle, validator replaced | 2nd |
| 706,670 | …89d3cf | 2 | leader idle, leader idle, validator replaced | 3rd |
| 706,761 | …afc13a | 2 | validator replaced, validator replaced | 2nd |
| 706,858 | …8ba4e3 | 2 | validator replaced, activator replaced | 2nd |
| 723,137 | …d12821 | 4 | validator replaced ×3 | 3rd |
| 780,743 | …84ad2d | 8 | leader idle, activator replaced | 2nd |

- Every ban fired in the same block as the incident that triggered it.
- Each incident was in a different transaction.
- Four other validators had exactly one visible incident in an epoch (blocks 706,391, 706,563, 706,809 and 706,916) and were not banned.
- No validator had two visible incidents in an epoch without a ban.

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

- A ban recorded as "epoch 2 until epoch 4" therefore covers the rest of epoch 2 and all of epoch 3. The validator is selectable again from epoch 4. This is the docs' "current and following epoch".
- The single event after a ban (…78a75e) is probably a duty on a transaction it was already assigned to.
- …d12821 never responded in epoch 4 at all: its three replacements were its only appearances.

### Slashes

Each of the six was later slashed. For five, the slash is recorded for the epoch of the ban and applied two epochs later, which matches the documented two-epoch delay. The sixth was slashed for the epoch before its ban. Bradbury has 12 slashes so far; the other six belong to validators that were not banned, and I haven't linked those to specific incidents. I am not claiming the ban caused the slash: both follow from the same idleness.

## 4. The retired deployment

Outside its final epoch (109 bans, 93 distinct validator-epochs), the first ban a validator received in an epoch came after this many visible incidents:

| Visible incidents before the first ban | Validator-epochs |
|---:|---:|
| 0 | 19 |
| 1 | 21 |
| 2 | 23 |
| 3 | 30 |
| 4 or more | 0 |

- Three is the most common value and the ceiling. That is what a three-strike rule with some invisible strikes would produce, but it does not prove one.
- Among validators that were not banned in an epoch, 36 had one visible incident, 8 had two and none had three.
- Twelve of these 93 validator-epochs had more than one ban event (up to four), which accounts for the other 16 bans. I don't know whether those are new strike sequences, late consequences of duties assigned before the first ban, or repeat events.
- For the 93 bans before epoch 24, no banned validator shows a commit or leader activation in the epoch after its ban (0 of 93), and 59 of the 93 were active again in the epoch the ban ended.
- Across all 224, 22 show some activity more than 50 blocks after the ban and before it ended, all within the ban's own epoch. I can't tell whether those were duties assigned before the ban.

What the ban event coincided with, across all 224:

| Same-block event for the ban's transaction | Bans |
|---|---:|
| Validator replaced (banned validator) | 49 |
| Activator replaced (banned validator) | 45 |
| Leader rotation, banned validator was the leader | 40 |
| Leader rotation, banned validator was not the leader | 19 |
| No replacement or rotation naming the validator | 71 |

The last two rows are bans whose trigger I can't see in events. The SDK's staking ABI lists both `idlenessBan` and `idlenessBanBatch` functions, so some bans may be applied in batches away from the triggering incident; reveal or commit failures recorded when a round closes are another candidate. I haven't confirmed either.

### The final epoch

Epoch 25 ran from block 446,826 to 736,562, about two weeks, and contains 115 of the 224 bans, spread over 56 validators. This is the period of the leader-timeout storm in the [full-history](../full-history/) and [timeout-cost](../timeout-economics/) studies. I have kept it out of the strike counts above because a two-week epoch with scripted failing traffic is not comparable.

## 5. Questions for the team

1. **How do strikes map to events on Bradbury?** Four of six bans fired on the second visible incident. Possible explanations: a strike with no event naming the validator (a missed reveal, for example); one failure counting as more than one strike; strikes carried over from an earlier epoch; a ban condition other than the strike counter; or a threshold below three on this deployment. A strike event would settle it and would let operators see their own count.
2. **Should a banned validator be able to collect further bans in the same epoch?** It happened in 12 validator-epochs on the retired deployment.
3. **What do the 71 bans with no visible trigger correspond to?**

## 6. Recommendations

1. **Emit a strike event** (validator, epoch, strike number, reason). Today a validator can't see from the chain how close it is to a ban.
2. **Publish the strike threshold per deployment,** since the docs say it can differ.
3. **Show the ban's triggering duty in the ban event.**

## 7. Limits

- Bradbury has only six bans, four of them in its first active epoch, when about 11 validators were sharing all the work. The "two visible incidents" observation rests on ten validator-epochs that are not independent.
- "Activity" means commits and leader activations. Other duties (activator, for example) are not counted in the enforcement table.
- I join bans to incidents by block and transaction id. I did not check log order inside a block.
- Strikes themselves are not visible, only some of the events that cause them. Every count here is a lower bound on strikes.
- The retired deployment ran older code and scripted test traffic.
- "Leader idle" is one incident per block even when two events record it.
- I identify validators by address only; no operator is named because nothing here is about operator quality.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
