# 39 staking events missing from the SDK's staking ABI: a catalogue with evidence

> **Scope note, Dec 3:** this report covers the deployments I knew about when I wrote it. A later scan found 17 staking contracts on chain 4221, not three. See the [chain census](../chain-census/).

**The three staking contracts on chain 4221 emit 39 kinds of event that are not in the genlayer-js staking ABI (checked against versions 1.1.8 and 2.2.0): 3,679 logs in total. Five of them are standard OpenZeppelin events that the SDK does carry in its consensus-contract ABIs. This report lists every one, says what the data shows it to be, and marks how sure I am. Nine match public signatures. For seven more the numbers show what the event measures, with varying certainty. The rest are listed with their shape and counts so the team can label them.**

Data: [`data/catalogue.json`](data/catalogue.json) (full topic hashes, counts and every check below). Logs come from the scan used in the [full-history study](../full-history/), head block 807,573. Names for the nine known signatures come from the public OpenChain signature database.

---

## TL;DR

1. **The staking contract appears to be a facet-based upgradeable proxy.** Each deployment registered 254 to 261 function selectors across 7 facet contracts at setup, using the public `FacetSet(bytes4,address)` event. The interface grew from 254 selectors (retired deployment) to 260 (Bradbury) to 261 (Clarke).
2. **One event shows the per-epoch inflation pot and its 90/10 split.** Bucket 1 is about 99,840 GEN every epoch and bucket 0 starts at exactly nine times that. This fits the documented inflation split: 10% to developers, and 90% to validators (75% stake pools plus 15% validator owners). Bucket 1 falls about 2 GEN per epoch, so the whole pot falls about 21.
3. **Each slash comes with extra events carrying small codes** (almost always 1 and 16, combined as 17). What the codes mean is unknown: they could be reasons, or the two stake pools a slash is drawn from. One of the events also carries 1% of the slash amount (123 of 129), which matches the documented reward for whoever calls the function that enforces a slash.
4. **An event at join records an epoch number:** 2 for joins in epoch 0, the next epoch for all later joins. The docs say a validator is staged in the next epoch and active the one after, so this may be the staging epoch.
5. **One per-epoch event records a validator count** that tracks cumulative joins one epoch later (11, 38, 46, 47, 48 on Bradbury). It runs an epoch ahead of the number of validators earning rewards, so it may count staged validators and not the active set.
6. **One event tracks an amount tied to fee rewards:** 10/85 of a validator's fee rewards on the retired deployment and 15/85 on Bradbury.
7. **22 events remain unlabelled,** most of them setup events or one-offs on the retired deployment.

---

## 1. Method

- For each of the three staking contracts I grouped every log by its first topic and removed the events genlayer-js already describes.
- I checked the 39 hashes against every event in genlayer-js 2.2.0 (a scripted pass over the published bundle) and an independent reviewer checked the 1.1.8 source. Neither staking ABI has them.
- I looked the 39 hashes up in a public signature database. Nine matched.
- For the others I compared their values with the documented events in the same block (`ValidatorPrime`, `ValidatorSlash`, `EpochAdvance`, `ValidatorJoin`) and with the docs' percentages.
- "Confidence" in the table means: **signature match** (the hash is the hash of that name), **high** (an exact identity holds on all three deployments), **medium** (a numeric pattern holds in nearly all cases but the purpose is my reading), **unknown** (shape and counts only).

## 2. What the numbers show

### Facets

| Deployment | `FacetSet` events | Sum of the batch event's values | Distinct facet addresses |
|---|---:|---:|---:|
| Retired | 254 | 254 | 7 |
| Bradbury | 260 | 260 | 7 |
| Clarke | 261 | 261 | 7 |

The unnamed event `0x8e1aeb4e` fires 7 times per deployment and its values add up exactly to the `FacetSet` count, so it is a per-facet batch record.

### Epoch pot (`0xe58f9f71`)

Bradbury, in GEN:

