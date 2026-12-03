# Where transaction fees go on Bradbury: the 85/10/5 split, checked payout by payout

**GenLayer's economic model says time-unit fees are split 85% to validators, 10% to the contract's developer and 5% to the DeepThought DAO. This report checks that against every fee event for every Bradbury transaction that paid validators: 4,987 transactions with a validator payout, from 98,038 fee logs covering 5,049 transaction ids, blocks 705,571 to 807,573.**

> **Updated Dec 3.** The first version of this report covered a nine-hour sample of 238 transactions. This version covers the whole history. The main finding holds and is sharper. One sample reading is superseded: on appealed transactions the overlay covers all fee-funded pay, not the first round only. The sample figures are kept in [`data/sample_238.json`](data/sample_238.json).

Data: [`data/stats.json`](data/stats.json).

---

## TL;DR

1. **The developer and DAO amounts are 10/85 and 5/85 of validator payouts, to the rounding unit.** In 4,955 of 4,987 transactions (99.4%) they match a simple rule to the unit: gross = validator payouts ÷ 0.85, DAO = 5% rounded down, developer = the remainder. (I can't observe the gross pool independently, so the validators' 85% is implied by the rule, not separately tested.)
2. **Appeals are the exception, and they follow a rule too.** 31 of the 32 mismatches are appealed transactions. In 29 of them the amounts match exactly once the forfeited appeal bond, read from the bond event, is subtracted from validator payouts. The other two are off by one unit. So bond-funded payouts to appeal validators carry no developer or DAO overlay, which fits the docs' separation of the bond from fee-funded work.
3. **One transaction remains unexplained** out of 4,987: it paid validators and recorded no developer or DAO share.
4. **The rule has held since Bradbury's first epoch with traffic:** 643 of 643 in epoch 2, and every later mismatch is an appeal except one.
5. **Fees are negligible next to inflation.** By my reading of the settlement event, all 4,986 settled transactions together cost their senders 0.086 GEN. That is all fee buckets together. Validators on the same network received about 880,000 GEN of inflation per epoch in epochs 5 to 10 ([stake-economics study](../stake-economics/)).
6. **699 transactions settled a zero time-unit fee,** so, on my reading of the event, their validators' units carried no GEN. The likely cause is a time-unit price of zero locked at activation.

---

## 1. The split

Fee units paid out across the 4,987 transactions:

| Recipient | Units | Share |
|---|---:|---:|
| Validators (including leader shares) | 7,272,680 | 83.6% |
| Developer reserve (10%) | 842,501 | 9.7% |
| DeepThought DAO | 418,095 | 4.8% |
| Burned | 164,190 | 1.9% |

The shares are slightly under 85/10/5 because of burns (279 transactions) and because bond-funded appeal payouts carry no overlay. Burns hit validators in a round's minority (timed out or disagreeing), as my [fee-simulator comparison](../gas-simulator-testnet/) found, and the developer and DAO amounts are computed on what validators were actually paid.

The docs say the developer reserve is refunded when the contract has no Developer NFT. I count the reserve recorded per transaction and did not check which transactions accrued to an NFT and which were refunded.

**The rounding rule.** With V = total validator payouts:

- gross G = ⌊V ÷ 0.85⌋
- DAO = ⌊0.05 × G⌋
- developer = G − V − DAO

Example: V = 1,800 gives G = 2,117, DAO = 105, developer = 212. The developer gets the rounding remainder.

| Epoch | Transactions | Rule exact |
|---:|---:|---:|
| 2 | 643 | 643 |
| 3 | 627 | 624 |
| 4 | 608 | 606 |
| 5 | 591 | 587 |
| 6 | 539 | 537 |
| 7 | 635 | 629 |
| 8 | 592 | 588 |
| 9 | 605 | 595 |
| 10 (partial) | 147 | 146 |
| **All** | **4,987** | **4,955** |

## 2. The appeal exception

35 transactions had an appeal. Their fit:

| Case | Transactions |
|---|---:|
| Plain rule exact | 4 |
| Exact after subtracting the forfeited bond | 29 |
| Off by one unit after subtracting the bond | 2 |

Example: an appealed transaction paid validators 12,000 units (3,600 in the first round, 8,400 in the appeal round) and recorded a developer share of 918 and a DAO share of 458. The plain rule would give 1,412 and 705. The transaction's appeal-bond event records a bond of 4,200 units (seven validators at 600). Applied to 12,000 − 4,200 = 7,800, the rule gives 918 and 458 exactly.

