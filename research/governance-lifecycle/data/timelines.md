# Counterexample traces as timelines

Rendered by `scripts/timeline.py` from the TLC traces in `data/tlc/`. Times are model ticks:
one tick stands for one unit of the shortest window (see PREREGISTRATION.md, A-14). "Governance time"
is the clock the contracts measure windows in; it stops during a freeze or maintenance. Wall time does not.

## NC1: P3a

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3→4, governance time 3→4: 1 tick of wall time passes (state: Succeeded).
- wall 4, governance time 4: Someone calls settle(), but the veto window (vote end 3 + veto window) has already closed, so the proposal goes straight to Queued.
- wall 4, governance time 4: Someone calls execute(); the operations run: Executed.
- **P3 fails: the proposal executed without passing through the timelock.**

## NC2: P4

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: The governance clock is frozen (soft freeze) with no cap and no budget (this control removes both).
- wall 0→3, governance time 0→0: 3 ticks of wall time pass, all with the clock stopped (state: Pending).
- **P4 fails: the time frozen while the proposal sat in one state exceeds the freeze budget.**

## R01: P4

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: A council member creates a DesignateSpam action against this proposal while it is Pending.
- wall 0, governance time 0: The council reaches threshold and executes its DesignateSpam action while the proposal is Pending: the proposal is designated Spam.
- wall 0, governance time 0: The governance clock is frozen (hard freeze); it is due to end at wall time 2.
- wall 0→13, governance time 0→11: 13 ticks of wall time pass, 2 of them with the clock stopped (state: Spam).
- wall 13, governance time 11: The governance clock is frozen (hard freeze); it is due to end at wall time 14.
- wall 13→14, governance time 11→11: 1 tick of wall time passes, all with the clock stopped (state: Spam).
- **P4 fails: the time frozen while the proposal sat in one state exceeds the freeze budget.**

## R02: P1b

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3, governance time 3: Someone calls settle(). The proposal enters the Veto Window, which closes at governance time 4.
- wall 3, governance time 3: The GLF veto signer vetoes the proposal (ground 1 of the veto grounds used).
- wall 3, governance time 3: The veto is overridden (overrideVeto, reached through a Veto Override proposal). The proposal gets a fresh Veto Window, deadline 4.
- **P1 (absorption) fails: a proposal that had reached a terminal state has left it.**

## R04: P3b

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3, governance time 3: Someone calls settle(). The proposal enters the Veto Window, which closes at governance time 4.
- wall 3, governance time 3: The GLF veto signer vetoes the proposal (ground 1 of the veto grounds used).
- wall 3, governance time 3: The veto is overridden (overrideVeto, reached through a Veto Override proposal). The proposal moves to Timelock, ETA 4.
- wall 3→4, governance time 3→4: 1 tick of wall time passes (state: Timelock).
- wall 4, governance time 4: The timelock ends; the proposal is Queued. Execution deadline: governance time 5.
- wall 4, governance time 4: Someone calls execute(); the operations run: Executed.
- **P3 fails: the proposal executed although it had been vetoed.**

## R05: X1

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3→4, governance time 3→4: 1 tick of wall time passes (state: Succeeded).
- wall 4, governance time 4: Someone calls settle(), but the veto window (vote end 3 + veto window) has already closed, so the proposal goes straight to Timelock (ETA 5).
- wall 4→5, governance time 4→5: 1 tick of wall time passes (state: Timelock).
- wall 5, governance time 5: The timelock ends; the proposal is Queued. Execution deadline: governance time 6.
- wall 5, governance time 5: Someone calls execute(); the operations run: Executed.
- **X1 fails: the proposal executed although the GLF never had an open, unfrozen moment of veto window.**

## R07: P5

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3→7, governance time 3→7: 4 ticks of wall time pass (state: Succeeded).
- **P5 fails: the proposal has stayed in Succeeded for longer than the bound allows.**

## R08: P1u

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3→11, governance time 3→11: 8 ticks of wall time pass (state: Succeeded).
- **P1 fails: the proposal is still not in a terminal state after more governance time than the bound allows.**

