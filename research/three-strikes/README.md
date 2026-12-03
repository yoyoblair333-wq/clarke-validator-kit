# Three strikes, tested on four deployments: 441 of 441 first bans fall on the third strike

**My idleness-ban study checked GenLayer's three-strike rule on Bradbury and one retired deployment and was left with three unexplained exceptions. The chain census then turned up two more deployments with most of the chain's bans. This study runs the check on all four. Counting strikes by the epoch they are recorded in, all 441 first bans on the four deployments fall on the third strike, and the earlier exceptions disappear. Only 6 of the 441 are on Bradbury; the rest are on a retired deployment and two unlisted ones that are probably test networks.**

Data: [`data/stats.json`](data/stats.json). Builds on the [idleness-bans study](../idleness-bans/) and the [chain census](../chain-census/).

---

## TL;DR

1. **Every first ban came on exactly the third strike of the epoch:** 441 of 441 validator-epochs across four deployments, 912 ban events and 2,123 strike events.
2. **No validator reached three strikes in an epoch without a ban:** the 201 validator-epochs with strikes and no ban all have one or two.
3. **Every ban event shares its block with a strike** (912 of 912).
4. **These results depend on which epoch a strike is assigned to.** The strike event carries an epoch field, and in 80 of 2,123 strikes it is one epoch behind the epoch in which the strike was recorded. Counting by the recording epoch gives 441 of 441. Counting by the field gives 409 of 450, with 41 misfit first bans and 7 unbanned validator-epochs with three or more strikes, all on two deployments. I chose the recording epoch after seeing those misfits on one deployment; it then also removed the three on a second, which I had not used to choose it.
5. **On the three newer deployments, every strike from the third onward emits a ban event** (bans = strikes − 2 in 292 of 292 validator-epochs). On the older retired deployment that held in 111 of 149.
6. **On three deployments (not Bradbury), banned validators kept collecting strikes in the same epoch,** up to 12 in one case. On the retired deployment, slashes of 3.2% to 4.8% of self-stake show that strikes after the third were charged too.
7. **The strike's type field matches the documented transaction-status codes,** which suggests it records the phase in which the duty was missed.

---

## 1. Method

- **Deployments.** Bradbury, the retired third deployment, and the two large unlisted ones from the census (`0x46c7eab0…`, November 9 to 25, and `0xb1b7981c…`, November 26 onward). Both unlisted ones share Bradbury's owner address.
- **Strikes.** `SlashedFromIdleness` events from each deployment's slashing contract.
- **Bans.** `ValidatorBannedIdleness` events from its staking contract.
- **Epochs.** The staking contract's `EpochAdvance` events. The current epoch of a strike or ban is the latest advance at or before its block.
- **Test.** For the first ban a validator receives in an epoch, count that validator's strikes recorded in the same epoch up to the ban's block.

## 2. Results

| Deployment | Epochs | Strikes | Bans | Validator-epochs with a ban | First ban on the third strike | Validator-epochs with strikes, no ban (1 strike / 2 strikes) |
|---|---:|---:|---:|---:|---:|---:|
| Bradbury | 10 | 24 | 6 | 6 | 6 | 6 / 0 |
| Retired third deployment | 27 | 702 | 224 | 149 | 149 | 69 / 18 |
| `0x46c7eab0…` | 308 | 1,193 | 567 | 250 | 250 | 66 / 30 |
| `0xb1b7981c…` | 157 | 204 | 115 | 36 | 36 | 7 / 5 |
| **All** | | **2,123** | **912** | **441** | **441** | **148 / 53** |

No first ban came on a second or a fourth strike, and no validator-epoch without a ban has three.

## 3. Which epoch does a strike count toward?

The strike event carries an epoch number. My earlier study assumed that was the epoch the strike counts toward. It is one epoch behind the recording epoch in 80 strikes:

| Deployment | Strikes | Epoch field one behind |
|---|---:|---:|
| Bradbury | 24 | 0 |
| Retired third deployment | 702 | 9 |
| `0x46c7eab0…` | 1,193 | 71 |
| `0xb1b7981c…` | 204 | 0 |

In the other 2,043 strikes the field equals the recording epoch; it is never ahead and never two behind. One reading is that the field is the transaction's epoch; another is a stale epoch value in the slashing contract. I did not check whether the 80 cluster just after an epoch boundary, and I don't know why two deployments show no lag at all (one of them also has short epochs).

The two rules side by side:

| | By recording epoch | By the event's epoch field |
|---|---:|---:|
| Retired: first bans on the third strike | 149 of 149 | 147 of 149 |
| Retired: unbanned validator-epochs with 3+ strikes | 0 | 1 |
| `0x46c7eab0…`: first bans on the third strike | 250 of 250 | 220 of 259 |
| `0x46c7eab0…`: unbanned validator-epochs with 3+ strikes | 0 | 6 |
| Bradbury and `0xb1b7981c…` | 42 of 42 | 42 of 42 |

(The number of validator-epochs differs between the columns on `0x46c7eab0…` because moving a strike to another epoch changes which groups exist.)

**How I arrived at the rule, and what supports it.** I first counted by the field, saw the misfits on `0x46c7eab0…`, and tried the recording epoch there. That is a rule chosen after seeing the data. Two things support it beyond the fit on that deployment:

