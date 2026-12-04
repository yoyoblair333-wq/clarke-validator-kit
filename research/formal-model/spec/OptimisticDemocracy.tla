-------------------------- MODULE OptimisticDemocracy --------------------------
(***************************************************************************)
(* A model of one GenLayer transaction going through Optimistic Democracy  *)
(* (Consensus v0.6 as documented in genlayer-docs @ 264e880, 2026-11-26).  *)
(*                                                                         *)
(* Every action carries a comment naming the source it comes from:         *)
(*   [D:page]  a statement on a docs.genlayer.com page                     *)
(*   [ABI]     the consensus ABI / enums in genlayer-js 2.2.0              *)
(*   [A#n]     an ASSUMPTION made because the docs are silent; listed in   *)
(*             the README, section "Assumptions".                          *)
(*                                                                         *)
(* Committee sizes are scaled down so TLC can explore every state: the     *)
(* first round seats N0 validators (docs: 5), a validator appeal seats     *)
(* N+2 fresh ones (docs: 7), and the next normal round seats 2N+1 (docs:   *)
(* 11), which is the docs' 5 -> 7 -> 11 schedule written as a rule.        *)
(* Validators are the numbers 1..n; 0 means "nobody".                      *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, TLC

CONSTANTS
    Validators,              \* the active validator set, 1..n
    N0,                      \* first-round committee size (docs: 5)
    Rotations,               \* funded leader rotations per proposal round
    Window,                  \* appeal window, in abstract ticks
    BanThreshold,            \* idleness strikes in an epoch that ban (docs: 3)
    MaxOutsideStrikes,       \* strikes collected on OTHER transactions (environment)
    LTAppealAddsFresh,       \* FALSE: docs (LeaderTimeout appeal keeps committee minus leader)
                             \* TRUE : GenLayer Studio code (adds one fresh validator)
    NoMajorityOverturns,     \* TRUE : a NO_MAJORITY appeal round overturns (Studio code)
                             \* FALSE: only a differing majority overturns
    LeaderAppealFreshWindow, \* TRUE : every decided outcome opens a full window [D:finality]
                             \* FALSE: a leader appeal's new decision keeps the time left
    ExcludeActivatorAlways,  \* TRUE : the activator can never lead, also after a rotation
                             \* FALSE: the docs say so for the initial leader choice only
    TrackStrikes,            \* FALSE switches strike bookkeeping off (smaller state space)
    MaxReplacements,         \* idle-committer replacements explored per transaction
    RecomputeViaPending      \* TRUE : an overturned decision re-enters Pending first (Studio)
                             \* FALSE: it goes straight to a new proposal round (docs diagram)

Undecided    == {"Pending", "Proposing", "Committing", "LeaderRevealing", "Revealing"}
AppealStates == {"AppealCommitting", "AppealRevealing"}
Decided      == {"Accepted", "ValidatorsTimeout", "LeaderTimeout", "Undetermined"}
Terminal     == {"Finalized", "Canceled"}
Status       == Undecided \cup AppealStates \cup Decided \cup Terminal

VARIABLES
    st,            \* stored transaction status [D:transaction-statuses]
    committee,     \* validators seated in the current round (the leader votes too)
    leader,        \* current leader (0 = none)
    activator,     \* activator chosen at activation (0 = none)
    todo,          \* committee members that have not committed yet this round
    idles,         \* how many members were left as not voted (no replacement available)
    vote,          \* committed votes as counts [a, d, t] = agree / disagree / timeout
    consumed,      \* every validator that has sat on any committee of this transaction
    usedLeaders,   \* every validator that has led this transaction
    rotLeft,       \* funded rotations left in this proposal round
    pid,           \* id of the latest proposal (receipt); 0 = none yet
    decision,      \* active decision: [out |-> outcome, pid |-> proposal id]
    orig,          \* during a validator appeal: the decision under appeal
    prevCommittee, \* during a validator appeal: the committee that made it
    prevLeader,    \* during a validator appeal: that committee's leader
    win,           \* appeal-window ticks left for the active decision
    keepWin,       \* window carried into the next decision after a leader appeal (-1 = none)
    strikes,       \* idleness strikes per validator in the current epoch
    outside,       \* strikes injected from other transactions so far
    rounds,        \* proposal rounds started (activation, rotation, appeal-induced)
    appeals,       \* appeals filed
    lastAgree,     \* agree votes behind the active decision
    lastSize,      \* committee size behind the active decision
    finalDecision, \* decision recorded at finalization
    repl           \* idle committers replaced so far

vars == <<st, committee, leader, activator, todo, idles, vote, consumed,
          usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader, win,
          keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize, finalDecision,
          repl>>

-----------------------------------------------------------------------------
NoDecision == [out |-> "none", pid |-> 0]
NoVotes    == [a |-> 0, d |-> 0, t |-> 0]
SetsOfSize(S, k) == {X \in SUBSET S : Cardinality(X) = k}
Min(S) == CHOOSE x \in S : \A y \in S : x <= y
(* The k lowest-numbered members of S. Used only where the candidates are *)
(* interchangeable, so picking the lowest-numbered ones loses no behaviour *)
(* (a hand-made symmetry reduction; README "Reductions").                  *)
Lowest(S, k) == CHOOSE X \in SetsOfSize(S, k) : \A x \in X, y \in S \ X : x < y

Banned    == {v \in Validators : strikes[v] >= BanThreshold}
Fresh     == Validators \ (consumed \cup Banned)
Seats     == Cardinality(committee)
Done == committee \ todo
Highest(S, k) == S \ Lowest(S, Cardinality(S) - k)
(* Votes are free choices, so who cast which vote does not affect the      *)
(* tally. Reveals are not interleaved one by one: the tally picks how many *)
(* of each committed vote were revealed before the deadline, and the       *)
(* non-revealers are the highest-numbered committed members (reduction).   *)
NRev(R) == R.a + R.d + R.t
NonRevealers(R) == Highest(Done, (Cardinality(Done) - idles) - NRev(R))
Partials == {r \in [a: 0..vote.a, d: 0..vote.d, t: 0..vote.t] : TRUE}

Strike(S) == IF TrackStrikes
               THEN [v \in Validators |-> IF v \in S THEN strikes[v] + 1 ELSE strikes[v]]
               ELSE strikes

LeaderCandidates(C) ==
    IF ExcludeActivatorAlways THEN C \ (usedLeaders \cup {activator}) ELSE C \ usedLeaders

(* Reset of the per-round voting variables. *)
FreshRound(C) == /\ todo' = C /\ idles' = 0 /\ vote' = NoVotes

-----------------------------------------------------------------------------
Init ==
    /\ st = "Pending"
    /\ committee = {} /\ leader = 0 /\ activator = 0
    /\ todo = {} /\ idles = 0 /\ vote = NoVotes
    /\ consumed = {} /\ usedLeaders = {} /\ rotLeft = Rotations /\ pid = 0
    /\ decision = NoDecision /\ orig = NoDecision /\ prevCommittee = {} /\ prevLeader = 0
    /\ win = 0 /\ keepWin = -1
    /\ strikes = [v \in Validators |-> 0] /\ outside = 0
    /\ rounds = 0 /\ appeals = 0 /\ lastAgree = 0 /\ lastSize = 0
    /\ finalDecision = NoDecision
    /\ repl = 0

-----------------------------------------------------------------------------
(* Pending -> Proposing. [D:how-genlayer-works s2] The activator is drawn  *)
(* uniformly from the active set; a stake-weighted committee and its       *)
(* leader are selected; the activator is excluded from leader selection    *)
(* when it is in the committee. Banned validators are not selectable       *)
(* [D:slashing]. Stake weights are not modelled (A#1).                     *)
Activate ==
    /\ st = "Pending"
    /\ committee = {}
    /\ Cardinality(Validators \ Banned) >= N0
    /\ LET C == Lowest(Validators \ Banned, N0)
           Out == (Validators \ Banned) \ C IN
       \* All validators are alike before activation, so it is enough to try
       \* one activator inside the committee and one outside it (reduction).
       \E a \in (IF Cardinality(C) > 1 THEN {Min(C \ {Min(C)})} ELSE {})
                \cup (IF Out = {} THEN {} ELSE {Min(Out)}) :
         \E l \in {Min(C)} :
           /\ activator' = a /\ committee' = C /\ leader' = l
           /\ consumed' = C /\ usedLeaders' = {l} /\ FreshRound(C)
    /\ st' = "Proposing"
    /\ rounds' = rounds + 1
    /\ UNCHANGED <<rotLeft, pid, decision, orig, prevCommittee, prevLeader, win, keepWin,
                   strikes, outside, appeals, lastAgree, lastSize, finalDecision>>

(* Re-activation of a transaction sent back for recomputation, used only  *)
(* when RecomputeViaPending holds: the committee is already chosen (A#15). *)
Reactivate ==
    /\ st = "Pending"
    /\ committee # {}
    /\ st' = "Proposing"
    /\ UNCHANGED <<committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader,
                   win, keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize,
                   finalDecision>>

(* Pending -> Canceled: "cancel or expire" [D:transaction-execution];       *)
(* ActivationInsufficientValidators is an ABI resolution source (A#2).     *)
Cancel ==
    /\ st = "Pending"
    /\ st' = "Canceled"
    /\ UNCHANGED <<committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader,
                   win, keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize,
                   finalDecision>>

-----------------------------------------------------------------------------
(* Entering a decided outcome opens the appeal window [D:finality]. After  *)
(* a leader appeal the window is either fresh or the time left (A#9).      *)
Decide(out, agree) ==
    /\ st' = out
    /\ decision' = [out |-> out, pid |-> pid]
    /\ win' = IF keepWin >= 0 /\ ~LeaderAppealFreshWindow THEN keepWin ELSE Window
    /\ keepWin' = -1
    /\ lastAgree' = agree
    /\ lastSize' = Seats
    /\ FreshRound({})

(* New proposal round in the same committee with a new leader.             *)
(* [D:how-genlayer-works s5] "rotates the leader and starts another        *)
(* proposal round". The new leader is a committee member that has not led  *)
(* this transaction yet (A#3).                                             *)
RotateTo(l) ==
    /\ leader' = l
    /\ usedLeaders' = usedLeaders \cup {l}
    /\ rotLeft' = rotLeft - 1
    /\ st' = "Proposing"
    /\ rounds' = rounds + 1
    /\ FreshRound(committee)

CanRotate == rotLeft > 0 /\ LeaderCandidates(committee \ {leader}) # {}

(* Leader submits its receipt. [D:transaction-execution "Proposal"]        *)
Propose ==
    /\ st = "Proposing"
    /\ pid' = pid + 1
    /\ st' = "Committing"
    /\ FreshRound(committee)
    /\ UNCHANGED <<committee, leader, activator, consumed, usedLeaders, rotLeft, decision,
                   orig, prevCommittee, prevLeader, win, keepWin, strikes, outside, rounds,
                   appeals, lastAgree, lastSize, finalDecision>>

(* The leader reports it could not finish within its allowance.           *)
(* [D:optimistic-democracy "Possible decisions": LeaderTimeout]            *)
LeaderReportsTimeout ==
    /\ st = "Proposing"
    /\ Decide("LeaderTimeout", 0)
    /\ UNCHANGED <<committee, leader, activator, consumed, usedLeaders, rotLeft, pid, orig,
                   prevCommittee, prevLeader, strikes, outside, rounds, appeals,
                   finalDecision>>

(* Idle leader (ProposalHanging, LeaderRevealHanging): a permissionless     *)
(* timeout rotates it when funded rotations remain [D:transaction-execution]*)
(* and records idleness [D:slashing]. With none left the round ends in     *)
(* LeaderTimeout (A#4).                                                    *)
LeaderIdle ==
    /\ st \in {"Proposing", "LeaderRevealing"}
    /\ strikes' = Strike({leader})
    /\ IF CanRotate
         THEN /\ \E l \in LeaderCandidates(committee \ {leader}) : RotateTo(l)
              /\ UNCHANGED <<pid, decision, win, keepWin, lastAgree, lastSize>>
         ELSE /\ Decide("LeaderTimeout", 0)
              /\ UNCHANGED <<leader, usedLeaders, rotLeft, rounds, pid>>
    /\ UNCHANGED <<committee, activator, consumed, orig, prevCommittee, prevLeader,
                   outside, appeals, finalDecision>>

-----------------------------------------------------------------------------
(* Commit-reveal [D:optimistic-democracy "One consensus round"]. Members   *)
(* commit in id order (reduction). A vote is a free choice: the model does *)
(* not assume honest validators (A#5).                                     *)
Commit(v) ==
    /\ st \in {"Committing", "AppealCommitting"}
    /\ todo # {} /\ v = Min(todo)
    /\ todo' = todo \ {v}
    /\ \E x \in {"a", "d", "t"} : vote' = [vote EXCEPT ![x] = @ + 1]
    /\ UNCHANGED <<st, committee, leader, activator, idles, consumed, usedLeaders,
                   rotLeft, pid, decision, orig, prevCommittee, prevLeader, win, keepWin,
                   strikes, outside, rounds, appeals, lastAgree, lastSize, finalDecision>>

(* CommitHanging: an idle member is replaced by a validator new to this    *)
(* transaction (TransactionIdleValidatorReplaced) or, if none is left,     *)
(* stays as not voted (TransactionIdleValidatorReplacementFailed) [ABI].   *)
(* Either way it gets a strike [D:slashing] (A#6). An idle leader in the   *)
(* commit phase is replaced as a member and its replacement leads (A#6).   *)
CommitIdle(v) ==
    /\ st \in {"Committing", "AppealCommitting"}
    /\ todo # {} /\ v = Min(todo)
    /\ strikes' = Strike({v})
    /\ IF Fresh # {} /\ repl < MaxReplacements
         THEN LET f == Min(Fresh) IN
              /\ repl' = repl + 1
              /\ committee' = (committee \ {v}) \cup {f}
              /\ todo' = (todo \ {v}) \cup {f}
              /\ consumed' = consumed \cup {f}
              /\ leader' = IF v = leader THEN f ELSE leader
              /\ usedLeaders' = IF v = leader THEN usedLeaders \cup {f} ELSE usedLeaders
              /\ idles' = idles
         ELSE /\ todo' = todo \ {v}
              /\ idles' = idles + 1
              /\ UNCHANGED <<committee, consumed, leader, usedLeaders, repl>>
    /\ UNCHANGED <<st, activator, vote, rotLeft, pid, decision, orig, prevCommittee,
                   prevLeader, win, keepWin, outside, rounds, appeals, lastAgree, lastSize,
                   finalDecision>>

(* Normal rounds go to LeaderRevealing [D:transaction-statuses code 13];   *)
(* appeal rounds have no leader and go straight to AppealRevealing (A#7).  *)
AllCommitted ==
    /\ st \in {"Committing", "AppealCommitting"}
    /\ todo = {}
    /\ st' = IF st = "Committing" THEN "LeaderRevealing" ELSE "AppealRevealing"
    /\ UNCHANGED <<committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader, win,
                   keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize,
                   finalDecision>>

LeaderReveal ==
    /\ st = "LeaderRevealing"
    /\ st' = "Revealing"
    /\ UNCHANGED <<committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader, win,
                   keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize,
                   finalDecision>>

-----------------------------------------------------------------------------
(* Tally on FullReveal or RevealDeadline [ABI resolution sources]: the     *)
(* deadline may pass before everyone reveals. Majority = strictly more     *)
(* than half of the seats (A#8). Committed-but-unrevealed members get a    *)
(* strike [D:slashing].                                                    *)
MajAgree(R)    == 2 * R.a > Seats
MajTimeout(R)  == 2 * R.t > Seats
MajDisagree(R) == 2 * R.d > Seats

TallyNormal ==
    /\ st = "Revealing"
    /\ \E R \in Partials :
        /\ strikes' = Strike(NonRevealers(R))
        /\ CASE MajAgree(R) ->
                  /\ Decide("Accepted", R.a)
                  /\ UNCHANGED <<leader, usedLeaders, rotLeft, rounds>>
            [] ~MajAgree(R) /\ MajTimeout(R) ->
                  /\ Decide("ValidatorsTimeout", R.a)
                  /\ UNCHANGED <<leader, usedLeaders, rotLeft, rounds>>
            [] OTHER ->   \* disagree majority or no majority [D:how-genlayer-works s5]
                  IF CanRotate
                    THEN /\ \E l \in LeaderCandidates(committee \ {leader}) : RotateTo(l)
                         /\ UNCHANGED <<decision, win, keepWin, lastAgree, lastSize>>
                    ELSE /\ Decide("Undetermined", R.a)
                         /\ UNCHANGED <<leader, usedLeaders, rotLeft, rounds>>
    /\ UNCHANGED <<committee, activator, consumed, pid, orig, prevCommittee, prevLeader,
                   outside, appeals, finalDecision>>

(* Validator-appeal tally [D:appeal-process]. Same majority as the         *)
(* original: the appeal fails and the original decision stands, its window *)
(* resumed, not restarted; any reduction is not modelled (A#10).           *)
(* Different: the transaction returns for recomputation in a larger normal *)
(* round, the original committee minus its leader plus the appeal          *)
(* committee (5 + 7 - 1 = 11 in the docs) (A#11), funded by the appellant  *)
(* (A#12).                                                                 *)
AppealOutcome(R) ==
    IF MajAgree(R) THEN "Accepted"
    ELSE IF MajTimeout(R) THEN "ValidatorsTimeout"
    ELSE IF MajDisagree(R) THEN "Disagree"
    ELSE "NoMajority"

Upheld(R) == \/ AppealOutcome(R) = orig.out
             \/ (AppealOutcome(R) = "NoMajority" /\ ~NoMajorityOverturns)

TallyAppeal ==
    /\ st = "AppealRevealing"
    /\ \E R \in Partials :
       /\ strikes' = Strike(NonRevealers(R))
       /\ IF Upheld(R)
         THEN /\ st' = orig.out
              /\ decision' = orig
              /\ committee' = prevCommittee
              /\ leader' = prevLeader
              /\ FreshRound({})
              /\ UNCHANGED <<usedLeaders, rotLeft, rounds>>
         ELSE LET NC == (prevCommittee \ {prevLeader}) \cup committee IN
              /\ \E l \in LeaderCandidates(NC) :
                   leader' = l /\ usedLeaders' = usedLeaders \cup {l}
              /\ committee' = NC
              /\ st' = IF RecomputeViaPending THEN "Pending" ELSE "Proposing"
              /\ decision' = NoDecision
              /\ rotLeft' = Rotations
              /\ rounds' = rounds + 1
              /\ FreshRound(NC)
    /\ orig' = NoDecision /\ prevCommittee' = {} /\ prevLeader' = 0
    /\ UNCHANGED <<activator, consumed, pid, win, keepWin, outside, appeals, lastAgree,
                   lastSize, finalDecision>>

-----------------------------------------------------------------------------
(* Appeals, only while the window is open [D:appeal-process].              *)

(* Validator appeal on Accepted or ValidatorsTimeout: an entirely fresh    *)
(* committee of N+2; no new leader, no new proposal. If too few fresh      *)
(* validators remain the round is not permitted (A#13).                    *)
ValidatorAppeal ==
    /\ st \in {"Accepted", "ValidatorsTimeout"}
    /\ win > 0
    /\ Cardinality(Fresh) >= Seats + 2
    /\ LET AC == Lowest(Fresh, Seats + 2) IN
         /\ committee' = AC /\ consumed' = consumed \cup AC /\ FreshRound(AC)
    /\ prevCommittee' = committee /\ prevLeader' = leader /\ orig' = decision
    /\ st' = "AppealCommitting"
    /\ appeals' = appeals + 1
    /\ UNCHANGED <<leader, activator, usedLeaders, rotLeft, pid, decision, win, keepWin,
                   strikes, outside, rounds, lastAgree, lastSize, finalDecision>>

(* Leader appeal on Undetermined: drop the previous leader, carry the rest, *)
(* add fresh validators up to the next normal size 2N+1 [D:appeal-process]. *)
LeaderAppealUndetermined ==
    /\ st = "Undetermined"
    /\ win > 0
    /\ LET carry == committee \ {leader}
           need  == (2 * Seats + 1) - Cardinality(carry) IN
       /\ Cardinality(Fresh) >= need
       /\ LET NC == carry \cup Lowest(Fresh, need) IN
          \E l \in LeaderCandidates(NC) :
            /\ committee' = NC /\ consumed' = consumed \cup NC /\ FreshRound(NC)
            /\ leader' = l /\ usedLeaders' = usedLeaders \cup {l}
    /\ st' = "Proposing" /\ decision' = NoDecision /\ keepWin' = win
    /\ rotLeft' = Rotations /\ rounds' = rounds + 1 /\ appeals' = appeals + 1
    /\ UNCHANGED <<activator, pid, orig, prevCommittee, prevLeader, win, strikes, outside,
                   lastAgree, lastSize, finalDecision>>

(* Leader appeal on LeaderTimeout: keep the committee, remove the timed-out *)
(* leader, pick a new leader from the remaining members [D:appeal-process]. *)
(* Studio's code adds one fresh validator back instead (LTAppealAddsFresh). *)
LeaderAppealTimeout ==
    /\ st = "LeaderTimeout"
    /\ win > 0
    /\ (LTAppealAddsFresh => Fresh # {})
    /\ LET NC == (committee \ {leader}) \cup
                 (IF LTAppealAddsFresh THEN Lowest(Fresh, 1) ELSE {}) IN
       \E l \in LeaderCandidates(NC) :
         /\ committee' = NC /\ consumed' = consumed \cup NC /\ FreshRound(NC)
         /\ leader' = l /\ usedLeaders' = usedLeaders \cup {l}
    /\ st' = "Proposing" /\ decision' = NoDecision /\ keepWin' = win
    /\ rotLeft' = Rotations /\ rounds' = rounds + 1 /\ appeals' = appeals + 1
    /\ UNCHANGED <<activator, pid, orig, prevCommittee, prevLeader, win, strikes, outside,
                   lastAgree, lastSize, finalDecision>>

-----------------------------------------------------------------------------
(* Time and finality. The window counts down only in a decided state, so   *)
(* it is paused during appeal voting [D:appeal-process]. Anyone may        *)
(* finalize once it has elapsed [D:finality; network-keeper-roles].        *)
Tick ==
    /\ st \in Decided /\ win > 0
    /\ win' = win - 1
    /\ UNCHANGED <<st, committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader,
                   keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize,
                   finalDecision>>

Finalize ==
    /\ st \in Decided /\ win = 0
    /\ st' = "Finalized"
    /\ finalDecision' = decision
    /\ UNCHANGED <<committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader, win,
                   keepWin, strikes, outside, rounds, appeals, lastAgree, lastSize>>

(* Strikes a validator collects on other transactions in the same epoch    *)
(* (environment). [D:slashing] three strikes in an epoch ban it.           *)
OutsideStrike(v) ==
    /\ outside < MaxOutsideStrikes
    /\ st \notin Terminal
    /\ outside' = outside + 1
    /\ strikes' = [strikes EXCEPT ![v] = @ + 1]
    /\ UNCHANGED <<st, committee, leader, activator, todo, idles, vote, consumed,
                   usedLeaders, rotLeft, pid, decision, orig, prevCommittee, prevLeader, win,
                   keepWin, rounds, appeals, lastAgree, lastSize, finalDecision>>

-----------------------------------------------------------------------------
(* repl changes only in CommitIdle; every other action leaves it alone.   *)
KeepRepl(A) == A /\ repl' = repl

Appeal == ValidatorAppeal \/ LeaderAppealUndetermined \/ LeaderAppealTimeout

Protocol0 ==
    \/ Activate \/ Reactivate \/ Propose \/ LeaderReportsTimeout \/ LeaderIdle
    \/ \E v \in Validators : Commit(v)
    \/ AllCommitted \/ LeaderReveal \/ TallyNormal \/ TallyAppeal
    \/ Tick \/ Finalize
Protocol == KeepRepl(Protocol0) \/ \E v \in Validators : CommitIdle(v)

Next ==
    \/ \E v \in Validators : CommitIdle(v)
    \/ KeepRepl(Protocol0)
    \/ KeepRepl(Cancel)
    \/ KeepRepl(Appeal)
    \/ KeepRepl(\E v \in Validators : OutsideStrike(v))

(* Fairness: phase deadlines always pass eventually and someone always     *)
(* sends the permissionless timeout and finalize calls (keeper assumption, *)
(* A#14). Appeals, cancellation and outside strikes are never forced.      *)
Fair(A) == WF_vars(A /\ repl' = repl)
Fairness ==
    /\ Fair(Activate) /\ Fair(Reactivate)
    /\ Fair(Propose \/ LeaderReportsTimeout \/ LeaderIdle)
    /\ WF_vars(((\E v \in Validators : Commit(v)) /\ repl' = repl) \/ (\E v \in Validators : CommitIdle(v)))
    /\ Fair(AllCommitted) /\ Fair(LeaderReveal \/ LeaderIdle)
    /\ Fair(TallyNormal) /\ Fair(TallyAppeal)
    /\ Fair(Tick) /\ Fair(Finalize)

Spec == Init /\ [][Next]_vars /\ Fairness

(* The same protocol, but nobody is obliged to call finalize.              *)
SpecNoFinalizer == Init /\ [][Next]_vars
    /\ Fair(Activate) /\ Fair(Reactivate)
    /\ Fair(Propose \/ LeaderReportsTimeout \/ LeaderIdle)
    /\ WF_vars(((\E v \in Validators : Commit(v)) /\ repl' = repl) \/ (\E v \in Validators : CommitIdle(v)))
    /\ Fair(AllCommitted) /\ Fair(LeaderReveal \/ LeaderIdle)
    /\ Fair(TallyNormal) /\ Fair(TallyAppeal) /\ Fair(Tick)
=============================================================================