| Block (epoch start) | Bucket 0 | Bucket 1 | Bucket 0 ÷ bucket 1 |
|---|---:|---:|---:|
| 705,571 | 898,630 | 99,847 | 9.00 |
| 714,238 | 898,611 | 99,845 | 9.00 |
| 722,660 | 326,760 | 99,843 | 3.27 |
| 731,994 | 334,664 | 99,841 | 3.35 |
| 741,010 | 19,862 | 99,839 | 0.20 |
| 754,166 | 16,417 | 99,837 | 0.16 |
| 776,528 | 13,900 | 99,835 | 0.14 |
| 794,664 | 823 | 99,833 | 0.01 |
| 804,836 | 15,714 | 99,830 | 0.16 |

- Bucket 1 is a steady 10% of a pot of about 998,400 GEN. The docs give developers 10% of inflation.
- Bucket 0 equals the full 90% when no validator is paid. Otherwise it is close to the share of validators not earning: in epochs 3 and 4 it is 4/11 of the 90%, when seven of 11 validators were paid ([stake-economics study](../stake-economics/)).
- Adding an epoch's `ValidatorPrime` rewards to the bucket 0 value at the next epoch start gives nine times the bucket 1 value in that same event to within 1% in all seven epochs I could check (3 to 9), and to within 0.001% in three of them.
- Bradbury has 20 of these events: the nine pairs above and two more with amount 0 mid-epoch (blocks 754,782 and 794,792).
- My reading is that bucket 0 is mostly the part of the validators' 90% that was not paid out. It is not exact: in epoch 8 validators received the full 90% (898,497 GEN) and bucket 0 still showed 823 GEN. I don't know where bucket 0 goes.

### Slash detail (`0x9fc1c62f`, `0xc37acea6`)

- Every `ValidatorSlash` comes with one `0xc37acea6` and at least two `0x9fc1c62f`: exactly two on Bradbury (12 slashes, 24 events) and usually two on the retired deployment (117 slashes, 238 events; nine validator-blocks carry three to five).
- The second value of `0xc37acea6` equals the bitwise OR of the two `0x9fc1c62f` codes in 122 of 129 slashes. It is 17 (1 and 16) in 111 of them; the retired deployment also shows 18, 23, 24, 28, 33, 34, 37 and 43.
- Its first value is 1% of the `ValidatorSlash` amount in 123 of 129. That matches the documented 1% incentive paid to whoever calls `validatorPrime()` to enforce a slash, so this is probably the caller-reward event.
- What the codes mean is unknown. Since 111 of 129 slashes carry the same pair, they don't distinguish one slash from another. They could be reasons (the docs name idleness and failing to reveal) or the two pools a slash is drawn from (80% self-stake, 20% delegated).
- The older SDK source also defines a separate `SlashedFromIdleness` event; it is not one of these. *Update, Dec 3:* that event is emitted by a separate slashing contract, once per strike, with a fifth field for the kind of missed duty. See the [idleness-bans study](../idleness-bans/).

### Epoch recorded at join (`0x068faee6`)

| Joined during Bradbury epoch | Value recorded | Validators |
|---|---:|---:|
| 0 | 2 | 11 |
| 3 | 4 | 27 |
| 4 | 5 | 8 |
| 5 | 6 | 1 |
| 7 | 8 | 1 |
| 8 | 9 | 1 |

On Bradbury all 49 joins have the event. On Clarke 33 of 49 joins do, and all 33 record 2 (Clarke is still in epoch 0); I can't explain the 16 without it. The event does not exist on the retired deployment.

The staking guide says a join in epoch N is staged in N+1 and active in N+2. After epoch 0 this event shows N+1, and my stake-economics study found the validators who joined in epoch 3 first earned in epoch 5. So the value is probably the staging epoch, not the first active one.

### Per-epoch validator count (`0xf9914349`)

Once per epoch, beside `EpochAdvance`: the epoch number, a 32-byte value I can't interpret, and a count. On Bradbury the counts are 0, 0, 11, 11, 38, 46, 47, 46, 47, 48, 48 for epochs 0 to 10. The count follows cumulative joins one epoch later (11, then +27 = 38, +8 = 46, +1 = 47) and equals the 48 the portal lists today. It runs one epoch ahead of the number of validators earning rewards, so it may count registered or staged validators.

### Fee-linked amount (`0x177a4579`)

- Retired deployment: the amount is 10/85 of the validator's fee rewards in the same `ValidatorPrime` in 445 of 446 events.
- Bradbury: 15/85 in all 7.
- 10/85 and 15/85 are the developer share, and the developer plus DAO share, relative to the validators' 85% in the documented fee split (see my [fee-split audit](../fee-split/)). That suggests the event records a non-validator part of fees per validator and epoch. The ratio changed from 10/85 to 15/85 between deployments; whether a DAO share was added or the event only began to include it, I can't tell. Bradbury has seven such events, so this is thin.

