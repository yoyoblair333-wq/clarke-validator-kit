# Results: deep appeal paths (item 63)

The live arm ran on studionet on December 5, 2026, from 22:01 to 23:15 UTC. It used **30 signed transactions**: 4 deploys, 11 contract writes and 15 appeals, out of about 60 planned and a hard cap of 70. There were also 14 faucet calls. Every number below is recomputed from `data/` by `SIM=<simulator> python3 -I verify.py` (`results/summary.json`, `results/comparison.json`).

The units are time units at leader 100 and validator 200. A "network" amount is what studionet's `fee_accounting` paid; a "simulator" amount is what the Labs fee simulator at `101c31e` pays for the same votes, rebuilt by the unchanged `to_sim.py`. Every row is on studionet's 5-seat first committees and 20-validator pool, so only role-level quantities transfer to the simulator's 40-validator fixture.

## Scenario table

| Scenario | Produced | Rounds compared: matching by the frozen rule (in order, A3) | Appeals: bond / payout, network vs simulator | Transaction |
|---|---|---|---|---|
| D1 failed, then successful validator appeal | yes, try 1 | 2 of 5 (4 of 4 in order) | 1,400/0 = 1,400/0 · **2,200/5,500 vs 2,200/3,500** | `0xa7e81f86ce…18fa` |
| D2 failed, then failed | yes, try 1 | 2 of 4 (3 of 3 in order) | 1,400/0 = · 2,200/0 = | `0x0ddf0622a5…54b3` |
| D3 replay-origin jury (F-B01) | yes, try 1 | 4 of 5 (no) | 2,300/5,750 = · 2,600/6,500 = | `0x63dca5bc07…23e2` |
| D4 admitted leader-timeout appeal | **not produced** (3 tries): every appeal was admitted, then refunded as `appeal_committee_unavailable` (BR2) | each try's Leader Timeout round 50 = 50 | — | `0xd668ba3036…`, `0xead24af791…`, `0xd9e254845c…` |
| D5 two funders (N-B02) | yes, try 1 | 2 of 5 (4 of 4 in order) | 1,400/0 = · **2,200/5,500 vs 2,200/3,500** | `0x3ef7e25f0c…1f65` |
| D6 funded recomputation | dropped before any transaction: Studio exposes none | — | — | — |
| P1 succeed, then appeal again | yes: the second appeal was **refused** (`CanNotAppeal`), as both stacks' rules say | 3 of 3 | 1,400/3,500 = | `0xaca16c51f6…5826` |
| S06r live drift control | yes | **2 of 2** | 1,400/0 = | `0xb12d66f9ae…a38d` |
| S07r live drift control | yes, try 2 (try 1 stalled on studionet, see amendment A2; it later finalized unappealed and matches, 700 = 700) | **3 of 3** | 1,400/3,500 = | `0x4358c1f1e1…e616` |

The full transaction hashes are in `results/summary.json`. Every recorded try, qualifying or not, is in `results/comparison.txt`: 11 settled transactions, 7 of which match exactly by the frozen rule.

## Hypotheses (judged by the frozen rules)

**H1, not supported.** D1, D2 and D4 were to match the simulator on every round and appeal.

- **D1's second appellant.** Studionet paid **5,500**, which is 2.5 × the 2,200 bond. The simulator pays **3,500**, which is 2.5 × the first appeal's 1,400 bond. This is the simulator bug found offline before any transaction (BR1), and the pre-registered prediction P-D1 held. With the one-line fix the simulator pays 5,500.
- **D1 and D2 round numbering.** Studio places a chained validator appeal one logical round later and leaves a zero-fee `empty_round` between the two appeals; to_sim.py numbers the rounds one after another. Taken in order, every amount is equal (amendment A3). This is a numbering convention, not money.
- **D4 was not produced.** No leader-timeout appeal can run on Studio v0.123.6 (BR2).

**H2, not supported.** Most of the F-B01 rule held:

- The jury appeal is a fresh validator jury on both sides (`APPEAL_VALIDATOR_SUCCESSFUL`, not the leader-timeout family).
- Its bond is 2,600 on both sides, which is the 13 scheduled seats × 200 and the same 2,600 as F-B01's 40-validator fixture. Only 8 jurors actually ran on studionet's pool.
- Its payout is 6,500 = 2.5 × 2,600 on both sides.

The round rule failed. **Studio pays the overturned leader replay 2,300 units, and the simulator skips it (0)**, as F-B01 says it should. Studio's skip rule leaves any round whose outcome is an appeal untouched, and Studio records the replay under the appeal's name (BR3).

**H3, not supported.**

| Funder | Network net fee-side cost | Simulator attribution ledger | Result |
|---|---|---|---|
| Funder A (in quota, appeal failed) | 0 | 0 | equal |
| Funder B (beyond quota, appeal succeeded) | 0 | 3,300 work + 1,300 profit + 582 overlay + 78,652,000,000,000 wei of replacement execution | differs |

- **Network side.** Studionet refunded both funders all of their appeal funding: 1,882 and 50,000,000,000,009,770 wei, credited back to each by `fee_refund_settlements`. The sender's deposit paid everything else: the jury, the replacement round, the replacement execution and the 3,300 appellant profit (`appeal_profit_spent`).
- **Simulator side.** Under N-B02, a beyond-quota appellant pays its own jury, replacement and profit.
- **BR1's effect.** The 1,300 profit in the ledger is the simulator's own payout minus the bond, so it carries BR1. With the fix it would be 3,300. Either way the two stacks attribute funder B's appeal to different payers.

## Negative controls

| Control | Result |
|---|---|
| C1: the earlier S06 and S07 records through this comparator | pass (5/5 rounds, 2/2 appeals) |
| C2: a 1-unit bond change on a synthetic D1 record | pass (flagged on that field only) |
| C3: F-B01 reference cases through `to_sim.py` in reverse | pass, 4/4 |
| S06r / S07r re-run live | pass, both 100% |

## Findings, in one place

1. **BR1 (simulator):** a successful validator appeal that follows a failed one is paid 2.5 × the first bond. Reproduced offline before any transaction, then confirmed against studionet in D1 and D5: Studio pays 5,500, the simulator 3,500. [`bug_reports/BR1_chained_validator_appeal_payout.md`](bug_reports/BR1_chained_validator_appeal_payout.md), with a one-line fix checked against the simulator's 1,088 tests.
2. **BR2 (Studio):** every leader-timeout appeal is admitted and then refunded, because the appeal claim query does not load `leader_timeout_validators`. This also explains the earlier S12. [`bug_reports/BR2_leader_timeout_appeal_never_runs.md`](bug_reports/BR2_leader_timeout_appeal_never_runs.md).
3. **BR3 (Studio vs F-B01):** Studio pays the leader replay that a validator jury overturned. [`bug_reports/BR3_overturned_replay_paid.md`](bug_reports/BR3_overturned_replay_paid.md).
4. **N-B02 vs Studio:** a beyond-quota funder gets all its appeal funding back, and the sender pays for the funder's appeal, profit included (H3).
5. **Agreements:** P1 was refused on studionet, as both rule sets say. All 9 appeal bonds on the five produced D and P paths (D1, D2, D3, D5, P1) were equal on both sides. The live drift controls matched 100%.
