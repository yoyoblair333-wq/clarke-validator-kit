# Three strikes, tested on four deployments: 441 of 441 first bans fall on the third strike

**My idleness-ban study checked GenLayer's three-strike rule on Bradbury and one retired deployment and was left with three unexplained exceptions. The chain census then turned up two more deployments with most of the chain's bans. This study runs the check on all four and resolves the exceptions: the rule holds in every case once strikes are counted by the epoch they land in.**

Data: [`data/stats.json`](data/stats.json). Builds on the [idleness-bans study](../idleness-bans/) and the [chain census](../chain-census/).

---

## TL;DR

1. **Every first ban came on exactly the third strike of the epoch:** 441 of 441 validator-epochs across four deployments, 912 ban events and 2,123 strike events.
2. **No validator reached three strikes in an epoch without a ban:** the 201 validator-epochs with strikes and no ban all have one or two.
3. **Every ban event shares its block with a strike** (912 of 912).
4. **The strike event's epoch field is not the epoch the strike counts toward.** In 80 of 2,123 strikes the field is one epoch behind the epoch in which the strike was recorded. The ban counter follows the epoch in which the strike is recorded. Counting by the field is what produced the three "exceptions" in my earlier study, and it produces 39 false exceptions on a deployment with short epochs.
5. **On the three newer deployments, every strike from the third onward emits a ban event** (bans = strikes − 2 in 292 of 292 validator-epochs). On the older retired deployment that held in 111 of 149.
6. **A ban does not stop the strikes.** Banned validators went on collecting strikes in the same epoch, up to 12 in one case. If each strike is a 1% slash, as it is on Bradbury, a validator can lose far more than the 2.4% I described earlier.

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

## 3. Why my earlier study saw exceptions

The strike event carries an epoch number. I had assumed it was the epoch the strike counts toward. It is one epoch behind the recording epoch in 80 strikes:

| Deployment | Strikes | Epoch field one behind |
|---|---:|---:|
| Bradbury | 24 | 0 |
| Retired third deployment | 702 | 9 |
| `0x46c7eab0…` | 1,193 | 71 |
| `0xb1b7981c…` | 204 | 0 |

The likeliest reading is that the field is the epoch of the transaction, and a strike for a transaction that started just before an epoch boundary is recorded just after it. The ban's own start epoch always equals the epoch current at its block (912 of 912), so the counter follows the recording epoch.

Counting by the field instead:

- on the retired deployment, 2 first bans appear to come on a second strike and one validator appears to have three strikes with no ban, which is what my earlier study reported;
- on `0x46c7eab0…`, with 75-minute epochs, 39 of 259 first bans appear to come on the wrong strike.

Counting by the recording epoch, every one of them is a third strike.

## 4. After the ban

| Deployment | Validator-epochs with a ban | Bans = strikes − 2 | Most strikes in one validator-epoch |
|---|---:|---:|---:|
| Bradbury | 6 | 6 | 3 |
| Retired third deployment | 149 | 111 | 8 |
| `0x46c7eab0…` | 250 | 250 | 12 |
| `0xb1b7981c…` | 36 | 36 | 10 |

- On the three newer deployments a ban event is emitted on the third strike and on every strike after it. The retired deployment, which ran older code, did not always emit one.
- A banned validator can keep being struck in the same epoch: 471 of the 912 bans are repeats. My idleness study found banned Bradbury validators absent from new work, so these later strikes are probably for duties assigned before the ban. I have not confirmed that for the unlisted deployments.
- Every strike event carries a 1% percentage. On Bradbury each strike became a slash of 0.8% of self-stake. If the same holds elsewhere, a validator with 12 strikes in an epoch was slashed about 9.6% of self-stake for it. I have not checked slash amounts on the unlisted deployments.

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

On Bradbury, types 1 to 4 line up with a missed activation, an idle leader, a validator replaced before committing and a commit with no reveal. Type 13 appears on three deployments, including the newest, and never on Bradbury. I don't know what it is.

## 6. Why this matters

- **For operators:** the rule is exact. Two strikes in an epoch is safe from a ban; the third is not. Strikes are counted in the epoch they are recorded, so a missed duty on a transaction that straddles an epoch boundary counts toward the new epoch.
- **For anyone building a strike counter:** use the block's epoch, not the event's epoch field. With the field, a monitor would be wrong about 4% of the time and much more often on short epochs.
- **For the team:** a ban is not the end of the penalty within an epoch. Whether repeat strikes after a ban are intended is worth stating in the docs.

## 7. Recommendations

1. **Document what the epoch field of `SlashedFromIdleness` means,** and that the strike counter uses the recording epoch.
2. **Document what happens to duties already assigned when a validator is banned,** and whether strikes on them are intended.
3. **Document strike type 13.**

## 8. Limits

- Slashing and staking contracts are paired by overlapping blocks. Every ban sharing a block with a strike from the paired contract (912 of 912) supports the pairing, but I did not read the registries.
- Two early deployments with bans (79 and 25) are not covered: I found no strike events for them, and they predate the block where my strike scan starts.
- "Current epoch" is derived from `EpochAdvance` events. A strike in the same block as an epoch advance is assigned to the new epoch; I did not check log order inside blocks.
- The reading of the epoch field as the transaction's epoch is an inference from the one-epoch lag.
- I did not check slash amounts outside Bradbury, so the cost of repeat strikes elsewhere is an extrapolation.
- The unlisted deployments are probably staging or test networks, where idleness may be induced on purpose.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