## 3. The full catalogue

Counts are Clarke / Bradbury / retired deployment. "Indexed" excludes the event hash itself.

| Topic0 | Indexed | Data words | Clarke | Bradbury | Retired | What the data shows | Confidence |
|---|---:|---:|---:|---:|---:|---|---|
| `0xbc7cd75a` | 1 | 0 | 1 | 1 | 3 | Upgraded(address) | signature match |
| `0x8be0079c` | 2 | 0 | 2 | 2 | 3 | OwnershipTransferred(address,address) | signature match |
| `0x38d16b8c` | 2 | 0 | 1 | 1 | 2 | OwnershipTransferStarted(address,address) | signature match |
| `0x2f878811` | 3 | 0 | 5 | 4 | 6 | RoleGranted(bytes32,address,address) | signature match |
| `0xf6391f5c` | 3 | 0 | 1 | 1 | 2 | RoleRevoked(bytes32,address,address) | signature match |
| `0xc7f505b2` | 0 | 1 | 1 | 1 | 1 | Initialized(uint64) | signature match |
| `0x7e644d79` | 0 | 2 | 1 | 1 | 1 | AdminChanged(address,address) | signature match |
| `0xa730c19c` | 1 | 1 | 261 | 260 | 254 | FacetSet(bytes4,address): one per function selector, 7 distinct facet addresses per deployment | signature match |
| `0xe4bdef48` | 0 | 1 | 0 | 1 | 0 | IncentivePercentageSet(uint256), value 0 | signature match |
| `0x8e1aeb4e` | 0 | 1 | 7 | 7 | 7 | Facet batch: its value sums exactly to the FacetSet count on each deployment (261, 260, 254) | high |
| `0x068faee6` | 1 | 1 | 33 | 49 | 0 | Emitted at validator join: (validator; epoch number). Bradbury: joins in epoch 0 give 2; joins in epochs 3,4,5,7,8 give the next epoch (4,5,6,8,9). Probably the staging epoch (docs: staged in N+1, active in N+2) | medium |
| `0xf9914349` | 2 | 1 | 0 | 11 | 28 | Once per epoch at EpochAdvance: (epoch, 32-byte value; count). Bradbury counts 0,0,11,11,38,46,47,46,47,48,48, tracking cumulative joins one epoch later | medium |
| `0xe58f9f71` | 0 | 2 | 0 | 20 | 143 | Epoch pot: (amount, bucket). Bucket 1 is ~99,84x GEN every epoch, falling ~2 GEN per epoch. Bucket 0 starts at exactly 9x bucket 1 and shrinks as validators are paid; bucket 0 plus that epoch's ValidatorPrime rewards is within 1% of 9x bucket 1 in all seven Bradbury epochs checked (3 to 9), and within 0.001% in three | medium |
| `0x5f768440` | 1 | 2 | 0 | 381 | 1169 | Fires with ValidatorPrime (1,547 of 1,550): (validator; code, flag). Code is mostly 1-4 or 18; flag is 1 except three events (64,0) on the retired deployment | unknown |
| `0x177a4579` | 2 | 1 | 0 | 7 | 446 | (validator, epoch; amount). Amount is 10/85 of that ValidatorPrime's fee rewards on the retired deployment (445 of 446) and 15/85 on Bradbury (7 of 7) | medium on the ratio, unknown on the purpose |
| `0x9fc1c62f` | 3 | 1 | 0 | 24 | 238 | Two per slash: (validator, epoch, 32-byte id; code). Codes are almost always 1 and 16 | medium |
| `0xc37acea6` | 2 | 2 | 0 | 12 | 117 | One per slash: (validator, epoch; amount, code). Code equals the bitwise OR of the 0x9fc1c62f codes for that slash in 122 of 129 (17 = 1|16 in 111). Amount is exactly 1% of the ValidatorSlash total in 123 of 129 | medium |
| `0x06c1e645` | 1 | 2 | 0 | 2 | 86 | (validator; epoch, value). Values are round numbers (200, 300, 600, ... up to 29,700). Fires beside ValidatorPrime mid-epoch | unknown |
| `0xdb0ff06b` | 2 | 2 | 0 | 1 | 0 | Once on Bradbury (block 741,160, epoch 6) with a slash: (validator, 0; 7, 1) | unknown |
| `0xe7d2d734` | 2 | 7 | 2 | 1 | 2 | Setup: 7 values including 42,000 GEN (the validator minimum stake) and a second stake figure (42,000 GEN on Bradbury, 0.01 GEN on the retired deployment) | medium that it is a config event |
| `0x147672ab` | 1 | 4 | 2 | 1 | 9 | Setup/config, 4 values | unknown |
| `0xc24aeb84` | 1 | 1 | 4 | 2 | 4 | Setup/config, fires beside SetValidatorMinimumStake | unknown |
| `0xd67bd3c1` | 0 | 1 | 2 | 1 | 1 | Setup/config, value 500 | unknown |
| `0x3c99e451` | 0 | 1 | 2 | 1 | 2 | Setup/config, value 1,176 (retired) or 1,765 (Bradbury) | unknown |
| `0xea7d71ea` | 0 | 1 | 3 | 0 | 2 | Setup: sets an address | unknown |
| `0x08427317` | 0 | 1 | 3 | 0 | 2 | Setup: sets an address | unknown |
| `0x5a00ef25` | 0 | 2 | 1 | 1 | 1 | Setup, fires in the block before InflationInitiated | unknown |
| `0x9ecea2bf` | 1 | 0 | 1 | 1 | 1 | Setup, same block as above | unknown |
| `0x1ec82e25` | 3 | 1 | 1 | 1 | 1 | Setup, same block as above; three addresses and a hash | unknown |
| `0xbc431d0e` | 0 | 4 | 0 | 0 | 2 | Retired deployment only | unknown |
| `0x254aef78` | 1 | 2 | 0 | 0 | 4 | Retired deployment only, epochs 26-29: (epoch; 50,000,000,000, 10,000,000) | unknown |
| `0xdc266ba5` | 1 | 2 | 0 | 0 | 5 | Retired deployment only: (validator; epoch, amount) | unknown |
| `0xca616db6` | 1 | 0 | 0 | 0 | 1 | Retired deployment only, once | unknown |
| `0xa497a55f` | 2 | 0 | 0 | 0 | 1 | Retired deployment only, once | unknown |
| `0xe68e44ca` | 1 | 2 | 0 | 0 | 1 | Retired deployment only, once | unknown |
| `0x01d4fdab` | 1 | 5 | 0 | 0 | 2 | Retired deployment only | unknown |
| `0x0ca478d3` | 1 | 0 | 0 | 0 | 1 | Retired deployment only, once | unknown |
| `0x5ca92dd8` | 1 | 1 | 0 | 0 | 1 | Retired deployment only, once | unknown |
| `0xb768a6ae` | 1 | 1 | 0 | 0 | 1 | Retired deployment only, once, in the same block as its last Upgraded event | unknown |

## 4. Why this matters

- **Explorers and dashboards built on genlayer-js miss these.** If the readings are right, the slash codes, the join-epoch value and the per-epoch validator count would be useful to a validator dashboard. Their history is only available from raw logs; the SDK exposes current counts through view functions.
- **Auditing rewards needs the pot event.** It is the only on-chain record I found of how much inflation each epoch had to distribute.
- **The facet events show how the interface has grown.** Selector counts at setup were 254, 260 and 261 on the three deployments.

## 5. Recommendations

1. **Add these events to the genlayer-js ABI,** starting with the seven discussed in section 2.
2. **Document the codes in the slash events.**
3. **Document the epoch pot event,** including what bucket 0 is and where it goes.
4. **Publish the staking contract's facet list and source,** so readers don't have to infer meanings from numbers.

## 6. Limits

- The contracts' source isn't public. Apart from the nine signature matches, every meaning here is inferred from values and from which events fire together.
- A signature match proves the name, not what the contract does with it.
- The retired deployment ran older code and scripted test traffic, so its one-off events may never appear again.
- The pot identity is approximate (within 1%), and I checked it on Bradbury only.
- 22 events have no reading beyond their shape and counts, and one more (`0xe7d2d734`) is only identified as a setup event.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
