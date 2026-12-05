# Labs' fee-model certificate, re-run and stress-tested

**In plain English.** GenLayer Labs' fee simulator ships a small formal proof, written in TLA+, that the fee rules pull a validator population toward honest, competent evaluation. The proof has one "green" setup that should pass and four "red" setups that should fail. I re-ran it exactly as published, and it reproduces 5 of 5. Then I tested how much weight it can carry:

- **The headline margin is not the one that binds.** The README says the worst-case epoch advantage is 450. The published green setup also requires the correction reward alone to cover the costs, and that margin is only **50**. Capability cost can rise from 50 to 99 per epoch, or the shortcut saving from 25 to 37 per task, before the published green check turns red. On a 255-cell grid, 102 cells pass the behavioural checks but only 14 pass the published setup. The behavioural frontier matches the README's formula 400m + 200c − 4s − k > 0 exactly, on every one of 60 scans and 343 runs.
- **The test suite misses some planted faults.** I planted 20 seeded one-line bugs in the model. The five published setups catch 12 (60%), below the 80% I pre-registered. Three of the eight survivors are harmless (the guard they remove was redundant). The other five are real bugs that no published setup can see. Five small extra checks, added after the fact, catch all of them: 5 of 5, and 12 of 12 in the full census of 53 mutants.
- **Validator rotation breaks the guarantee.** The README lists validator rotation as not yet covered. In my extension, one seat of worst-case churn per epoch already stops full convergence. When that seat can change mid-epoch, competence must start one seat above the threshold, or the population leaves the good basin. Two seats per epoch break the basin from every starting point. Labs' own `BoundaryMarginRealized` guarantee also fails under mid-epoch churn: an epoch can end inside the basin after some of its tasks settled outside it.

Every TLC verdict was **independently verified** by a separate explicit-state checker written in Python. It agrees with TLC on **756 of 756** runs: verdict, counterexample length and exact distinct-state count. Everything is offline, with 0 transactions.

