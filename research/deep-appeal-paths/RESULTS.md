# Results: deep appeal paths (item 63)

Status on December 5, 2026: **offline arm complete, live arm prepared and not run.** Studionet was in use by another study, so no transaction has been sent. Every number below is recomputed by `SIM=<simulator> python3 -I verify.py` from the files in `data/`.

## Scenario table

| Scenario | Produced | Rounds compared | Matches | Transaction |
|---|---|---|---|---|
| D1 failed then successful validator appeal | not run | — | — | — |
| D2 failed then failed validator appeal | not run | — | — | — |
| D3 replay-origin validator jury (F-B01) | not run | — | — | — |
| D4 admitted leader-timeout appeal | not run | — | — | — |
| D5 two funders (N-B02) | not run | — | — | — |
| D6 funded recomputation | **dropped**: Studio v0.123.6 exposes none (PREREG item 2) | — | — | — |
| P1 literal "succeed, then appeal again" | not run (expected: refused) | — | — | — |
| S06r / S07r live drift controls | not run | — | — | — |

Every row is on studionet's 5-seat first committees and 20-validator pool, not the 40-validator fixture. Only role-level quantities are compared.

## Hypotheses

| | Verdict |
|---|---|
| H1 (D1, D2, D4: per-round units, bonds, payouts equal) | not tested yet. Pre-registered prediction: fails on D1's second payout because of BR1 |
| H2 (D3 follows the F-B01 fresh-jury rule) | not tested yet |
| H3 (D5 each funder's net cost equals the attribution ledger) | not tested yet |

## Negative controls (offline)

| Control | Required | Result |
|---|---|---|
| C1 earlier S06 / S07 records through this comparator | every round and appeal match | **pass**: S06 2/2 rounds, S07 3/3 rounds, appeals 1,400/0 and 1,400/3,500 equal |
| C2 synthetic D1, second bond + 1 | baseline matches, mutation flagged on that field only | **pass**: flagged `appeal 1 bond` only |
| C3 F-B01 reference cases through `to_sim.py` in reverse | published numbers reproduce | **pass, 4/4**: failed jury (bond 2,600, payout 0, seven 742s, dust 6, sender refund 16,706); success with normal remedy (2,600 / 6,500, two 200 vindications, sender refund 11,150); success with timeout remedy (2,600 / 6,500, remedy leader 50, sender refund 13,600); actual leader-timeout control (1,100 / 2,750, remedy leader 150, sender refund 5,950). The all-idle manual fixture is skipped by design |
| S06r / S07r on studionet | 100% match | not run |

## Offline finding: BR1

Simulator path `AGREE → VALIDATOR_APPEAL_UNSUCCESSFUL → VALIDATOR_APPEAL_SUCCESSFUL → AGREE` (leader 100, validator 200):

| Appeal | Bond | Payout | 2.5 × bond |
|---|---|---|---|
| 1 (fails) | 1,400 | 0 | — |
| 2 (succeeds) | 2,200 | **3,500** | 5,500 |

With `BR1_fix.diff` the payout is 5,500 and the simulator's suite still passes (1,083 passed, 5 skipped). Draft: [`bug_reports/BR1_chained_validator_appeal_payout.md`](bug_reports/BR1_chained_validator_appeal_payout.md).

## Budget

0 of about 60 signed transactions used (hard cap 70). One try of every scenario needs 24, and the worst case with every retry is 60.
