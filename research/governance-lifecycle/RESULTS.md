# Results, run by run

Every number here is re-derived by `verify.py` from the TLC logs in `data/tlc/` (`data/results.json` is their summary). "Pre" runs are pre-registered (`prereg.json`); "post" runs were added afterwards (`posthoc.json`, reasons in `PREREG_AMENDMENTS.md`). Scope S is the reduced scope of D2. For a violation, the distinct-state count is how far the breadth-first search had got when it found the shortest counterexample, not the size of the space.

## Runs

| run | plan | scope | checked | predicted | outcome | distinct states | trace |
|---|---|---|---|---|---|---:|---|
| R01 | pre | base | TypeOK, P1u, P1w, P2, P3a, P4, P5, ClockBudget | hold | **P4 violated (not predicted)**: an artefact of P4 counting time in a terminal state (D1) | 6,510,785 | R01 |
| R02 | pre | base | P1b | violation | P1b violated: override | 10,017 | R02 |
| R03 | pre | base | P1bStrict | hold | stopped at the disk limit (H 14: 60,476,012 states; H 12: 43,005,134) | — | — |
| R04 | pre | base | P3b | violation | P3b violated | 65,901 | R04 |
| R05 | pre | base | X1 | violation | X1 violated | 34,472 | R05 |
| R06 | pre | base | P3 | hold | not started (D2), see X06 | — | — |
| R07 | pre | base, no keeper | P5 | violation | P5 violated | 21,289 | R07 |
| R08 | pre | base, no keeper | P1u | violation | P1u violated | 315,029 | R08 |
| R09 | pre | base, 3 extensions | P1u | violation | stopped at the disk limit; the design could not fail (D3), see X09 | — | — |
| R10 | pre | Budget 1, Period 2 | P4 | violation | P4 violated, in Spam (artefact, D1), see X10 | 4,068 | R10 |
| R11 | pre | maintenance | P4m | violation | P4m violated | 764 | R11 |
| R12 | pre | maintenance | P4, P1u, P2, P3a, ClockBudget | hold | not started (D2), see X12 | — | — |
| R13 | pre | maintenance | P1w | violation | P1w violated | 1,985,900 | R13 |
| R14 | pre | no incident re-check | P2 | violation | P2 violated | 32,675 | R14 |
| **NC1** | pre | timelock removed | P3a | **must violate** | **P3a violated**: the control works | 9,484 | NC1 |
| **NC2** | pre | freeze unbounded | P4 | **must violate** | **P4 violated**: the control works | 394 | NC2 |
| R15 | pre | SettleDelay 0 | X1 | hold | not started (D2), see X15 | — | — |
| X01 | post | S, NotDead | TypeOK, P1u, P1w, P2, P3a, **P4w**, P5, ClockBudget | hold | **all hold** | **31,131,146** (complete, depth 34) | — |
| X03 | post | S, NotDead | P1bStrict | hold | **holds** | 31,131,146 (complete) | — |
| X06 | post | S, NotDead, no override | P3 | hold | **holds** | **1,483,166** (complete) | — |
| X09 | post | S, 4 extensions, bound for 1 | P1u | violation | P1u violated | 5,498,430 | X09 |
| X10 | post | S + Budget 1, Period 2 | P4w | violation | P4w violated, in Active | 6,247 | X10 |
| X11 | post | S, maintenance | P4mw | violation | P4mw violated, in Pending | 894 | X11 |
| X12 | post | S, NotDead, maintenance | P4w, P1u, P2, P3a, ClockBudget | hold | **P4w violated (not predicted)** | 1,779,465 | X12 |
| X12b | post | S, NotDead, maintenance | P1u, P2, P3a, ClockBudget | hold | stopped at the disk limit (H 12) and at the time limit (H 10: 26,220,039 states, no violation so far) | — | — |
| X15 | post | S, NotDead, SettleDelay 0 | X1 | hold | **X1 violated (not predicted)** | 16,773 | X15 |
| XN2 | post | S, freeze unbounded | P4w | violation | P4w violated, in Pending | 525 | XN2 |
| XR | post | S, no override | P1b | violation | P1b violated: retry | 37,623 | XR |
| XC1 | post | S, H 4 | TypeOK | hold | holds; Python transcription counts **818,172** = TLC | 818,172 | — |
| XC2 | post | S, H 4, every switch flipped | TypeOK | hold | holds; **3,593,960** = TLC | 3,593,960 | — |
| XC3 | post | S, H 4, no keeper, NotDead | TypeOK | hold | holds; **684,028** = TLC | 684,028 | — |

