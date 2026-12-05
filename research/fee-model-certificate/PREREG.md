# Pre-registration: Labs' fee-model certificate, re-run and stress-tested

Frozen before any graded TLC run. `prereg.json` is the machine-readable form; `plan.json` (built by `plan.py`) holds every planned run with its expected verdict, computed from closed-form rules, not from TLC. `mutants/` holds the seeded mutants. `spec/RotatingEvaluatorAttraction.tla` is the rotation extension, frozen here too. `prereg.sha256` fixes all of them.

Target: `genlayerlabs/genlayer-fee-distribution-simulator` at `101c31e`, folder `formal/tla/`.

## What is tested

1. **Reproduction (H1).** Scripts 09, 10 `--check`, 11, the two formal pytest files, and our own logged TLC run of each of the five configurations. Expected: 5/5.
2. **Margin map (H3a, H3b).** Vary the four environment constants the README fixes. Two property sets: *B* (the behavioural properties) and *F* (the published green configuration). Prediction: B turns red exactly where 400m + 200c − 4s − k ≤ 0 (the README's closed form). F turns red earlier, where 200c − 4s − k ≤ 0, because the green configuration also checks `CorrectionReserveFunded`. At the README point the binding margin is 50, not 450.
3. **Mutation adequacy (H2).** 20 seeded single-point mutants of the transition system. At least 16 must be killed by the published campaign suite. The identity mutant must survive. Survivors are classified as equivalent or as a real gap.
4. **Validator rotation (H4).** The first README "does not yet cover" item that fits a small extension. Worst-case seat churn of R seats per epoch, at the epoch boundary or mid-epoch, checked against four properties. The predictions are in `plan.py` (`ROT_PRED`).
5. **Independent cross-check.** A separate Python BFS (`xcheck/bfs.py`) must agree with TLC on the verdict, the counterexample length and the distinct-state count, by the rules in `prereg.json`.

Resource limits follow the README: one worker, 768 MiB heap, 300 s per run. Budget: 0 transactions.