## R10: P4

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: A council member creates a DesignateSpam action against this proposal while it is Pending.
- wall 0, governance time 0: The governance clock is frozen (soft freeze); it is due to end at wall time 1.
- wall 0, governance time 0: The council reaches threshold and executes its DesignateSpam action while the proposal is Pending: the proposal is designated Spam.
- wall 0→3, governance time 0→2: 3 ticks of wall time pass, 1 of them with the clock stopped (state: Spam).
- wall 3, governance time 2: The governance clock is frozen (hard freeze); it is due to end at wall time 4.
- wall 3→4, governance time 2→2: 1 tick of wall time passes, all with the clock stopped (state: Spam).
- **P4 fails: the time frozen while the proposal sat in one state exceeds the freeze budget.**

## R11: P4m

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: The voting-power ledger begins maintenance: governance time stops.
- wall 0→3, governance time 0→0: 3 ticks of wall time pass, all with the clock stopped (state: Pending).
- **P4 (with maintenance) fails: the time the clock was stopped inside one state exceeds the freeze budget.**

## R13: P1w

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: The voting-power ledger begins maintenance: governance time stops.
- wall 0→13, governance time 0→0: 13 ticks of wall time pass, all with the clock stopped (state: Pending).
- **P1 fails: the proposal is still not in a terminal state after more wall time than the bound allows.**

## R14: P2

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 3.
- wall 1→3, governance time 1→3: 2 ticks of wall time pass (state: Active).
- wall 3, governance time 3: Voting closes at governance time 3: the proposal is Succeeded.
- wall 3→4, governance time 3→4: 1 tick of wall time passes (state: Succeeded).
- wall 4, governance time 4: Someone calls settle(), but the veto window (vote end 3 + veto window) has already closed, so the proposal goes straight to Timelock (ETA 5).
- wall 4, governance time 4: A council member creates a RiskReview action against this proposal while it is Timelock.
- wall 4, governance time 4: The proposal is voided mechanically (ProposalVoided with mechanical = true).
- wall 4, governance time 4: The council reaches threshold and executes its RiskReview action while the proposal is Voided: the approval is recorded but nothing else changes.
- **P2 fails: a council action took effect while the proposal was in a state the action does not require.**

## X09: P1u

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: A council member creates a RaiseClass action against this proposal while it is Pending.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: The council reaches threshold and executes its RaiseClass action while the proposal is Pending: the class is raised (Risk Review now not required) and preparation restarts, ending at 2.
- wall 1→2, governance time 1→2: 1 tick of wall time passes (state: Pending).
- wall 2, governance time 2: Preparation ends; voting opens. Vote end is governance time 3.
- wall 2, governance time 2: A vote lands inside the late-quorum window; vote end moves from 3 to 4.
- wall 2→3, governance time 2→3: 1 tick of wall time passes (state: Active).
- wall 3, governance time 3: A vote lands inside the late-quorum window; vote end moves from 4 to 5.
- wall 3→4, governance time 3→4: 1 tick of wall time passes (state: Active).
- wall 4, governance time 4: A vote lands inside the late-quorum window; vote end moves from 5 to 6.
- wall 4→5, governance time 4→5: 1 tick of wall time passes (state: Active).
- wall 5, governance time 5: A vote lands inside the late-quorum window; vote end moves from 6 to 7.
- wall 5→7, governance time 5→7: 2 ticks of wall time pass (state: Active).
- wall 7, governance time 7: Voting closes at governance time 7: the proposal is Succeeded.
- wall 7→8, governance time 7→8: 1 tick of wall time passes (state: Succeeded).
- wall 8, governance time 8: Someone calls settle(), but the veto window (vote end 7 + veto window) has already closed, so the proposal goes straight to Timelock (ETA 9).
- wall 8→9, governance time 8→9: 1 tick of wall time passes (state: Timelock).
- wall 9, governance time 9: The timelock ends; the proposal is Queued. Execution deadline: governance time 10.
- wall 9→10, governance time 9→10: 1 tick of wall time passes (state: Queued).
- **P1 fails: the proposal is still not in a terminal state after more governance time than the bound allows.**

