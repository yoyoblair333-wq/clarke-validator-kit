# Divergence draft BR3: Studio pays a leader replay that a validator jury overturned; F-B01 skips it

**Stacks:** Studio `v0.123.6` (settles studionet) against the Labs fee simulator `101c31e` (F-B01, `docs/F_B01_JURY_APPEAL.md`).
**Observed:** D3, transaction `0x63dca5bc07c766a5ddd934d5f9de271ab899e2c4639a08b64b71a3ac1b7f23e2`, `data/raw/D3_try1.json`. Not filed.

## What happens

Path: Undetermined → leader appeal (funder A, bond 2,300) → replay ends in a validators timeout → validator jury appeal (funder B, bond 2,600) → the jury overturns the timeout → terminal Accepted.

| Round | Studio rule | Studio units | Simulator label | Simulator units |
|---|---|---|---|---|
| 0 | successful_appeal_skip | 0 | SKIP_ROUND | 0 |
| 1 | leader_appeal | 0 | APPEAL_LEADER_SUCCESSFUL | 0 |
| 2 (the replay) | leader_appeal_replay | **2,300** | **SKIP_ROUND** | **0** |
| 3 (the jury) | validator_appeal_success_with_vindication | 1,000 | APPEAL_VALIDATOR_SUCCESSFUL | 1,000 |
| 4 | normal | 2,300 | NORMAL_ROUND | 2,300 |

Both appeals' bonds and payouts are equal on the two sides: 2,300 / 5,750 and 2,600 / 6,500. The jury bond is F-B01's 2,600 (13 scheduled seats × 200), even though only 8 jurors ran on studionet's 20-validator pool. The difference is the replay round. The simulator skips the overturned replay, as F-B01 says ("The overturned replay is skipped"). Studio pays it 2,300 units from the sender's deposit.

## Why (Studio source)

`backend/protocol_rpc/fees.py:877–883` retroactively skips the round directly before a successful appeal, unless that round's outcome is an appeal round: "Consensus leaves the preceding appeal round's fee type intact". Studio records the leader replay under the appeal's own name, `Leader Appeal Successful`, which is in `LEADER_APPEAL_CONSENSUS_ROUNDS`. So the replay, an execution round, is treated as an appeal round and never skipped.

## Minimal reproduction

```bash
SIM=<simulator at 101c31e> python3 scripts/compare_deep.py | grep -A8 "D3_try1"
```

The record is in `data/raw/`. To produce it again, run `scripts/run_deep.py slow` with the D3 steps in `prereg/plan.json`; it takes about 10 minutes.

## Which side is right

F-B01 (simulator commit `ef43bad`, October 5) says the replay-origin jury is a fresh validator jury and the overturned replay is skipped. Studio follows the older rule for chained validator appeals. One of the two needs to change. A shared test vector would be the case in `consensus_vectors/studionet_deep_appeal_paths.json` whose `caseId` starts with `studionet-D3`.
