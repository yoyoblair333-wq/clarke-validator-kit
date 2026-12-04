---------------------------------- MODULE MC ----------------------------------
(* Properties checked against OptimisticDemocracy. Which configuration      *)
(* checks which property, and the results: ../results/ and the README.      *)
EXTENDS OptimisticDemocracy

CONSTANTS RoundBound, AppealBound

NormalVoting == {"Committing", "LeaderRevealing", "Revealing"}

TypeOK ==
    /\ st \in Status
    /\ committee \subseteq Validators
    /\ todo \subseteq committee /\ idles \in 0..Cardinality(committee)
    /\ usedLeaders \subseteq consumed
    /\ win \in 0..Window
    /\ decision.out \in Decided \cup {"none"}
    /\ vote.a + vote.d + vote.t + idles + Cardinality(todo) <= Cardinality(committee)

\* ---- invariants (state predicates) ----
\* No non-terminal state in which no protocol action (timeouts included) can fire.
P00_NeverStuck == st \notin Terminal => ENABLED Protocol
P01_LeaderInCommittee == st \in ({"Proposing"} \cup NormalVoting) => leader \in committee
P02_ActivatorNeverLeads == st \in ({"Proposing"} \cup NormalVoting) => leader # activator
P03_LeaderNotAlsoVoter == st \in NormalVoting => leader \notin committee
P04_OddVotingSet == st \in NormalVoting => Cardinality(committee) % 2 = 1
P05_AcceptQuorumFloor == st = "Accepted" => lastAgree >= (N0 \div 2) + 1
P06_BoundedRounds == rounds <= RoundBound
P07_BoundedAppeals == appeals <= AppealBound
P08_FinalHasDecision == st = "Finalized" => finalDecision.out \in Decided
P09_DecidedHasDecision == st \in Decided => decision.out = st
P10_AppealHasSubject == st \in AppealStates => orig.out \in {"Accepted", "ValidatorsTimeout"}
P11_AppealCommitteeDisjoint == st \in AppealStates => committee \cap prevCommittee = {}

\* ---- action properties ----
A01_FinalIsStable == [][st = "Finalized" =>
        (st' = "Finalized" /\ finalDecision' = finalDecision /\ decision' = decision)]_vars
A02_NoAppealAfterFinality == [][(st \in Terminal) => appeals' = appeals]_vars
A03_NoAppealAfterWindow == [][(appeals' > appeals) => (st \in Decided /\ win > 0)]_vars
A04_WindowPausedDuringAppeal == [][(st \in AppealStates) => win' = win]_vars
A05_AppealCommitteeFresh == [][(st \notin AppealStates /\ st' \in AppealStates)
        => committee' \cap consumed = {}]_vars
A06_NewLeaderNeverLedBefore == [][(leader' # leader /\ leader' # 0 /\ st' = "Proposing")
        => leader' \notin usedLeaders]_vars
A07_NoBannedValidatorSeated == [][(st' \notin Decided)
        => \A v \in committee' \ committee : strikes[v] < BanThreshold]_vars
A08_BannedValidatorNeverVotes == [][\A v \in Validators :
        (st' \in {"Committing", "AppealCommitting"} /\ v \in todo /\ v \notin todo'
            /\ v \in committee' /\ idles' = idles)
            => strikes[v] < BanThreshold]_vars
A12_BannedNeverBecomesLeader == [][(leader' # leader /\ leader' # 0) => leader' \notin Banned]_vars
A09_FinalizeOnlyAfterWindow == [][(st' = "Finalized" /\ st # "Finalized") => win = 0]_vars
A10_FailedAppealKeepsDecision == [][(st \in AppealStates /\ st' \in Decided) =>
        decision' = decision]_vars
A11_FullWindowPerDecision == [][(st \notin Decided /\ st' \in Decided /\ st \notin AppealStates)
        => win' = Window]_vars

\* ---- liveness ----
L01_EveryTransactionTerminates == <>(st \in Terminal)
L02_DecidedLeadsToTerminal == (st \in Decided) ~> (st \in Terminal)
=============================================================================