## X10: P4w

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 4.
- wall 1, governance time 1: The governance clock is frozen (hard freeze); it is due to end at wall time 2.
- wall 1→4, governance time 1→3: 3 ticks of wall time pass, 1 of them with the clock stopped (state: Active).
- wall 4, governance time 3: The governance clock is frozen (hard freeze); it is due to end at wall time 5.
- wall 4→5, governance time 3→3: 1 tick of wall time passes, all with the clock stopped (state: Active).
- **P4 fails: the time frozen inside one window with a deadline exceeds the freeze budget.**

## X11: P4mw

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: The voting-power ledger begins maintenance: governance time stops.
- wall 0→3, governance time 0→0: 3 ticks of wall time pass, all with the clock stopped (state: Pending).
- **P4 (with maintenance) fails: the time the clock was stopped inside one window with a deadline exceeds the freeze budget.**

## X12: P4w

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: The governance clock is frozen (hard freeze); it is due to end at wall time 1.
- wall 0, governance time 0: The voting-power ledger begins maintenance: governance time stops.
- wall 0→11, governance time 0→0: 11 ticks of wall time pass, all with the clock stopped (state: Pending).
- wall 11, governance time 0: The governance clock is frozen (hard freeze); it is due to end at wall time 12.
- wall 11→12, governance time 0→0: 1 tick of wall time passes, all with the clock stopped (state: Pending).
- **P4 fails: the time frozen inside one window with a deadline exceeds the freeze budget.**

## X15: X1

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 2.
- wall 1→2, governance time 1→2: 1 tick of wall time passes (state: Active).
- wall 2, governance time 2: Voting closes at governance time 2: the proposal is Succeeded.
- wall 2, governance time 2: Someone calls settle(). The proposal enters the Veto Window, which closes at governance time 3.
- wall 2, governance time 2: The GLF veto signer vetoes the proposal (ground 1 of the veto grounds used).
- wall 2, governance time 2: The veto is overridden (overrideVeto, reached through a Veto Override proposal). The proposal moves to Timelock, ETA 3.
- wall 2→3, governance time 2→3: 1 tick of wall time passes (state: Timelock).
- wall 3, governance time 3: The timelock ends; the proposal is Queued. Execution deadline: governance time 4.
- wall 3, governance time 3: Someone calls execute(); the operations run: Executed.
- **X1 fails: the proposal executed although the GLF never had an open, unfrozen moment of veto window.**

## XN2: P4w

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is not allowed.
- wall 0, governance time 0: The governance clock is frozen (hard freeze) with no cap and no budget (this control removes both).
- wall 0→3, governance time 0→0: 3 ticks of wall time pass, all with the clock stopped (state: Pending).
- **P4 fails: the time frozen inside one window with a deadline exceeds the freeze budget.**

## XR: P1b

- **Start** (wall 0, governance time 0). A proposal is created in Pending. Its class does not require Risk Review; retry after a failed execution is allowed.
- wall 0→1, governance time 0→1: 1 tick of wall time passes (state: Pending).
- wall 1, governance time 1: Preparation ends; voting opens. Vote end is governance time 2.
- wall 1→2, governance time 1→2: 1 tick of wall time passes (state: Active).
- wall 2, governance time 2: Voting closes at governance time 2: the proposal is Succeeded.
- wall 2→3, governance time 2→3: 1 tick of wall time passes (state: Succeeded).
- wall 3, governance time 3: Someone calls settle(), but the veto window (vote end 2 + veto window) has already closed, so the proposal goes straight to Timelock (ETA 4).
- wall 3→4, governance time 3→4: 1 tick of wall time passes (state: Timelock).
- wall 4, governance time 4: The timelock ends; the proposal is Queued. Execution deadline: governance time 5.
- wall 4, governance time 4: Someone calls execute(); the operation batch fails inside the call and the failure is caught: the proposal is Execution Failed.
- wall 4, governance time 4: Someone calls execute(); the operation batch fails inside the call and the failure is caught: the proposal is Queued.
- **P1 (absorption) fails: a proposal that had reached a terminal state has left it.**
