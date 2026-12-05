---- MODULE RotatingEvaluatorAttraction ----
\* Validator-rotation extension of Labs' EndogenousEvaluatorAttraction
\* (genlayer-fee-distribution-simulator @ 101c31e, formal/tla). Labs' module is
\* EXTENDED unchanged: every fee-side definition (TaskSpread, DoTask, EpochNet,
\* GoodBasin, BoundaryMarginRealized, the green constants) is theirs.
\*
\* What is added: exogenous seat rotation. Up to RotationPerEpoch seats per
\* epoch leave and are replaced by newcomers. Which seats leave (competent or
\* not) and what newcomers are (competent or not) is left nondeterministic, so
\* TLC checks the worst case. Two timings:
\*   "boundary": replacement happens atomically with the epoch step, after the
\*               adoption response (the population never sits mid-rotation);
\*   "anytime":  one seat at a time, at any slot of an open epoch, so tasks can
\*               settle while the population is temporarily smaller.
\* With RotationPerEpoch = 0 this module has the same behaviours as Labs'
\* Spec (control C-R0 checks the state count is identical).

EXTENDS EndogenousEvaluatorAttraction

CONSTANTS RotationPerEpoch, RotationTiming

VARIABLE rotated

ASSUME
    /\ RotationPerEpoch \in 0..Population
    /\ RotationTiming \in {"boundary", "anytime"}

rvars == <<vars, rotated>>

\* The set of adoption outcomes Labs' AdvanceEpoch allows (restated as a set
\* from PositivePopulationStep / NegativePopulationStep, same branches).
AdoptSet ==
    IF EpochNet > 0
    THEN IF competent = Population
         THEN {Population}
         ELSE IF StrictPayoffResponse
              THEN (competent + 1)..Min(Population, competent + TurnoverBound)
              ELSE competent..Min(Population, competent + TurnoverBound)
    ELSE IF EpochNet < 0
         THEN IF competent = 0
              THEN {0}
              ELSE IF StrictPayoffResponse
                   THEN Max(0, competent - TurnoverBound)..(competent - 1)
                   ELSE Max(0, competent - TurnoverBound)..competent
         ELSE {competent}

BoundaryBudget == IF RotationTiming = "boundary" THEN RotationPerEpoch ELSE 0

RInit == Init /\ rotated = 0

RSomeTask == SomeTask /\ UNCHANGED rotated

\* d competent seats and e other seats leave; a of the d + e newcomers are
\* competent.
RAdvanceEpoch ==
    /\ epoch < MaxEpochs
    /\ slot = EpochLength
    /\ \E x \in AdoptSet:
         \E d \in 0..BoundaryBudget:
           \E e \in 0..BoundaryBudget:
             \E a \in 0..BoundaryBudget:
               /\ d + e <= BoundaryBudget
               /\ a <= d + e
               /\ d <= x
               /\ e <= Population - x
               /\ competent' = x - d + a
    /\ slot' = 0
    /\ epoch' = epoch + 1
    /\ preservationTasks' = 0
    /\ correctionTasks' = 0
    /\ zeroSpreadTasks' = 0
    /\ epochAdvantage' = 0
    /\ rotated' = 0

Rotate ==
    /\ RotationTiming = "anytime"
    /\ epoch < MaxEpochs
    /\ rotated < RotationPerEpoch
    /\ \E d \in {0, 1}: \E a \in {0, 1}:
         /\ (d = 1 => competent >= 1)
         /\ (d = 0 => competent < Population)
         /\ competent' = competent - d + a
    /\ rotated' = rotated + 1
    /\ UNCHANGED <<slot, epoch, preservationTasks, correctionTasks,
                   zeroSpreadTasks, epochAdvantage>>

RNext == RSomeTask \/ RAdvanceEpoch \/ Rotate

\* Fairness exactly as Labs' Spec: tasks and epoch steps are fair; rotation is
\* never forced (it is an adversary option, not an obligation).
RSpec ==
    /\ RInit
    /\ [][RNext]_rvars
    /\ WF_rvars(RSomeTask)
    /\ WF_rvars(RAdvanceEpoch)

RTypeOK == TypeOK /\ rotated \in 0..RotationPerEpoch

\* Rotation properties (P1 and P3 reuse Labs' definitions unchanged).
\* P1 GoodBasin                     -- the basin is never left, in any state.
\* P2 EpochFloor                    -- at the start of every epoch (before any
\*                                     rotation in it) competence is at least
\*                                     its initial level.
\* P3 BoundaryMarginRealized        -- an epoch that ends in the basin realised
\*                                     at least the guaranteed margin.
\* P4 EventuallyStableFullCompetence -- Labs' convergence property.
EpochFloor == (slot = 0 /\ rotated = 0) => competent >= InitialCompetent

====
