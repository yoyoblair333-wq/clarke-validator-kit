# Where transaction fees go on Bradbury: the 85/10/5 split, checked payout by payout

**GenLayer's economic model says time-unit fees are split 85% to validators, 10% to the contract's developer and 5% to the DeepThought DAO. This report checks that against every fee event in a sample of 238 settled Bradbury transactions (every transaction in blocks 797,145 to 801,104, about nine hours and roughly 5% of Bradbury's 4,988 transactions to date), and measures how much of what a sender pays actually enters that split.**

Data: [`data/stats.json`](data/stats.json). The transactions are the settlement set from my [fee-simulator comparison](../gas-simulator-testnet/) (blocks 797,452–801,374).

---

## TL;DR

1. **The developer and DAO amounts are exactly 10/85 and 5/85 of validator payouts.** In 235 of 238 transactions they match a simple rule to the unit: gross = validator payouts ÷ 0.85, DAO = 5% rounded down, developer = the remainder. (I can't observe the gross pool independently, so the validators' 85% is implied by the rule, not separately tested.)
2. **The three exceptions are the appealed transactions.** There the developer and DAO shares are 10% and 5% of the first round's pool only; appeal-round payouts carry no overlay.
3. **The split applies to a sliver of the fee.** Time-unit fees were **0.23%** of what senders paid. The other 99.8% is the receipt/storage bucket, which the 85/10/5 rule doesn't cover.
4. **Fees are negligible next to inflation.** The 238 sampled transactions together paid 0.00069 GEN in fees over about nine hours. Validators on the same network receive about 880,000 GEN of inflation per epoch ([stake-economics study](../stake-economics/)).
5. **A developer share was recorded on every transaction,** including all 57 deployments. That is expected: the docs say a Developer NFT is minted automatically at a developer's first deployment. The refund branch for unlinked contracts never came up.
6. **38 transactions settled a zero time-unit fee,** so their validators' units were worth nothing. I don't know the cause; the docs describe zero prices only for gasless Studio deployments.

---

## 1. The split

Fee units paid out across the 238 transactions:

| Recipient | Units | Share |
|---|---:|---:|
| Validators (including leader shares) | 392,070 | 82.7% |
| Developer accrual | 45,006 | 9.5% |
| DeepThought DAO | 22,353 | 4.7% |
| Burned | 14,510 | 3.1% |

The shares are slightly under 85/10/5 because of burns and because the three appealed transactions' appeal rounds carry no overlay. Burns appear in rounds where a validator was idle or timed out: its share is destroyed, and the developer and DAO amounts are then computed on what validators were actually paid.

In the 217 transactions with no burn, validators' share of the units paid out was 85.0–85.2% in 215.

**The rounding rule.** With V = total validator payouts:

- gross G = ⌊V ÷ 0.85⌋
- DAO = ⌊0.05 × G⌋
- developer = G − V − DAO

Example: V = 1,800 gives G = 2,117, DAO = 105, developer = 212. This reproduces both amounts exactly in 235 of 238 transactions. The developer gets the rounding remainder.

## 2. Inside the validator share

| Leader's part of validator payouts | Transactions | Meaning |
|---|---:|---|
| 1/6 | 186 | Five validators plus one extra share for the leader |
| 1/11 | 25 | Leader's part was one eleventh; cause not established |
| All of it | 3 | Every validator idle; only the leader was paid |
| Other | 24 | Mostly rounds with burns or appeals |

In an ordinary round the leader earns two shares of six (one as a validator, one as leader), so twice what each other validator earns. This is an observed regularity; the docs define separate leader and validator time-unit allocations and don't state a ratio.

## 3. How big is the pool being split?

The FeeManager settlement event separates each transaction's fees into a time-unit part and a receipt/storage part:

| | Total for 238 txs (wei) | Share |
|---|---:|---:|
| Time-unit fees (the 85/10/5 pool) | 1,606,750,000,000 | 0.23% |
| Receipt/storage bucket | 686,574,720,000,000 | 99.77% |

- The median transaction's time-unit share was 0.14%; the largest was 8.0%.
- In 38 transactions the time-unit fee was zero wei, even though validators were credited the usual units.
- The whole set cost senders 0.00069 GEN.

So on Bradbury today, validators, developers and the DAO divide a pool that is a fraction of a percent of user fees, and user fees themselves are tiny. Validator income is, for practical purposes, entirely inflation.

## 4. Open questions

1. **Who receives the receipt/storage bucket?** It is 99.8% of fees and is outside the documented split.
2. **Do idle validators' shares get burned by design?** The docs describe burns for inflation and slashing, not for fees.
3. **Why did 38 transactions settle a zero time-unit fee?**
4. **Should appeal rounds pay the developer and DAO overlay?** Today they don't.

## 5. Recommendations

1. **Document the rounding rule** and the fact that the overlay is computed on validator payouts after burns.
2. **Document where the receipt/storage bucket goes.** It is nearly all of the fee.
3. **Publish the fee-event ABIs.** The developer, DAO and settlement events used here are not in `genlayer-js`; I identified them by structure.
4. **Report fee income next to inflation income** in validator dashboards, so operators can see how far the network is from fee-funded security.

## 6. Limits

- 238 transactions over about nine hours on one deployment, about 5% of Bradbury's history. Fee events exist for the whole history; I have not yet run the audit over all of it.
- Event meanings are inferred from structure and from amounts that match the documented percentages; the contracts' source isn't public. In particular, the split of each transaction's fee into a time-unit part and a receipt/storage part rests on my reading of two fields in the settlement event (they sum to the amount the sender was charged). The 0.23% figure should be confirmed against the receipt's documented `fees` object.
- "Units" are raw payout amounts. Their price in GEN varies per transaction, which is why I compare shares, not GEN.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
