---------------------------- MODULE Part3Voided ----------------------------
(***************************************************************************)
(* Independent model of the Optimistic Democracy transaction lifecycle,   *)
(* written only from the text of "Layered Formal Verification of the      *)
(* Optimistic Democracy Protocol" (GenLayerLabs Research, Aug 2026,       *)
(* genlayerlabs/research @ 9ffae92), sections 2, 4.3, 5 and Appendix A.   *)
(* Modelling choices the text leaves open are numbered M1..M13 in         *)
(* ../prereg.json and are cited inline.                                    *)
(*                                                                         *)
(* One transaction. Validators are 1..N. Leader 0 means "no leader"       *)
(* (appeal rounds have none).                                              *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS N,            \* number of validators
          NormalSize,   \* committee size of round 0 and normal successors
          AppealSize,   \* jury size of a validator-appeal round
          MaxRound,     \* last round index
          HangMode,     \* "inline" | "sweep" | "race"     (M9)
          RevealAppeal, \* TRUE: validator appeal allowed from Revealing (M7)
          Round0Fixed,  \* TRUE: symmetry reduction D2 (round-0 committee 1..NormalSize, leader 1)
          Tribunals     \* FALSE: no deterministic-violation reveals (scope A2, deviation D4)

V      == 1..N
R      == 0..MaxRound
None   == "none"
Votes  == {"none", "agree", "disagree", "det"}

\* M1: the 14 stored statuses
Statuses == {"Pending", "Activated", "Proposing", "Committing",
             "LeaderRevealing", "Revealing", "Accepted", "Undetermined",
             "LeaderTimeout", "ValidatorsTimeout", "AppealCommitting",
             "AppealRevealing", "Finalized", "Canceled"}
Decided  == {"Accepted", "Undetermined", "LeaderTimeout", "ValidatorsTimeout"}
Terminal == {"Finalized", "Canceled"}
Results  == {"none", "MajorityAgree", "Timeout", "NoMajority", "LeaderTimeout"}
AppealFrom == IF RevealAppeal
                THEN {"Accepted", "ValidatorsTimeout", "Revealing"}
                ELSE {"Accepted", "ValidatorsTimeout"}

VARIABLES status, prev, round, rtype, leader, cmt, commits, votes,
          result, flag, restoredBy, voidedBy, slashed, reduced,
          tribunal, finals

vars == <<status, prev, round, rtype, leader, cmt, commits, votes,
          result, flag, restoredBy, voidedBy, slashed, reduced,
          tribunal, finals>>

Q(n)          == (n \div 2) + 1                       \* M5: realized-size quorum
Revealed(r)   == {v \in V : votes[r][v] # "none"}
Count(r, x)   == Cardinality({v \in cmt[r] : votes[r][v] = x})
Seated(k)     == UNION {cmt[i] : i \in 0..k}
Unconsumed    == V \ Seated(round)                    \* M2
Committees(k) == {C \in SUBSET V : Cardinality(C) = k}
EmptyVotes    == [v \in V |-> "none"]

Init ==
  /\ status = "Pending"      /\ prev = None        /\ round = 0
  /\ rtype = [r \in R |-> None]
  /\ leader = [r \in R |-> 0]
  /\ cmt = [r \in R |-> {}]
  /\ commits = [r \in R |-> {}]
  /\ votes = [r \in R |-> EmptyVotes]
  /\ result = "none"         /\ flag = FALSE
  /\ restoredBy = None       /\ voidedBy = None
  /\ slashed = {}            /\ reduced = FALSE
  /\ tribunal = None         /\ finals = {}

Ghosts == <<restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

\* ---------------- normal flow ----------------
Activate == /\ status = "Pending" /\ status' = "Activated"
            /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes,
                           result, flag, restoredBy, voidedBy, slashed,
                           reduced, tribunal, finals>>

Cancel == /\ status = "Pending" /\ status' = "Canceled"
          /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes,
                         result, flag, restoredBy, voidedBy, slashed,
                         reduced, tribunal, finals>>

\* M2, M3: round 0 committee with its leader
StartRound0(l, C) ==
  /\ status = "Activated" /\ l \in C
  /\ Round0Fixed => (C = 1..NormalSize /\ l = 1)
  /\ status' = "Proposing"
  /\ rtype' = [rtype EXCEPT ![0] = "normal"]
  /\ leader' = [leader EXCEPT ![0] = l]
  /\ cmt' = [cmt EXCEPT ![0] = C]
  /\ UNCHANGED <<prev, round, commits, votes, result, flag, restoredBy,
                 voidedBy, slashed, reduced, tribunal, finals>>

Propose ==   \* M3: proposing records the leader's commit
  /\ status = "Proposing" /\ status' = "Committing"
  /\ commits' = [commits EXCEPT ![round] = @ \cup {leader[round]}]
  /\ UNCHANGED <<prev, round, rtype, leader, cmt, votes, result, flag,
                 restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

LeaderIdle ==   \* M3
  /\ status \in {"Proposing", "LeaderRevealing"}
  /\ status' = "LeaderTimeout" /\ result' = "LeaderTimeout"
  /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes, flag,
                 restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

Commit(v) ==
  /\ status \in {"Committing", "AppealCommitting"}
  /\ v \in cmt[round] \ commits[round]
  /\ commits' = [commits EXCEPT ![round] = @ \cup {v}]
  /\ UNCHANGED <<status, prev, round, rtype, leader, cmt, votes, result, flag,
                 restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

CloseCommit ==   \* M4: commit deadline, any time
  /\ status = "Committing" /\ status' = "LeaderRevealing"
  /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes, result,
                 flag, restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

LeaderReveal ==   \* M4
  /\ status = "LeaderRevealing" /\ status' = "Revealing"
  /\ votes' = [votes EXCEPT ![round][leader[round]] = "agree"]
  /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, result, flag,
                 restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

Reveal(v, x) ==   \* M5, M6
  /\ status = "Revealing" /\ rtype[round] = "normal"
  /\ v \in commits[round] /\ votes[round][v] = "none"
  /\ x \in (IF Tribunals THEN {"agree", "disagree", "det"} ELSE {"agree", "disagree"})
  /\ votes' = [votes EXCEPT ![round][v] = x]
  /\ tribunal' = IF x = "det" THEN "open" ELSE tribunal
  /\ UNCHANGED <<status, prev, round, rtype, leader, cmt, commits, result,
                 flag, restoredBy, voidedBy, slashed, reduced, finals>>

Decide ==   \* M5: reveal deadline, any time
  LET n == Cardinality(cmt[round])
      a == Count(round, "agree")
      t == n - Cardinality(Revealed(round) \cap cmt[round])
  IN /\ status = "Revealing"
     /\ IF a >= Q(n) THEN status' = "Accepted" /\ result' = "MajorityAgree"
        ELSE IF t >= Q(n) THEN status' = "ValidatorsTimeout" /\ result' = "Timeout"
        ELSE status' = "Undetermined" /\ result' = "NoMajority"
     /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes, flag,
                    restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

\* New normal round (leader appeal or successful validator appeal): fresh ballots.
NewNormal(l, C) ==
  /\ round' = round + 1
  /\ rtype' = [rtype EXCEPT ![round + 1] = "normal"]
  /\ leader' = [leader EXCEPT ![round + 1] = l]
  /\ cmt' = [cmt EXCEPT ![round + 1] = C]
  /\ status' = "Proposing" /\ prev' = None /\ result' = "none"
  /\ flag' = FALSE /\ restoredBy' = None /\ reduced' = FALSE
  /\ UNCHANGED <<commits, votes>>

LeaderAppeal(l, C) ==   \* M7
  /\ status \in {"Undetermined", "LeaderTimeout"} /\ round < MaxRound
  /\ l \in C
  /\ NewNormal(l, C)
  /\ UNCHANGED <<voidedBy, slashed, tribunal, finals>>

\* ---------------- validator appeals ----------------
ValidatorAppeal(C) ==   \* M2, M7 (D1: room for a successor round)
  /\ status \in AppealFrom /\ round + 2 <= MaxRound
  /\ C \subseteq Unconsumed
  /\ round' = round + 1
  /\ rtype' = [rtype EXCEPT ![round + 1] = "appeal"]
  /\ cmt' = [cmt EXCEPT ![round + 1] = C]
  /\ status' = "AppealCommitting" /\ prev' = status
  /\ flag' = FALSE /\ restoredBy' = None /\ reduced' = FALSE
  /\ UNCHANGED <<leader, commits, votes, result, voidedBy, slashed, tribunal,
                 finals>>

AppealCloseCommit ==   \* M8
  /\ status = "AppealCommitting" /\ commits[round] = cmt[round]
  /\ status' = "AppealRevealing"
  /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes, result,
                 flag, restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

AppealReveal(v, x) ==   \* M8
  /\ status = "AppealRevealing"
  /\ v \in commits[round] /\ votes[round][v] = "none"
  /\ x \in {"agree", "disagree"}
  /\ votes' = [votes EXCEPT ![round][v] = x]
  /\ UNCHANGED <<status, prev, round, rtype, leader, cmt, commits, result,
                 flag, restoredBy, voidedBy, slashed, reduced, tribunal, finals>>

AppealFail ==   \* M8: pre-existing appeal-failure restore path
  /\ status = "AppealRevealing"
  /\ Count(round, "agree") >= Q(Cardinality(cmt[round]))
  /\ status' = prev /\ prev' = None
  /\ flag' = TRUE /\ restoredBy' = "fail"
  /\ UNCHANGED <<round, rtype, leader, cmt, commits, votes, result,
                 voidedBy, slashed, reduced, tribunal, finals>>

AppealSucceed(l, C) ==   \* M8
  /\ status = "AppealRevealing"
  /\ Count(round, "agree") < Q(Cardinality(cmt[round]))
  /\ l \in C
  /\ NewNormal(l, C)
  /\ UNCHANGED <<voidedBy, slashed, tribunal, finals>>

\* ---------------- the hanging appeal round (Finding 5.1) ----------------
Hanging == status = "AppealCommitting" /\ commits[round] # cmt[round]

InlineHang ==   \* pre-hotfix behaviour, vote-submission path (M9)
  /\ HangMode \in {"inline", "race"} /\ Hanging
  /\ status' = "Undetermined" /\ result' = "NoMajority" /\ prev' = None
  /\ voidedBy' = "inline"
  /\ UNCHANGED <<round, rtype, leader, cmt, commits, votes, flag, restoredBy,
                 slashed, reduced, tribunal, finals>>

SweepHang ==    \* post-hotfix idleness sweep (M9)
  /\ HangMode \in {"sweep", "race"} /\ Hanging
  /\ status' = prev /\ prev' = None
  /\ slashed' = slashed \cup (cmt[round] \ commits[round])
  /\ reduced' = TRUE /\ flag' = TRUE
  /\ restoredBy' = "sweep" /\ voidedBy' = "sweep"
  /\ UNCHANGED <<round, rtype, leader, cmt, commits, votes, result, tribunal,
                 finals>>

\* ---------------- end of life ----------------
Finalize ==   \* M10
  /\ status \in Decided /\ tribunal # "open"
  /\ status' = "Finalized" /\ finals' = finals \cup {result}
  /\ UNCHANGED <<prev, round, rtype, leader, cmt, commits, votes, result,
                 flag, restoredBy, voidedBy, slashed, reduced, tribunal>>

TribunalResolve ==   \* M6
  /\ tribunal = "open" /\ tribunal' = "resolved"
  /\ UNCHANGED <<status, prev, round, rtype, leader, cmt, commits, votes,
                 result, flag, restoredBy, voidedBy, slashed, reduced, finals>>

Done == status \in Terminal /\ UNCHANGED vars

Next ==
  \/ Activate \/ Cancel
  \/ \E C \in Committees(NormalSize), l \in V : StartRound0(l, C)
  \/ Propose \/ LeaderIdle \/ CloseCommit \/ LeaderReveal \/ Decide
  \/ \E v \in V : Commit(v)
  \/ \E v \in V, x \in Votes : Reveal(v, x)
  \/ \E C \in Committees(NormalSize), l \in V : LeaderAppeal(l, C)
  \/ \E C \in Committees(AppealSize) : ValidatorAppeal(C)
  \/ AppealCloseCommit
  \/ \E v \in V, x \in Votes : AppealReveal(v, x)
  \/ AppealFail
  \/ \E C \in Committees(NormalSize), l \in V : AppealSucceed(l, C)
  \/ InlineHang \/ SweepHang
  \/ Finalize \/ TribunalResolve
  \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

\* =================== properties (Appendix A) ===================
TypeOK ==
  /\ status \in Statuses /\ prev \in Statuses \cup {None}
  /\ round \in R
  /\ rtype \in [R -> {None, "normal", "appeal"}]
  /\ leader \in [R -> 0..N]
  /\ cmt \in [R -> SUBSET V] /\ commits \in [R -> SUBSET V]
  /\ votes \in [R -> [V -> Votes]]
  /\ result \in Results /\ flag \in BOOLEAN
  /\ restoredBy \in {None, "fail", "sweep"}
  /\ voidedBy \in {None, "inline", "sweep"}
  /\ slashed \in SUBSET V /\ reduced \in BOOLEAN
  /\ tribunal \in {None, "open", "resolved"}
  /\ finals \in SUBSET Results

CR1 == \A r \in R : Revealed(r) \subseteq commits[r]

LeaderCommitted == leader[round] \in V /\ leader[round] \in commits[round]
LeaderRevealedCur == leader[round] \in V /\ votes[round][leader[round]] # "none"

CR2  == status \in {"Committing", "LeaderRevealing", "Revealing"} => LeaderCommitted
CR2x == /\ status \in {"Committing", "LeaderRevealing"} => LeaderCommitted
        /\ (status = "Revealing" /\ ~flag) => LeaderCommitted

CR3 == \A r \in R : (rtype[r] = "normal" /\ Revealed(r) # {})
                      => (leader[r] \in V /\ leader[r] \in Revealed(r))

S1 == status = "Finalized" => result # "none"
S2 == Cardinality(finals) <= 1
S3  == status = "Revealing" => LeaderRevealedCur
S3x == (status = "Revealing" /\ ~flag) => LeaderRevealedCur
S4 == \A r \in R :
        /\ rtype[r] = "normal" => Cardinality(cmt[r]) = NormalSize
        /\ rtype[r] = "appeal" => Cardinality(cmt[r]) = AppealSize
        /\ rtype[r] = None => (cmt[r] = {} /\ commits[r] = {} /\ votes[r] = EmptyVotes)
S5  == (status = "Accepted" /\ result = "MajorityAgree")
         => Count(round, "agree") >= Q(Cardinality(cmt[round]))
S5x == (status = "Accepted" /\ result = "MajorityAgree" /\ ~flag)
         => Count(round, "agree") >= Q(Cardinality(cmt[round]))

\* Attributed forms used for the hotfix runs: violated only by a state the
\* idleness-sweep revert produced.
CR2s == restoredBy = "sweep" => CR2
S3s  == restoredBy = "sweep" => S3
S5s  == restoredBy = "sweep" => S5
\* D5: the same, restricted to a voided round with a nonempty (partial) commit set
CR2p == (restoredBy = "sweep" /\ commits[round] # {}) => CR2
S5p  == (restoredBy = "sweep" /\ commits[round] # {}) => S5

\* S6, current target: successor rounds reset ballots, identities may be reused.
S6State == \A r \in R : commits[r] \subseteq cmt[r] /\ Revealed(r) \subseteq commits[r]
S6Step  == [][ round' # round =>
                 /\ commits'[round'] = {} /\ votes'[round'] = EmptyVotes
                 /\ \A i \in 0..round : commits'[i] = commits[i] /\ votes'[i] = votes[i]
             ]_vars
\* Older fresh-identity formulation; its violation is also the reuse witness.
S6old == \A r \in 1..MaxRound :
           rtype[r] = "normal" => cmt[r] \cap Seated(r - 1) = {}

TribunalIsolation == [][ tribunal' # tribunal => status' = status ]_vars

\* Finding 5.1 witnesses
RaceBothEnabled == Hanging => (ENABLED SweepHang /\ ENABLED InlineHang)
HangOutcomes == [][ (Hanging /\ status' # "AppealCommitting") =>
                      \/ /\ status' = prev /\ slashed' = slashed \cup (cmt[round] \ commits[round])
                         /\ slashed' # slashed /\ result' = result
                      \/ /\ status' = "Undetermined" /\ slashed' = slashed ]_vars
NoSweepOutcome  == voidedBy # "sweep"
NoInlineOutcome == voidedBy # "inline"
NoHanging       == ~Hanging

L1 == <>(status \in Terminal)
L2 == /\ (status \in {"AppealCommitting", "AppealRevealing"})
            ~> (status \notin {"AppealCommitting", "AppealRevealing"})
      /\ (tribunal = "open") ~> (tribunal = "resolved")
=============================================================================