X01 and X03 explore the same graph (same constants, same restriction) and report the same count, as they should.

## The three unpredicted outcomes

1. **R01, P4 in a terminal state.** P4 was written over every state. In a terminal state like Spam a proposal can "sit" for longer than one budget period and collect two budgets of freeze. That says nothing about windows. P4w (states with a deadline) holds in scope S (X01).
2. **X12, P4w with maintenance.** The trace freezes the clock for one tick and starts maintenance. Eleven wall ticks later, with the proposal still in Pending and governance time still at 0, the budget period has rolled past the first freeze, so a second freeze fits. The window collects two freezes against a budget of one, because maintenance held it open across a budget period. Whether the contract's budget window is measured in wall time (as modelled, A-6) or in governance time decides this. This is question Q8.
3. **X15, X1 with an immediate settle.** The GLF vetoes at the first instant of the window, the veto is overridden at once, and the override goes straight to the timelock, so no unfrozen tick of the window ever passed. Part of this is the wording of X1, which does not count acting at the first instant as an opportunity. The other part is real and is question Q1: after an override that does not reopen the window, the GLF gets no new window.

## Properties at a glance

| property | holds (exhaustive, scope S) | fails, and what it needs |
|---|---|---|
| P1 bounded arrival (`P1u`, `P1w`) | X01: under a settle keeper (A-3) and at most one late extension (A-4), with freezes only | no keeper (R08); more extensions than the bound assumes (X09); maintenance (R13) |
| P1 absorption (`P1b`) | `P1bStrict` (X03): override and retry are the only exits | Vetoed is left by an override (R02); Execution Failed by a retry (XR) |
| P2 council actions in their state | X01, with the re-check A-5 | without it, a Risk Review approval executes after the proposal was voided (R14) |
| P3 timelock, no veto | `P3a` (X01); P3 in full without override (X06) | overridden vetoes execute (R04); timelock removed (NC1) |
| P4 freeze budget | `P4w` (X01), with every window shorter than the budget period and no maintenance | a window longer than the period (X10); maintenance (X11, R11); maintenance plus freezes (X12); unbounded freeze (NC2, XN2) |
| P5 Succeeded transient | X01, under a keeper | no keeper (R07) |
| X1 (exploratory) | — | a late settle skips the window (R05); an immediate override skips a new one (X15) |

**P5's cited premise.** The POC sentence "Succeeded is transient and can still fail at settle" (`governance.test.ts:78–79` @ `7267ca9`) is about the **election** state `ELECTION_STATE_NAMES[4]`. For a proposal the POC says only that Succeeded is left by `settle()` (`proposalNextAction(3)`). R07 shows that "transient" depends on someone calling it.

## Second derivations

- **Every counterexample replays.** All 19 traces (188 steps in total) are re-executed by `scripts/twin.py`, a separate Python transcription of the transition rules. Every step must be a successor it generates under the same action name, the violated property must be false on the last state, and every checked property must be true on all earlier states. 19/19 pass.
- **State counts agree exactly.** For XC1–XC3 the Python breadth-first enumeration and TLC count the same number of distinct states (818,172; 3,593,960; 684,028). XC2 turns on every switch the main runs leave off (maintenance, no re-check, no timelock, unbounded freeze), so those branches are covered too.
- **Bounds** for all configurations are recomputed in `verify.py` from the formula, independently of `run_tlc.py`.
