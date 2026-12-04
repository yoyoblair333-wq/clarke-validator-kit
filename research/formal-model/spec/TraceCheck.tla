------------------------------- MODULE TraceCheck -------------------------------
(* Replays one observed status sequence through the model. TLC explores    *)
(* only the behaviours whose visible status changes match the sequence     *)
(* T. If some behaviour consumes all of T, the invariant TraceNotDone is    *)
(* violated: the model ACCEPTS the sequence. If TLC finishes with no error, *)
(* no behaviour of the model produces it: the model REJECTS it.            *)
EXTENDS OptimisticDemocracy, Sequences

CONSTANTS
    T,             \* observed labels, e.g. <<"PENDING", "PROPOSING", ...>>
    AppealLabels,  \* TRUE (chain events): appeals are visible as "APPEAL" and appeal phases
                   \* as APPEAL_*; FALSE (Studio logs): appeal phases show as COMMITTING/REVEALING
    Timed          \* TRUE: every window tick is visible as "TICK"

VARIABLES i, lastObs

Label(s) ==
    CASE s = "Pending" -> "PENDING"
      [] s = "Proposing" -> "PROPOSING"
      [] s = "Committing" -> "COMMITTING"
      [] s = "LeaderRevealing" -> ""              \* not reported by either source
      [] s = "Revealing" -> "REVEALING"
      [] s = "AppealCommitting" -> IF AppealLabels THEN "APPEAL_COMMITTING" ELSE "COMMITTING"
      [] s = "AppealRevealing" -> IF AppealLabels THEN "APPEAL_REVEALING" ELSE "REVEALING"
      [] s = "Accepted" -> "ACCEPTED"
      [] s = "ValidatorsTimeout" -> "VALIDATORS_TIMEOUT"
      [] s = "LeaderTimeout" -> "LEADER_TIMEOUT"
      [] s = "Undetermined" -> "UNDETERMINED"
      [] s = "Finalized" -> "FINALIZED"
      [] s = "Canceled" -> "CANCELED"

TInit == Init /\ i = 1 /\ lastObs = "PENDING" /\ T[1] = "PENDING"

IsTick == st' = st /\ win' < win

TNext ==
    /\ Next
    /\ IF AppealLabels /\ appeals' > appeals
         THEN \* an appeal is an observed event (AppealStarted) followed by the new status
              /\ i + 2 <= Len(T) /\ T[i + 1] = "APPEAL" /\ T[i + 2] = Label(st')
              /\ i' = i + 2 /\ lastObs' = Label(st')
       ELSE IF Timed /\ IsTick
         THEN /\ i < Len(T) /\ T[i + 1] = "TICK"
              /\ i' = i + 1 /\ lastObs' = "TICK"
       ELSE LET o == Label(st') IN
            IF o = "" \/ o = lastObs
              THEN UNCHANGED <<i, lastObs>>
              ELSE /\ i < Len(T) /\ T[i + 1] = o
                   /\ i' = i + 1 /\ lastObs' = o

TSpec == TInit /\ [][TNext]_<<vars, i, lastObs>>

TraceNotDone == i < Len(T)
=============================================================================
