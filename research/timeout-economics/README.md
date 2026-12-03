# What a timeout storm costs: on the retired deployment, failing transactions were free

**Follow-up to the [full-history study](../full-history/), which found that two contracts caused 99% of 77,174 leader timeouts on the retired third deployment of chain 4221. This report follows the money: every fee deposit, refund and payout for all 55,512 of that deployment's transactions.**

Data: [`data/stats.json`](data/stats.json).

---

## TL;DR

1. **The failing transactions cost their senders nothing.** The 28,260 storm transactions that timed out three times or were cancelled deposited 1,798.44 GEN in fees and were refunded 1,798.44 GEN.
2. **They used 80% of the network's leader activations:** 99,478 of the deployment's 124,274.
3. **Leaders were credited little for the wasted work:** about 95 fee units per timed-out attempt in the three-timeout transactions (about 15 in the cancelled ones), against about 300 for the leader of a normal accepted transaction.
4. **A timed-out transaction consumed no measurable fee.** An ordinary accepted transaction in the healthy period cost its sender about 0.0002 GEN after refunds. The docs promise only that unused budget is refunded, so the question for the team is whether leader timeouts should consume the leader's time units.

---

## 1. The numbers

**The two storm contracts (`0x1b42d1d0…`, `0x29d54f6f…`):**

| Outcome | Transactions | Leader activations | Leader timeouts | Fees deposited (GEN) | Refunded (GEN) | Net cost (GEN) |
|---|---:|---:|---:|---:|---:|---:|
| Three timeouts, finalized unaccepted | 23,766 | 92,505 | 71,298 | 1,663.62 | 1,663.62 | 0.00 |
| One timeout, cancelled | 4,494 | 6,973 | 4,494 | 134.82 | 134.82 | 0.00 |
| Later phase: undetermined | 3,836 | 12 | 4 | 115.16 | 115.16 | 0.00 |
| Accepted | 505 | 1,328 | 445 | 24.05 | 24.02 | 0.03 |

**All other contracts, healthy period (before block 200,000):**

| Outcome | Transactions | Leader activations | Net cost (GEN) | Per transaction |
|---|---:|---:|---:|---:|
| Accepted | 7,377 | 8,120 | 1.50 | 0.0002 |

Each storm transaction deposited 0.07 GEN (0.03 up front, then 0.02 more after each of the first two timeouts) and received all of it back at finalization.

## 2. Who bore the cost

- **Senders:** nothing.
- **Leaders:** each of the 71,298 timed-out attempts was credited about 95 fee units. A normal accepted transaction paid out about 2,500 units in total, around 300 of them to the leader. So a leader earned about a third of a normal leader fee for an attempt that tied it up until the timeout.
- **Everyone else:** in the storm period, only 27% of new transactions were accepted. Other users' transactions kept working (1,641 of 1,764 other contracts had no timeouts at all), but the validators' leader slots were mostly spent on the two contracts.

## 3. Why it matters

A contract whose execution always exceeds the leader timeout turns each call into about four leader activations (three of them timeouts), a fee top-up after each timeout, and a full refund. On this deployment that pattern ran about 28,000 times over three weeks at no cost to the caller.

I can't tell whether this was a deliberate stress test by the team or a user's broken contract, and the fee rules may have changed since (the same contract's calls ended "undetermined" almost immediately from block 650,000 on, with no leader attempts, which looks like a fix). Bradbury has had only 80 leader timeouts, too few to test whether it refunds the same way.

## 4. Recommendations

1. **Don't refund timed-out attempts in full.** Keep at least the leader's timeout compensation and a burn, so repeated failures cost the sender something.
2. **Escalate the price for repeat offenders.** After N consecutive leader timeouts on one recipient contract, raise the required deposit or delay its transactions.
3. **Pay leaders for timeouts in proportion to the time they were held,** not a token amount.
4. **Publish the refund rules** for timeout, cancelled and undetermined outcomes, and confirm whether Bradbury and Clarke behave the same.

## 5. Limits

- One retired testnet deployment; fees there were tiny in absolute terms, so the point is the structure (full refund on failure), not the amounts.
- Two other readings fit the data. First, time units may have been priced at zero in that period (my [fee-split study](../fee-split/) found zero-priced time units on Bradbury), in which case nobody was charged for leader time, success or failure. Second, almost all of a normal transaction's fee is the receipt/storage bucket, which a transaction that never produces a receipt doesn't incur; the gap may be "storage versus no storage", not "success versus failure".
- "80% of leader activations" counts activations, not time.
- "Fee units" are the raw amounts in payout events; their conversion to GEN isn't documented, so I compare them only with each other.
- Later-period accepted transactions on other contracts include large deposits that look like value transfers, so I use only the healthy period for the "normal cost" figure.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
