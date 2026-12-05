-------------------------------- MODULE PostHoc --------------------------------
(* Added after the first TLC runs (see PREREG_AMENDMENTS.md). Extends the     *)
(* frozen model without changing it: one search restriction and two          *)
(* properties restricted to states that have a deadline.                     *)
EXTENDS GovLifecycle

NegOne == -1                    \* a TLC configuration file cannot hold a negative number

(* A state from which the proposal can never change again. From here only the *)
(* clock moves; no council action can take effect (Create is closed in a       *)
(* terminal state and every guard of an open action needs a live state), and   *)
(* no property except the clock-only ones (P4, P4m, ClockBudget) can change.   *)
Dead == /\ term
        /\ \/ st \in {"Defeated", "Executed", "Expired", "Voided", "Spam"}
           \/ st = "ExecFailed" /\ ~retry
           \/ st = "Vetoed" /\ (~WithOverride \/ ovr >= MaxOverride \/ grounds >= NumGrounds)
        /\ (IncidentRecheck \/ ca = NoAct)
NotDead == ~Dead                \* used as ACTION_CONSTRAINT: no step is taken out of a Dead state

Windowed == {"Pending", "Active", "VetoWindow", "RiskReview", "Timelock", "Queued"}
P4w  == st \in Windowed => phFrz <= P4Bound     \* P4 on states that have a deadline
P4mw == st \in Windowed => phStop <= P4Bound    \* P4m on states that have a deadline
=============================================================================
