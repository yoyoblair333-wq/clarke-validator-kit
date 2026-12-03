# Idleness bans on chain: 230 bans checked against the three-strike rule

**GenLayer's docs say a validator is banned after three idleness strikes in an epoch, for the current and the following epoch. This study checks every ban event on chain 4221 against that rule: 6 on Bradbury and 224 on the retired third deployment.**

Data: [`data/stats.json`](data/stats.json). Events come from the scan used in the [full-history study](../full-history/), head block 807,573.

---

## TL;DR

1. **Ban length matches the docs in all 230 cases:** the ban starts in the current epoch and ends two epochs later.
2. **No ban needed more than three visible incidents.** Counting the idleness events the chain shows (validator replaced, activator replaced, leader idle), the first ban a validator received in an epoch came after 0 to 3 of them, never 4 or more, in all 99 cases outside the retired deployment's final epoch.
3. **Many bans came with fewer than three.** On Bradbury, four of the six bans fired on the validator's second visible incident. So either some strikes leave no event, or the threshold on Bradbury isn't three. I can't tell which from events.
4. **On Bradbury the practical line is two.** Every validator with two or more visible incidents in an epoch was banned (6 of 6). The four validators with exactly one were not.
5. **Bans work on Bradbury.** None of the six banned validators committed a vote or was activated as leader again before its ban ended, and all six were later slashed.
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

After the ban:

- none of the six committed a vote or was activated as leader between the ban and the start of the epoch in which it ended;
- five were slashed for the epoch of the ban, with the slash applied two epochs later, which matches the documented two-epoch delay. The sixth was slashed for the epoch before its ban.

Six of Bradbury's 12 slashes so far belong to these validators.

## 4. The retired deployment

Outside its final epoch (109 bans, 93 distinct validator-epochs), the first ban a validator received in an epoch came after this many visible incidents:

| Visible incidents before the first ban | Validator-epochs |
|---:|---:|
| 0 | 19 |
| 1 | 21 |
| 2 | 23 |
| 3 | 30 |
| 4 or more | 0 |

- Three is the most common value and the ceiling, which fits a three-strike rule in which some strikes are not visible.
- Among validators that were not banned in an epoch, 36 had one visible incident, 8 had two and none had three.
- Twelve validator-epochs had more than one ban (up to four). A ban did not stop further ban events for the same validator in the same epoch, probably because it still held duties on transactions it had already been assigned.
- 22 of the 224 banned validators show a commit or leader activation more than 50 blocks after the ban and before it ended. I can't tell whether those were new selections or duties assigned before the ban.

What the ban event coincided with, across all 224:

| Same-block event for the ban's transaction | Bans |
|---|---:|
| Validator replaced (banned validator) | 49 |
| Activator replaced (banned validator) | 45 |
| Leader rotation, banned validator was the leader | 40 |
| Leader rotation, banned validator was not the leader | 19 |
| No replacement or rotation naming the validator | 71 |

The last two rows are bans whose trigger I can't see in events. They are most likely reveal or commit failures recorded when a round closed.

### The final epoch

Epoch 25 ran from block 446,826 to 736,562, about two weeks, and contains 115 of the 224 bans, spread over 56 validators. This is the period of the leader-timeout storm in the [full-history](../full-history/) and [timeout-cost](../timeout-economics/) studies. I have kept it out of the strike counts above because a two-week epoch with scripted failing traffic is not comparable.

## 5. Questions for the team

1. **Is the Bradbury strike threshold three?** Four of six bans fired on the second visible incident. If reveal failures count as strikes without emitting an event naming the validator, that would explain it, and an event would help operators see their own strike count.
2. **Should a banned validator be able to collect further bans in the same epoch?** It happened in 12 validator-epochs on the retired deployment.
3. **What do the 71 bans with no visible trigger correspond to?**

## 6. Recommendations

1. **Emit a strike event** (validator, epoch, strike number, reason). Today a validator can't see from the chain how close it is to a ban.
2. **Publish the strike threshold per deployment,** since the docs say it can differ.
3. **Show the ban's triggering duty in the ban event.**

## 7. Limits

- Bradbury has only six bans, four of them in its first active epoch. The "two is the line" observation rests on ten validator-epochs.
- Strikes themselves are not visible, only some of the events that cause them. Every count here is a lower bound on strikes.
- The retired deployment ran older code and scripted test traffic.
- "Leader idle" is one incident per block even when two events record it.
- I identify validators by address only; no operator is named because nothing here is about operator quality.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
