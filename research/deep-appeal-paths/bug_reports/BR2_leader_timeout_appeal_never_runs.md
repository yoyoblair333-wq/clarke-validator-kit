# Bug Report draft BR2: Studio refunds every leader-timeout appeal as `appeal_committee_unavailable`

**Repository:** genlayerlabs/genlayer-studio, tag `v0.123.6` (commit `41c7366`), the build that settles studionet.
**Found:** on studionet on December 5, 2026, in scenario D4 (and earlier S12 in [gas-simulator-scenarios](../../gas-simulator-scenarios/)). Not filed.

## What happens

1. A transaction ends `Leader Timeout`.
2. A leader-timeout appeal is admitted: its bond is charged and appears in `appeal_bonds`.
3. Studio then refunds the bond with reason `appeal_committee_unavailable` and finalizes the timeout. No replay runs.

D4 checked before appealing that the stored committee of the timed-out round (`leader_timeout_validators`) held 4 validators, so the committee did exist.

Evidence, all in `data/raw/` of this folder:

- `D4_try1.json` (`0xd668ba30…`): bond 2,200 admitted, then refunded as `appeal_committee_unavailable`. `leader_timeout_validators` held 4 entries before the appeal.
- `D4_try2.json` and `D4_try3.json`: the same outcome; see RESULTS.md.
- The earlier S12 (`0xcff06f6f…`) shows the same refund.

## Why (source, v0.123.6)

- The worker claims an appeal with a `RETURNING` list built from `_TX_CLAIM_BASE_COLUMNS`, `_TX_STATE_COLUMNS` and `_TX_APPEAL_COLUMNS` (`backend/consensus/worker.py:99–145`, `:540`, `:557`). None of the three includes `leader_timeout_validators`.
- `Transaction.from_dict(appeal_data)` (`worker.py:2441`) therefore gets `leader_timeout_validators=None`.
- `process_leader_timeout_appeal` aborts whenever that field is empty (`backend/consensus/base.py:1253–1258`). So every leader-timeout appeal claimed through the normal path is refunded, whatever the database holds.
- The crash-recovery path does restore the field from `appealRecoverySnapshot` (`worker.py:1142`). Only the normal claim path drops it.

## Suggested fix

Add `("leader_timeout_validators", "leader_timeout_validators")` to `_TX_APPEAL_COLUMNS`. The other option is to reload the field from the database in `process_leader_timeout_appeal` before the check. The column manifest tests (`_TX_CLAIM_OMISSIONS`) would need the matching update.

## Why it matters

On studionet the whole leader-timeout appeal family (`LEADER_APPEAL_TIMEOUT_SUCCESSFUL` / `_UNSUCCESSFUL` in the simulator's graph) cannot be produced, so those simulator paths cannot be checked against Studio. A sender whose leader timed out has no working remedy, although the quote and the admission both say there is one.
