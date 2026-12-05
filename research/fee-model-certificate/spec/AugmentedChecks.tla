---- MODULE AugmentedChecks ----
\* Post-hoc (not pre-registered) additions proposed after the mutation run:
\* extra properties over Labs' module, which is EXTENDED unchanged.
EXTENDS EndogenousEvaluatorAttraction

\* Liveness: every fair behaviour reaches the horizon (no hidden deadlock in
\* the population step).
HorizonReached == <>(epoch = MaxEpochs)

\* No task settles after the last epoch.
NoWorkAfterHorizon == epoch = MaxEpochs => slot = 0

\* Every epoch starts with empty counters and a zero running advantage.
FreshEpoch ==
    slot = 0 =>
        /\ epochAdvantage = 0
        /\ preservationTasks = 0
        /\ correctionTasks = 0
        /\ zeroSpreadTasks = 0

\* The population step follows the sign of the epoch payoff, stated
\* independently of PositivePopulationStep / NegativePopulationStep.
ResponseFollowsPayoff ==
    [][(slot = EpochLength /\ epoch' = epoch + 1) =>
        /\ (EpochNet < 0 => competent' <= competent)
        /\ (EpochNet > 0 => competent' >= competent)
        /\ (EpochNet = 0 => competent' = competent)
        /\ ((StrictPayoffResponse /\ EpochNet < 0 /\ competent > 0) => competent' < competent)
        /\ ((StrictPayoffResponse /\ EpochNet > 0 /\ competent < Population) => competent' > competent)
    ]_vars
====