The bond amounts come from the bond event of each transaction (4,200 in 26 of them), not from the fit. Where a transaction had two appeals and one succeeded, only the forfeited bond is subtracted. This matches what my [appeal-economics study](../appeal-economics/) found: a failed bond is paid to the appeal validators. The docs treat the bond and the fee-funded work as separate things, so no overlay on the bond is consistent with them, though they don't say it outright.

The two off-by-one cases (ids `0xa59c0a11…` and `0x1b8ec442…`) have irregular per-validator amounts, so the difference is probably rounding done per round and not on the total.

The one non-appeal mismatch (block 795,539) paid validators 2,400 units with two burns and recorded no developer or DAO share at all.

## 3. Inside the validator share

| Leader fee as a part of validator payouts | Transactions | Meaning |
|---|---:|---|
| 1/6 | 3,910 | Equal leader and validator allocations: five validator fees plus one leader fee |
| 1/11 | 688 | Leader allocation 100, validator allocation 200: 100 of 1,100 |
| 1/5 | 156 | |
| All of it | 73 | Leader timeout: only the leader was paid |
| 1/4 | 49 | |
| Other | 111 | Mostly rounds with burns, rotations or appeals |

The leader is paid a leader fee plus a validator fee. When the two allocations are equal (3,910 transactions) that is twice a validator's pay; at 100 and 200 (688 transactions) it is 1.5 times. The docs define the two allocations separately and the sender sets them.

The most common totals paid to validators were 1,800 units (1,215 transactions), 360 (1,116), 720 (894), 1,100 (688) and 3,600 (686).

## 4. How big is the pool being split?

The FeeManager settlement event has five values. By my reading, two of them are the time-unit fees and the receipt/storage fees the sender was charged:

| | Total for 4,986 settled txs (wei) | Share |
|---|---:|---:|
| Time-unit fees (the 85/10/5 pool) | 31,687,000,000,000 | 0.04% |
| Receipt/storage bucket | 86,099,573,510,400,000 | 99.96% |

- In 699 transactions the time-unit fee was zero wei, even though validators were credited the usual units.
- The whole history cost senders about 0.086 GEN.

So on this testnet, at its current price settings and by my reading of the settlement event, validator fee income is negligible next to inflation.

## 5. Open questions

1. **Who receives the execution budget for receipt, storage and rollup writes?** By my reading of the settlement event it is nearly all of the fee. The docs exclude it from the split and don't name a recipient.
2. **Is the minority burn a forfeited share or an extra penalty?** GenLayer's fee simulator models it, so it looks intended, but no docs page describes it.
3. **Why did 699 transactions settle a zero time-unit fee?** Probably the locked `genPerTimeUnit` was 0 at activation; the receipt's `fees.locked` field would confirm it, and I haven't checked.
4. **Is the overlay rounded per round or per transaction?** Two appealed transactions are off by one unit.

## 6. Recommendations

1. **Document the rounding rule** and the fact that the overlay is computed on validator payouts after burns.
2. **Document where the receipt/storage bucket goes.**
3. **Publish the fee-event ABIs.** The developer, DAO and settlement events used here are not in `genlayer-js`; I identified them by structure. The docs' Bradbury protocol manifest does name the contracts (FeesProcessor, TransactionFeesManager, FeeManager).
4. **Report fee income next to inflation income** in validator dashboards.

## 7. Limits

- One testnet deployment. 62 transaction ids appear in fee logs with no validator payout; I did not examine them and they are not in the 4,987. My consensus scan has 4,988 Bradbury transactions on a scan ending 119 blocks earlier; I have not matched ids between the two sets, and one transaction with payouts has no settlement event.
- I count a transaction as appealed when it has an appeal-bond event. That gives 35; my appeal-economics and consensus-timing studies count 33 from consensus appeal events. I have not reconciled the two.
- I did not test the validators' 85% directly. A next check: time-unit fee ÷ gross units should equal one locked price per transaction.
- Event meanings are inferred from structure and from amounts that match the documented percentages; the contracts' source isn't public. In particular, the split of each transaction's fee into a time-unit part and a receipt/storage part rests on my reading of two fields in the settlement event. The 0.04% figure should be confirmed against the receipt's documented `fees` object. The sample gave 0.23%: time-unit fees per transaction are about the same in both, but the receipt bucket per transaction is six times larger over the full history, so a minority of expensive transactions probably drives the total.
- "Units" are raw payout amounts. Their price in GEN varies per transaction, which is why I compare shares, not GEN.
- The DAO amount is the transfer to `0xefb951e4…5ab5cf6c`, which the docs' Bradbury protocol manifest lists as DeepthoughtReserve.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
