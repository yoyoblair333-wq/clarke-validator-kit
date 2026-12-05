# Bug Report draft BR1: the fee simulator pays a chained successful validator appeal 2.5 × the first appeal's bond

**Repository:** genlayerlabs/genlayer-fee-distribution-simulator, commit `101c31e`
**Found:** offline, while freezing this study (December 5, 2026), before any studionet transaction. Not filed. The live D1 scenario tests whether Studio agrees with the simulator here (prediction P-D1 in [`../PREREG.md`](../PREREG.md)).

## What happens

On the simulator's own valid path `START → LEADER_RECEIPT_MAJORITY_AGREE → VALIDATOR_APPEAL_UNSUCCESSFUL → VALIDATOR_APPEAL_SUCCESSFUL → LEADER_RECEIPT_MAJORITY_AGREE → END` (leader 100, validator 200, 40-address fixture):

| Appeal round | Label | Bond charged | Payout | 2.5 × charged bond |
|---|---|---|---|---|
| 1 | APPEAL_VALIDATOR_UNSUCCESSFUL | 1,400 | 0 | — |
| 2 | APPEAL_VALIDATOR_SUCCESSFUL | 2,200 | **3,500** | 5,500 |

The second appellant pays a 2,200 bond and gets back 3,500, which is 2.5 × the *first* appeal's 1,400. All 24 invariants pass.

## Why

`src/fee_simulator/core/round_fee_distribution/appeal_validator_successful.py:50–59` calls `compute_appeal_bond(...)` without `appeal_round_index`. `compute_appeal_bond_quote` then falls back to "the next appeal after the normal round", which is the first appeal. The charge side (`core/transaction_processing.py:101–110`) and the failed-appeal side (`appeal_validator_unsuccessful.py:70–79`) both pass `appeal_round_index`.

## Reproduce

```bash
git clone https://github.com/genlayerlabs/genlayer-fee-distribution-simulator sim && git -C sim checkout 101c31e
SIM=$PWD/sim python3 research/deep-appeal-paths/scripts/br_chained_payout.py
```

## Fix (checked)

[`BR1_fix.diff`](BR1_fix.diff) adds the missing argument (one line). With it, the same path pays 5,500. The simulator's test suite still passes (1,083 passed, 5 skipped, 0 failed), so no existing test covers this path.

## Why it matters

Any vector exported for a successful appeal that follows a failed one carries the wrong appellant payout and, by conservation, the wrong sender refund. `scripts/07_generate_consensus_vectors.py` exports such paths (the `validator_appeal_unsuccessful → validator_appeal_successful` patterns), so an implementation that pays 2.5 × the admitted bond would disagree with those vectors on these paths.