Target: [`genlayerlabs/genlayer-fee-distribution-simulator`](https://github.com/genlayerlabs/genlayer-fee-distribution-simulator) at `101c31e`, folder `formal/tla/`. Pre-registration: commit `3be0516`, made before any graded run.

## Results against the pre-registration

| Claim | Pre-registered | Result |
|---|---|---|
| **H1** Published chain reproduces 5/5 | 09, 10 `--check`, 11, the two formal test files, plus our own logged run of each configuration | **Met.** The test files pass 22/22. 09 gives spreads 400/200/0/0. 10 `--check` exits 0. 11 prints 5 PASS lines. Our runs give exit 0/12/12/13/13 with the README's properties and 51/12/4/78/10 distinct states. |
| **H2** ≥ 80% of 20 graded mutants killed, identity survives | Seeded sample, seed 47 | **Not met: 12/20 (60%).** The identity mutant survives. 3 of the 8 survivors are equivalent, so 12 of the 17 non-equivalent mutants are killed (71%). Census: 37/53 (70%), with 4 equivalent, so 37 of 49 non-equivalent are killed (76%). |
| **H3a** Behavioural frontier = 400m + 200c − 4s − k > 0 | 343 runs | **Met, exactly.** 0 exceptions. 30/30 frontier scans hit the predicted first red value. |
| **H3b** Published-configuration frontier = both 400m + 200c − 4s − k > 0 and 200c − 4s − k > 0 | 335 runs | **Met, exactly** (as predicted, this is *not* the README's formula). 0 exceptions, 30/30 scans exact. With c = 0, the published setup is red for every s and k. |
| **H4** Rotation verdicts match the hand-derived table | 72 runs + 1 control | **68/72.** The R = 0 control gives exactly the published 51 states. The 4 misses were my predictions, not the checkers': TLC and Python agree on all 73 (see below). |
| Cross-check | verdict, counterexample length, distinct states | **756/756** agree |

### Margin map

![Margin map](results/margin_map.svg)

Grid G1 is m = c = 1, s ∈ 0..160, k ∈ 0..700, with each cell checked twice. Exact scans for all 15 (m, c) pairs with m + c ≤ 4 are in `results/margin_frontier.csv`. Selected rows:

| (m, c) | Behaviour: last green s at k = 50 | Behaviour: last green k at s = 25 | Published setup: last green s | Published setup: last green k |
|---|---|---|---|---|
| (1, 1) README | 137 | 499 | **37** | **99** |
| (0, 1) | 37 | 99 | 37 | 99 |
| (2, 1) | 237 | 899 | 37 | 99 |
| (1, 0) | 87 | 299 | none (red at s = 0) | none (red at k = 0) |
| (1, 3) | 237 | 899 | 137 | 499 |

In the published setup, preservation tasks (m) add no slack at all. Its frontier depends only on c. This comes from `CorrectionReserveFunded`, a check on the constants alone that is part of the green configuration.

### Mutation adequacy

The 20 graded mutants (`mutants/sample.json`) and the 53-mutant census (`mutants/census.json`) cover flipped comparisons, off-by-one constants, sign flips, negated branches, dropped guards and dropped fairness, across the transition system (`TaskSpread` … `Spec`). Per-mutant results are in `results/mutants.csv`.

| Survivor (graded) | Mutation | Why it survives |
|---|---|---|
| M04, M05 | `slot < EpochLength` → `<=` / dropped | **Equivalent.** DoTask's deficit guard already forces slot + 1 ≤ EpochLength. |
| M14 | AdvanceEpoch's `epoch < MaxEpochs` dropped | **Equivalent.** slot = EpochLength is only reachable while epoch < MaxEpochs. |
| M03 | DoTask `epoch < MaxEpochs` → `<=` | Tasks keep settling after the horizon. No property looks at that state. |
| M11 | weak-response growth range `competent..Min(P, competent − T)` (empty) | The population step deadlocks. The weak-response red is expected to fail anyway, so the bug hides behind the expected failure. |
| M12 | `IF competent = 0` → `IF competent = 1` | Deadlock at competence 0 with negative payoff. No published scope reaches it. |
| M15, M16 | `EpochNet > 0` → `>= 0`; `EpochNet < 0` → `<= 0` | No published scope has an epoch payoff of exactly 0. |

Equivalence is backed by evidence too: each equivalent mutant gives the same verdict and the same distinct-state count as the original on all five published configurations.

**Post-hoc additions (amendment A1, not pre-registered).** These are in `spec/AugmentedChecks.tla` and `augment.py`. Labs' module is extended unchanged.

- A zero-margin configuration (green with k = 500, so the margin is exactly 0; it must fail `ConvergedByHorizon`).
- `HorizonReached` (<>(epoch = MaxEpochs)).
- `NoWorkAfterHorizon`.
- `FreshEpoch`.
- `ResponseFollowsPayoff`: the population step follows the sign of the epoch payoff, stated independently.

With these, every non-equivalent survivor is killed: graded 5/5, census 12/12. The unmutated model and the identity mutant still pass, and only the 4 equivalent mutants survive. My first zero-margin setup used k = 450 (margin 50, not 0). The unmutated model caught the slip, and I corrected and re-ran it. Both runs are described here, and only the corrected one is kept.

### Validator rotation (the README's "does not yet cover" item)

`spec/RotatingEvaluatorAttraction.tla` EXTENDS Labs' module unchanged. Up to R seats per epoch are replaced. Which seats leave, and whether the newcomers are competent, is nondeterministic, so TLC checks the worst case.

- **Boundary** timing: replacement happens atomically with the epoch step, after adoption.
- **Anytime** timing: one seat at a time, at any slot of an open epoch.

Scope: 5 seats, threshold 3, 4-task epochs, 3 epochs, green fee constants.

| R, timing | start 3 | start 4 | start 5 |
|---|---|---|---|
| 0 (control) | all hold | all hold | all hold |
| 1, boundary | basin ✓ · convergence ✗ | basin ✓ · convergence ✗ | basin ✓ · epoch floor ✗ · convergence ✗ |
| 1, anytime | basin ✗ · floor ✗ · margin ✗ · convergence ✗ | basin ✓ · convergence ✗ | **all hold** |
| 2, boundary | basin ✗ · floor ✗ · convergence ✗ (margin ✓) | same | same |
| 2, anytime | all ✗ | all ✗ | all ✗ |

The four properties are P1 GoodBasin, P2 EpochFloor (competence at each epoch start ≥ its initial level), P3 Labs' `BoundaryMarginRealized`, and P4 Labs' `EventuallyStableFullCompetence`. Every red has a counterexample trace in `results/tlc/rot_*.log`.

**Reading.** The basin survives only while churn is at most the one seat per epoch that strict adoption guarantees. Mid-epoch churn also needs one seat of headroom above the threshold. Full convergence survives churn only from an already-full population with one seat per epoch. P3 fails only in runs where the basin is also left. A typical trace (`rot_R2_anytime_I4_P3`): mid-epoch churn takes competence from 3 to 2, a preservation task then pays the wrong incumbent (−400), and a competent newcomer brings the epoch back into the basin with a realised net payoff of 250, against a guaranteed 450.

My hand-made table missed 4 of the 72 cells, all in anytime mode: three P3 cells (a dip and re-entry spread across epochs) and one P1 cell (R = 2 from 5 across two epochs). Both checkers agree with each other on all of them.

## Adoption: what Labs could take from this

1. **Report the binding margin.** Next to `1*400 + 1*200 - 4*25 - 50 = 450`, state the reserve condition `1*200 - 4*25 - 50 = 50 > 0`, since the green configuration fails first there. Alternatively, move `CorrectionReserveFunded` to its own campaign if it is not meant to gate green.
2. **Add the five A1 checks** as one extra green and four extra configurations, using the text in `spec/AugmentedChecks.tla` and the setups in `augment.py`. They close every non-equivalent gap found here, at under 2 s of TLC each.
3. **Delete or comment the two redundant guards** (`slot < EpochLength` in DoTask, `epoch < MaxEpochs` in AdvanceEpoch). They cannot affect any behaviour.
4. **Runner note.** TLC handles a constant-only invariant that is FALSE as a setup error: `The invariant of X is equal to FALSE`, exit 151, before any state is explored. It does not report a counterexample (exit 12). `scripts/11`'s predicate would therefore reject an expected-red campaign aimed at `RewardCorridor` or `CorrectionReserveFunded`. This affected 301 runs here (deviation D1).
5. **Rotation.** `RotatingEvaluatorAttraction.tla` can become an expected-red campaign, with R = 2 boundary as the canonical red. The README's "validator rotation" item could then cite the measured boundary: at most 1 seat per epoch of churn, plus 1 seat of headroom for mid-epoch churn.

No pull request or issue was opened upstream.

## Method

- **Pre-registration** (commit `3be0516`, before any graded run): `PREREG.md`, `prereg.json`, `plan.json` (all 756 planned runs with expected verdicts, computed by `plan.py` from closed forms), the mutants (`gen_mutants.py`, seed 47), the rotation module, and `prereg.sha256`. One timing run of the unmodified green configuration and a parse check of the rotation module happened before the freeze. They are disclosed in `prereg.json`.
- **TLC settings** follow the README for every run: 1 worker, 768 MiB heap, a 300 s timeout and a fresh metadata directory. The slowest run took 5.2 s. Tools: TLA+ Tools 2.0 (build 2026-12-03, git `5073dc5`) and OpenJDK 21.0.13.1. Labs' 11 runner was pointed at the same jar.
- **Independent cross-check.** `xcheck/bfs.py` is written from the TLA+ text and shares no code with TLC. It enumerates the full reachable graph, checks invariants per state and shortest counterexamples, asserts the graph is acyclic, and decides `<>[]Full` on fair-terminal states. It covers every planned run. Mutants are not cross-checked.
- **Logs.** `results/tlc/` holds every planned run, `results/mut/` and `results/census/` the mutants, `results/augment/` amendment A1, and `results/chain/` the published scripts. JVM banner lines are removed, and temp paths are replaced with `<tmp>`.

### Deviations

- **D1.** 301 margin runs predicted to be red with exit 12 were red with the predicted property but exit 151 (constant-level invariant; see Adoption 4). They are graded on verdict and property.
- **D2.** H4: 4 of my 72 rotation predictions were wrong (above).
- **D3.** A1 is post-hoc. Its zero-margin setup was first mis-set (k = 450), then corrected.
- **D4.** The backlog entry suggested offering the scripts upstream. That was not done.

## Reproduce

```bash
# simulator at 101c31e (shallow), its venv with requirements.txt
python3 run.py --sim SIM --jar tla2tools.jar --python SIM_VENV/bin/python   # about 18 min on 2 cores
python3 -I xcheck/bfs.py --sim SIM                                           # < 1 s
python3 grade.py
python3 augment.py --sim SIM --jar tla2tools.jar && python3 grade.py         # post-hoc A1
python3 -I verify.py                                                         # 24/24, from the kept logs only
sha256sum -c MANIFEST.sha256
```

`verify.py` is stdlib-only. It re-derives every verdict, mismatch list, kill count, cross-check agreement and the pre-registration hashes from the logs, with its own parser.

## Limitations

- **Finite scopes.** 5 seats, 2 or 3 epochs, the README's fee constants. The results are TLC theorems for these scopes, not for every population size. The paper the model serves is not public, so constants cannot be traced past the README.
- **The margin map varies only the four environment constants the README fixes.** It does not vary epoch length, threshold or turnover. The grid is coarse except along the 60 exact scans.
- **Mutation operators are syntactic, one point at a time, and limited to the transition system.** Properties and the generated kernel were not mutated (the kernel has its own drift test). A1 was designed after seeing the survivors, so its 100% does not measure the suite's power. It is a proposal.
- **Rotation is my model, not Labs'.** It uses worst-case nondeterministic seats and arrivals, with no stake weighting and no probabilities. A probabilistic churn model could be much kinder than this worst case.
- **The cross-check is independent code from the same author.** It agrees on verdicts and counts, but it would share any misreading of the TLA+ text.
- **This tests the formal layer only.** It does not touch the simulator's fee accounting or Solidity.

## Files

| Path | What |
|---|---|
| `PREREG.md`, `prereg.json`, `plan.py`, `plan.json`, `prereg.sha256` | pre-registration |
| `gen_mutants.py`, `mutants/` | mutant generator (seed 47), census and graded sample |
| `spec/RotatingEvaluatorAttraction.tla` | rotation extension (pre-registered) |
| `spec/AugmentedChecks.tla`, `augment.py` | post-hoc A1 checks |
| `run.py`, `grade.py` | TLC runner, grader |
| `xcheck/bfs.py` | independent Python checker |
| `verify.py` | stdlib re-derivation from logs |
| `results/` | logs, `results.json`, `margin_runs.csv`, `margin_frontier.csv`, `mutants.csv`, `margin_map.svg`, `xcheck.json`, `augment.json`, `run_log.txt` |
| `MANIFEST.sha256` | hashes of every file |