- I then applied it unchanged to the retired deployment, where it removed all three exceptions my earlier study had reported.
- A ban's own start epoch equals the epoch current at its block in all 912 bans, including bans triggered by a strike whose field says the previous epoch. That definition comes from `EpochAdvance` and the ban event, not from how strikes are counted.

Bradbury and `0xb1b7981c…` have no lagging strikes, so they can't tell the two rules apart. Reading the contract's counter would settle it; I can't do that from events.

## 4. After the ban

| Deployment | Validator-epochs with a ban | Bans = strikes − 2 | Most strikes in one validator-epoch |
|---|---:|---:|---:|
| Bradbury | 6 | 6 | 3 |
| Retired third deployment | 149 | 111 | 8 |
| `0x46c7eab0…` | 250 | 250 | 12 |
| `0xb1b7981c…` | 36 | 36 | 10 |

- On the three newer deployments a ban event is emitted on the third strike and on every strike after it. On the retired deployment that held in 111 of 149 validator-epochs (106 in my earlier study, which counted by the epoch field). I have not identified why; older code is one candidate.
- A banned validator can keep being struck in the same epoch: 471 of the 912 ban events are repeats. Bradbury has no strike after a ban. Elsewhere these may be duties assigned before the ban, or the ban may not have removed the validator from selection there; I can't tell from events. The docs say a ban prevents new selection and are silent on duties already assigned.
- Every strike event carries a percentage of 100 basis points. On Bradbury each strike became a slash of 0.8% of self-stake (the documented 1%, of which 80% comes from self-stake). On the retired deployment my stake-economics study found 8 slashes of 3.2% to 4.8% of self-stake, so strikes four to six were charged at 0.8% each; 4.8% is the largest slash I have seen. At that rate 12 strikes would cost 9.6%, but I have not checked amounts on the unlisted deployments, and `0x46c7eab0…` logged only 192 slashes for 346 validator-epochs with strikes.
- The docs' 10% per-epoch cap is stated for deterministic-violation slashes. Whether any cap applies to idleness slashes is not documented.

## 5. Strike types

| Type | Bradbury | Retired | `0x46c7eab0…` | `0xb1b7981c…` |
|---:|---:|---:|---:|---:|
| 1 | 6 | 159 | 189 | 8 |
| 2 | 4 | 232 | 140 | 43 |
| 3 | 11 | 268 | 698 | 124 |
| 4 | 3 | 4 | 149 | 23 |
| 9 | | 3 | | |
| 10 | | 2 | | |
| 13 | | 34 | 17 | 6 |

The seven values are exactly the documented transaction-status codes in which someone owes a duty: 1 Pending, 2 Proposing, 3 Committing, 4 Revealing, 9 AppealRevealing, 10 AppealCommitting and 13 LeaderRevealing. No status without a duty appears. That reproduces the mapping I inferred on Bradbury for 1 to 4 (missed activation, idle leader, no commit, no reveal) and suggests the field is the transaction's status when the duty was missed. On that reading 13 is a leader that did not reveal and 9 and 10 are missed appeal reveals and commits. The docs give the status codes, not this use of them, so it is an inference. Credit to the independent reviewer of this report for spotting the match.

## 6. Why this matters

- **For operators:** at the current threshold, no validator in this data was banned on fewer than three strikes in an epoch and none escaped a ban on the third. Two strikes still cost 1.6% of self-stake. A strike recorded after an epoch boundary appears to count toward the new epoch (seen on two deployments, not on Bradbury).
- **For anyone building a strike counter:** use the block's epoch, not the event's epoch field. The field disagrees with the block's epoch for 3.8% of strikes overall (0% on Bradbury and `0xb1b7981c…`, 1.3% on the retired deployment, 6.0% on `0x46c7eab0…`), and on `0x46c7eab0…` that misjudges 15% of first bans.
- **For the team:** a ban is not the end of the penalty within an epoch. Whether repeat strikes after a ban are intended is worth stating in the docs.

## 7. Recommendations

1. **Document what the epoch field of `SlashedFromIdleness` means,** and that the strike counter uses the recording epoch.
2. **Document what happens to duties already assigned when a validator is banned,** and whether strikes on them are intended.
3. **Confirm that the type field is the transaction status,** and add it to the event's documentation.

## 8. Limits

- Slashing and staking contracts are paired by overlapping blocks. Every ban sharing a block with a strike from the paired contract (912 of 912) supports the pairing, but I did not read the registries.
- Two early deployments with bans (79 and 25) are untested: my strike scan starts at block 48,000, after both ended, and they may also use an older form of the event.
- A fifth contract emitted 10 strikes to 10 validators with no bans, which is consistent with the rule; I did not analyse it.
- The recording-epoch finding rests on the retired deployment and `0x46c7eab0…` only.
- "Current epoch" is derived from `EpochAdvance` events. A strike in the same block as an epoch advance is assigned to the new epoch; I did not check log order inside blocks.
- The reading of the epoch field as the transaction's epoch is an inference from the one-epoch lag.
- The recording-epoch rule was chosen after seeing misfits, as section 3 explains. The 441 of 441 is agreement within this data, not a prediction tested on new events.
- I did not check slash amounts on the two unlisted deployments, so the cost of repeat strikes there is an extrapolation.
- The unlisted deployments are probably staging or test networks, where idleness may be induced on purpose.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
