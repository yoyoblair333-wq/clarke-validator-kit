# Deviations from the pre-registration

The pre-registration (commit `fd329a1`, originally `ec5fdad` before the repository's author-metadata rewrite; see `COMMIT-ID-MAP.md` at the repository root) is unchanged: `PREREGISTRATION.sha256` still matches. Everything below was decided after TLC had run, and is labelled post hoc wherever it is reported.

## D1. P4 as written counts frozen time in terminal states (unpredicted violation in R01)

R01 stopped on P4. The trace (`data/timelines.md`, R01) designates the proposal Spam at wall 0 and then freezes the clock twice, 13 ticks apart. The rolling budget allows that, and the proposal "sits" in Spam for 14 ticks, so its per-state frozen count reaches 3 against a budget of 2. Spam has no window, so this is an artefact of how P4 was written rather than a window being stretched. It is still reported as R01's result. Prereg run R10 failed the same way (in Spam), so its pre-registered prediction is reported as confirmed only through the post-hoc companion X10.

Post hoc, `model/PostHoc.tla` adds `P4w` and `P4mw`: P4 and P4m restricted to the six states that have a deadline. PostHoc **extends** the frozen model and edits nothing in it.

## D2. The base scope is too large for the pre-registered disk limit

R03 (base scope, Horizon 14) passed 60 million distinct states and 4 GB of TLC state files in about 11 minutes and was stopped. Under the pre-registered fallback it was re-run at Horizon 12 (`R03.h12`) and passed the 3 GB limit at 43 million states. R09 hit the limit too. Runs R06, R12 and R15 use the same scope and were not started. Their record is in `data/tlc/stopped_runs.json`.

Two changes made the "holds" runs finish:

1. **Search restriction `NotDead`** (`PostHoc.tla`, used as `ACTION_CONSTRAINT`). It stops the search from taking any step out of a state from which the proposal can never change again: Defeated, Executed, Expired, Voided, Spam, Execution Failed without retry, and Vetoed once no override is left. Why this is sound for P1u, P1w, P1b, P2, P3, P5 and X1: Create is closed in a terminal state; with the incident re-check on, no open council action has a satisfiable guard there; and none of those properties reads a variable that can change after that point. It is **not** sound for the clock-only properties (P4, P4m, ClockBudget) in those states. That is why D1's P4w looks only at states with a deadline, and why ClockBudget results under NotDead cover clock histories only as long as the proposal is alive. When the re-check is off, a dead state with an open action is not cut.
2. **Scope S** (`posthoc.json`, `scope_S`): `Vote 1, LateExt 2, ReviewW 1, HardCap 1, Budget 1, Period 10, Horizon 12`, everything else as base. Every mechanism stays in: Risk Review, both freeze kinds, the hard cooldown, the rolling budget, override, retry, RaiseClass, late extension and all four council actions. Bounds are recomputed by the same formula: `UBound 9, WBound 10, P4Bound 1, P5Bound 2`. Here `UBound + Budget = Period`, so the single-window argument for `WBound` still holds.

Runs X01, X03, X06, X12 and X15 are the scope-S, `NotDead` versions of R01, R03, R06, R12 and R15. Prereg runs whose result was a violation were run as pre-registered, in the base scope, without either change.

## D3. R09 was designed so that it could not fail

With `LateExt = 1`, an extension moves vote end to at most now + 1. Because now is strictly before vote end, the deadline never moves, so the pre-registered prediction (a violation) could not come true. The run was also stopped at the disk limit. X09 repeats the question in scope S, where `LateExt = 2` makes each extension add one tick. It allows four extensions and checks against the bound computed for one. This prediction was written into `posthoc.json` before X09 ran.

## D4. Run-script fixes (the model is untouched)

- A TLC configuration file cannot hold `-1`. `SettleDelay = -1` (no keeper; R07, R08) is passed as `SettleDelay <- NegOne`, which is defined in `PostHoc.tla`. Those two runs therefore load PostHoc, which adds definitions only.
- Logs and traces are passed through `scripts/scrub_log.py`, which drops the JVM's environment banner and replaces absolute paths; nothing TLC reports about the search is changed.
- `run_tlc.py` gained `--plan` (post-hoc plan file), `--horizon` (the fallback), `ACTION_CONSTRAINT` support and a `module` field. Configuration files generated from `prereg.json` keep their original header.

## D5. Added runs

| run | purpose |
|---|---|
| X10, X11, XN2 | P4w / P4mw companions of R10, R11 and NC2, to show the violation inside a window with a deadline |
| X12b | X12 stopped on an unpredicted P4w violation (see RESULTS); X12b checks X12's other properties |
| XR | a trace for the retry exit predicted in R02 (R02's shortest trace used the override exit) |
| XC1–XC3 | small scopes (Horizon 4) for an exact state-count comparison with the Python transcription `scripts/twin.py` |
