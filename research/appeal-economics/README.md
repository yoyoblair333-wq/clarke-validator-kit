# Appeal economics on chain: who pays, who gets paid, and whether the docs' numbers hold

**GenLayer's docs make three testable promises about appeals: a successful appellant receives 2.5× the bond, a failed appeal's bond goes to the validators who voted with the majority in the appeal round, and appeal validators are fresh. This report checks them against every appeal on chain 4221: 648 on the retired third deployment ("d3") and 33 on Bradbury.**

Data: [`data/stats.json`](data/stats.json). Events come from the [full-history scan](../full-history/) plus the complete logs of all 645 appealed transactions.

---

## TL;DR

1. **2.5× is exact.** In 359 of the 365 d3 appeals where a bond was returned, the appellant received exactly 2.5× the bond. The other 6 are transactions with several appeals by one appellant, where my matching combines the returns; the profit event shows 1.5× the bond in all 365.
2. **Failed bonds go to the appeal validators who sided with the majority.** In 206 of 207 failed single appeals, the appeal round's payout was exactly twice the bond: the normal fee plus the forfeited bond. When one or two appeal validators dissented or timed out, the same total was shared among the remaining five or six.
3. **The bond is a per-validator rate.** Bond = rate × appeal committee size, and the rate was changed several times (200, 250, 300, 600, 700 units per validator).
4. **A successful appeal usually withholds the original committee's pay.** In 312 of 356 successful appeals the first round's payout was zero; in 40 it was paid in full, which I can't explain.
5. **The appellant's funding pays for the re-vote, as documented.** An overturned five-validator round (1,800 fee units) led to a 7-validator appeal (2,100) and a re-vote by 44–47 validators (13,200–14,100). The appellant's funding of 4.9–6.6× the bond (about 10,300–13,900) roughly covers that re-vote. What I can't trace is the gap between the appellant's profit (3,150) and the fees withheld from the original round (1,800).
6. **The d3 appeals were almost certainly scripted tests.** Seven wallets made all 648. Nearly every appeal at the 250-unit rate failed and nearly every one at the 300-unit rate succeeded.
7. **Bradbury's appeals don't tell us much yet:** 33 appeals and no result overturned in the vote record, yet 3 bonds were returned (one at 2.5×, two 2-validator leader appeals at 1.06× and 1.15×). I haven't worked out why.

---

## 1. Bond size

| Bond per appeal validator (units) | d3 appeals | Bradbury appeals |
|---|---:|---:|
| 200 | 3 | 5 |
| 250 | 152 | |
| 300 | 386 | |
| 600 | 82 | 24 |
| 700 | 12 | |
| other | 13 | 4 |

A 7-validator appeal therefore cost a bond of 1,750, 2,100 or 4,200 units depending on the period. Appellants also paid "funding" for the induced work, typically 4.9 to 6.6 times the bond; deposits above the required charge were refunded.

These are raw amounts from the events. The docs denominate the appeal charge in GEN (the CLI example is `--bond 500gen`), and I have not reconciled these event units with `getAppealCharge`, so I compare them only with each other.

## 2. Successful appeals

Single 7-validator appeals that overturned the result (356):

| Who | Paid (units) | Cases |
|---|---|---:|
| Appellant | bond back + 1.5× bond profit | 356 of 356 |
| Appeal validators | normal fee only (1.00× bond in total) | 324 |
| Original committee | **nothing** | 312 |
| Re-vote committee (44–47 validators) | 300 each | 337 |

The re-vote is paid from the appellant's funding, which the docs describe as the reserve for the induced work. The appellant's profit (3,150 on a 2,100 bond) is larger than the fees withheld from the original committee (1,800); I couldn't trace the remaining 1,350 from events alone. The slashing page says validators on the losing side forfeit their reward or take a negative fee adjustment, which may be part of it.

## 3. Failed appeals

Single 7-validator appeals that upheld the result (207):

| Appeal validators paid | Cases | Each received (bond 4,200) |
|---|---:|---:|
| 7 | 178 | 1,200 |
| 6 | 16 | 1,400 |
| 5 | 13 | 1,680 |

In 206 cases the total paid to the appeal round was exactly 2.00× the bond. So the forfeited bond is added to the round's fees and split among the validators who voted with the majority, as the docs say. A validator that dissents or times out in an appeal round gets nothing, and its share goes to the others.

## 4. Docs scorecard

| Documented rule | On chain | |
|---|---|---|
| Successful appellant receives 2.5× the bond | Profit = 1.5× bond in 365 of 365 | ✓ |
| Failed bond goes to majority-aligned appeal validators | Appeal-round payout = 2× bond in 206 of 207, shared among aligned voters | ✓ |
| Appeal committee is entirely fresh | 0 overlaps in 4,931 appeal seats | ✓ |
| Appeal committee has N + 2 validators | 7 after 5 in 617 of 681 appeals; the rest are leader appeals (which start a new round instead) or later, larger panels | ✓ |
| Next normal round uses 11 | 43–49 on d3, which ran older parameters | not comparable |
| Bond "discourages frivolous challenges" | 1,400–13,800 in event units; not reconciled with GEN | open |

## 5. Recommendations

1. **Publish the per-validator bond rate** per deployment, and how event amounts map to the GEN charge.
2. **Say who funds a successful appellant's profit** beyond the fees withheld from the original round.
3. **Clarify what the original committee is paid after an overturn.** Round totals were zero in 312 cases and full in 40; I only have totals, so I can't say whether individual validators who voted with the final result were paid.
4. **Run organic-style appeal tests on Bradbury.** Its 33 appeals produced no overturned result, so the success path is unexercised on the current deployment.

## 6. Limits

- Nearly all evidence comes from the retired deployment, whose contracts are older than Bradbury's.
- The d3 appeals look scripted, so overturn rates say nothing about how often first-round decisions are wrong.
- Payout attribution uses the round index in payout events; I matched appeal rounds to index 1 and checked it on single-appeal transactions only.

Part of [clarke-validator-kit](../../README.md) · Blair White / ForeignRiches Capital.
