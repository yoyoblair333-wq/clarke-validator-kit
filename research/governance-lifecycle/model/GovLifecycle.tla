------------------------------ MODULE GovLifecycle ------------------------------
(***************************************************************************)
(* One Clarke governance proposal, the Security Council actions that act  *)
(* on it, and the governance clock (freeze, freeze budget, maintenance).   *)
(*                                                                         *)
(* Sources (pinned):                                                       *)
(*   [ABI]  genlayer-networks @ f1f0c92, clarke/abi/governance/ (13 files, *)
(*          release genlayer-consensus @ 02d00d1). Names, types, errors.   *)
(*   [POC]  genlayer-consensus-governance @ 7267ca9 (UI code + comments).  *)
(*   [RM]   the POC README at the same commit.                             *)
(*   [A-n]  an assumption: neither the ABI nor the POC states it. Listed   *)
(*          with its reason in PREREGISTRATION.md.                         *)
(* The contract source is private. Every guard below carries its source.  *)
(* Where the sources are silent the model allows BOTH behaviours (an       *)
(* over-approximation), so a property that holds here holds for either     *)
(* reading, and a violation names the reading it needs.                    *)
(*                                                                         *)
(* Time. `t` is the governance clock: unfrozen seconds since creation      *)
(* [POC lib/governance.ts:615-620, ProposalPage.tsx "Approval offsets are  *)
(* unfrozen seconds from creation"]. `w` is wall time. A freeze or         *)
(* maintenance stops `t` but not `w` [POC CouncilPage maintenance note].   *)
(* One tick = one unit of the smallest window; constants are scaled down.  *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS
  Prep, Vote, LQW, LateExt, MaxLateExt,      \* proposalRules: preparation, votingPeriod, lateQuorumWindow [ABI]
  VetoW, VetoExtW, ReviewW, TL, ExecW,        \* vetoWindow, extendedVetoWindow, reviewWindow, classTimelock, executionWindow [ABI]
  SettleDelay,      \* [A-3] a keeper settles within this many unfrozen ticks of vote end; -1 = no keeper
  MaxClass,         \* classes above the initial one that RaiseClass may move to [ABI NotStricter]
  NumGrounds,       \* veto grounds; a ground is never reused [ABI GroundAlreadyUsed(uint8); POC VETO_GROUNDS has 4]
  MaxOverride,      \* overrideVeto calls allowed in scope [ABI overrideVeto, postVote.overrideCount]
  SoftCap, HardCap, Budget, Period, HardCooldown,  \* GovernanceClock SOFT_CAP, HARD_CAP, WINDOW_BUDGET, (period: [A-6]), HARD_COOLDOWN
  FreezeBounded,    \* FALSE only in negative control NC2
  WithMaint,        \* model begin/endMaintenance as a clock stop [POC maintenance note; A-7]
  WithTimelock,     \* FALSE only in negative control NC1
  IncidentRecheck,  \* [A-5] executeAction re-checks a RiskReview action's incident (ABI IncidentMismatch)
  WithOverride,     \* include overrideVeto
  Horizon,          \* wall-time scope of the search
  UBound, WBound, P4Bound, P5Bound   \* the bounds the properties are checked against

Terminal == {"Defeated", "Vetoed", "Executed", "ExecFailed", "Expired", "Voided", "Spam"}
States   == {"Pending", "Active", "Succeeded", "VetoWindow", "RiskReview", "Timelock", "Queued"} \cup Terminal
Kinds    == {"Spam", "Void", "Raise", "RR"}           \* council action types 0..3 [POC ACTION_PROPOSAL_STATES]
Req      == [k \in Kinds |-> CASE k = "Spam"  -> {"Pending"}
                               [] k = "Void"  -> {"Active"}
                               [] k = "Raise" -> {"Pending"}
                               [] k = "RR"    -> {"RiskReview", "Timelock"}]   \* POC governance.ts:38-43
NoAct    == [k |-> "none", inc |-> -1]
NoC      == [k |-> "none", from |-> "none"]
Max(a, b) == IF a > b THEN a ELSE b
Min(a, b) == IF a < b THEN a ELSE b

VARIABLES
  st,      \* proposal state [ABI state(uint256) -> uint8; POC STATE_NAMES]
  t, w,    \* governance (unfrozen) time and wall time
  dl,      \* deadline of the current timed state, in governance time
  vEnd,    \* anchor of the veto window (vote end, or the override instant)
  anc,     \* anchor of Risk Review / timelock (veto close)
  vExt,    \* veto window extended [ABI postVote.vetoExtended, AlreadyExtended]
  grounds, \* veto grounds used [ABI vetoGroundsUsed]
  ovr,     \* overrides used [ABI postVote.overrideCount]
  lq,      \* late-quorum extensions used [ABI VoteEndExtended]
  cls,     \* class strictness, 0 = as proposed
  rr,      \* requiresRiskReview [ABI proposalRules]
  retry,   \* retryAllowed [ABI ProposalCore]
  scA,     \* council has approved Risk Review [ABI postVote.scApprovedAtOffset]
  ca,      \* the open council action (at most one in scope)
  lastC,   \* the last council action that took effect, with the state it acted on
  frz,     \* "none" | "soft" | "hard" [ABI stopState._freezeActive/_kind]
  fEnd,    \* wall instant the freeze ends [ABI Frozen(kind,start,effectiveCapEnd)]
  fz,      \* wall ticks frozen inside the rolling budget window [ABI windowFrozenSeconds]
  lastHard,\* wall instant the last hard freeze ended [ABI HardFreezeCooldown]
  maint,   \* maintenance active [ABI stopState._maintenanceActive]
  visTL, vetoed, vwT, term, enW, phFrz, phStop, execAt   \* history, for the properties

vars == <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC,
          frz, fEnd, fz, lastHard, maint, visTL, vetoed, vwT, term, enW, phFrz, phStop, execAt>>
hist  == <<visTL, vetoed, vwT, term, enW, phFrz, phStop, execAt>>
clock == <<frz, fEnd, fz, lastHard, maint>>

Stopped == frz # "none" \/ maint
Used    == Cardinality(fz)

\* Entering a state resets the per-state history counters.
Enter(s) == /\ st' = s
            /\ enW' = w /\ phFrz' = 0 /\ phStop' = 0
            /\ term' = (term \/ s \in Terminal)
            /\ visTL' = (visTL \/ s = "Timelock")

Init == /\ st = "Pending" /\ t = 0 /\ w = 0 /\ dl = Prep
        /\ vEnd = 0 /\ anc = 0 /\ vExt = FALSE /\ grounds = 0 /\ ovr = 0 /\ lq = 0 /\ cls = 0
        /\ rr \in BOOLEAN /\ retry \in BOOLEAN /\ scA = FALSE
        /\ ca = NoAct /\ lastC = NoC
        /\ frz = "none" /\ fEnd = 0 /\ fz = {} /\ lastHard = -HardCooldown /\ maint = FALSE
        /\ visTL = FALSE /\ vetoed = FALSE /\ vwT = 0 /\ term = FALSE /\ enW = 0
        /\ phFrz = 0 /\ phStop = 0 /\ execAt = -1

(* After the veto window closes at governance time a: Risk Review if the    *)
(* class requires it, else the class timelock [POC ProposalPage timeline;   *)
(* proposalNextAction]. NC1 removes the timelock.                           *)
PostVeto(a) ==
  /\ anc' = a
  /\ IF rr THEN Enter("RiskReview") /\ dl' = a + ReviewW
     ELSE IF WithTimelock THEN Enter("Timelock") /\ dl' = a + TL
     ELSE Enter("Queued") /\ dl' = Max(t, a) + ExecW

(* ---------- time-derived transitions: state() is a view of the clock ---- *)
Urgent ==
  \/ st \in {"Pending", "Active", "VetoWindow", "RiskReview", "Timelock", "Queued"} /\ t >= dl

DOpen ==  \* Pending -> Active at preparation end [ABI effectiveVoteStart]
  /\ st = "Pending" /\ t >= dl
  /\ Enter("Active") /\ dl' = t + Vote
  /\ UNCHANGED <<t, w, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

DClose == \* Active -> Defeated | Succeeded at vote end [ABI proposalDeadline]
  /\ st = "Active" /\ t >= dl
  /\ \E s \in {"Defeated", "Succeeded"} : Enter(s)
  /\ vEnd' = dl
  /\ UNCHANGED <<t, w, dl, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

DVetoEnd == \* VetoWindow closes [POC vetoClose = voteEnd + window in force]
  /\ st = "VetoWindow" /\ t >= dl
  /\ PostVeto(dl)
  /\ UNCHANGED <<t, w, vEnd, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

DRRExpire == \* "_postVoteState expires the proposal at anchor + reviewWindow" [POC ProposalPage comment]
  /\ st = "RiskReview" /\ t >= dl
  /\ Enter("Expired")
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

DTLEnd == \* Timelock -> Queued at the ETA; execution deadline = ETA + executionWindow [ABI executionEta, executionDeadline]
  /\ st = "Timelock" /\ t >= dl
  /\ Enter("Queued") /\ dl' = dl + ExecW
  /\ UNCHANGED <<t, w, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

DQExpire == \* Queued -> Expired at the execution deadline [POC "Expire permissionlessly"; state 11 shown before expire()]
  /\ st = "Queued" /\ t >= dl
  /\ Enter("Expired")
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

(* ---------- permissionless and role-gated writes on GovernanceVoting ---- *)
(* [A-2] every write below reverts Frozen() while the clock is stopped.     *)
LateVote == \* castVote inside the late-quorum window extends vote end [ABI VoteEndExtended; A-4 count bound]
  /\ st = "Active" /\ ~Stopped /\ t < dl /\ t >= dl - LQW /\ lq < MaxLateExt
  /\ dl' = Max(dl, t + LateExt) /\ lq' = lq + 1
  /\ UNCHANGED <<st, t, w, vEnd, anc, vExt, grounds, ovr, cls, rr, retry, scA, ca, lastC, clock, hist>>

Settle == \* settle(uint256): Succeeded -> post-vote review [POC proposalNextAction(3)]
  /\ st = "Succeeded" /\ ~Stopped
  /\ IF t < vEnd + VetoW
     THEN Enter("VetoWindow") /\ dl' = vEnd + VetoW /\ UNCHANGED anc
     ELSE PostVeto(vEnd + VetoW)
  /\ UNCHANGED <<t, w, vEnd, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

Veto == \* veto(id, ground, rationale): GLF signer, window open, ground unused [ABI OnlyGLFSigner, WrongState, GroundAlreadyUsed, EmptyRationale]
  /\ st = "VetoWindow" /\ ~Stopped /\ t < dl /\ grounds < NumGrounds
  /\ Enter("Vetoed") /\ grounds' = grounds + 1 /\ vetoed' = TRUE
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vwT, execAt>>

ExtendVeto == \* extendVetoWindow: two distinct GLF members, once, while open [ABI AlreadyExtended, ExtendWindowClosed, SameExtender]
  /\ st = "VetoWindow" /\ ~Stopped /\ t < dl /\ ~vExt
  /\ vExt' = TRUE /\ dl' = Max(dl, vEnd + VetoExtW)
  /\ UNCHANGED <<st, t, w, vEnd, anc, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, hist>>

Override == \* overrideVeto(id): reached through a Veto Override proposal [ABI overrideVeto, VetoOverridden; RM class list]
  (* [A-8] what follows an override is not stated: the model allows a fresh *)
  (* veto window or going straight on to Risk Review / timelock.           *)
  /\ WithOverride /\ st = "Vetoed" /\ ~Stopped /\ ovr < MaxOverride
  /\ ovr' = ovr + 1
  /\ \/ /\ Enter("VetoWindow") /\ vEnd' = t /\ dl' = t + VetoW /\ UNCHANGED anc
     \/ /\ PostVeto(t) /\ UNCHANGED vEnd
  /\ UNCHANGED <<t, w, vExt, grounds, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

GLFApprove == \* approveRiskReview by the GLF signer: ETA a full review window out [POC ProposalPage role note]
  /\ st = "RiskReview" /\ ~Stopped /\ t < dl
  /\ IF WithTimelock THEN Enter("Timelock") /\ dl' = anc + Max(ReviewW, TL)
                     ELSE Enter("Queued") /\ dl' = t + ExecW
  /\ UNCHANGED <<t, w, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

Execute == \* execute(id): permissionless in the window; a failing batch is caught [POC TransactionButton note]
  (* [A-9] after a caught failure the POC shows both "stays Queued" and     *)
  (* state 10 with a retry button; with retryAllowed the model allows both. *)
  /\ \/ st = "Queued"
     \/ st = "ExecFailed" /\ retry
  /\ ~Stopped /\ t < dl
  /\ \/ Enter("Executed") /\ execAt' = t
     \/ /\ execAt' = execAt
        /\ IF retry THEN \E s \in {"Queued", "ExecFailed"} : Enter(s) ELSE Enter("ExecFailed")
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT>>

MechVoid == \* ProposalVoided(id, mechanical = true) [ABI; postVote.mechanicallyVoided, maskCheckedAtSucceeded]
  (* [A-10] the trigger is not stated; allowed in every live post-vote state. *)
  /\ st \in {"Succeeded", "VetoWindow", "RiskReview", "Timelock", "Queued"}
  /\ Enter("Voided")
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, clock, vetoed, vwT, execAt>>

(* ---------- Security Council actions [ABI SecurityCouncil] -------------- *)
(* Creation, approval to threshold and execution are separate transactions. *)
(* Approval is abstracted into the gap between Create and CExec.            *)
Create(k) == \* createAction(type, data, expiresAt); RiskReview gated here [POC; ABI NoActiveIncident]
  /\ ca = NoAct /\ st \notin Terminal
  /\ k = "RR" => st \in {"RiskReview", "Timelock"}
  /\ ca' = [k |-> k, inc |-> IF k = "RR" THEN anc ELSE -1]
  /\ UNCHANGED <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, lastC, clock, hist>>

CDrop == \* the action lapses or goes stale [ABI ActionExpired, StaleRoster], or execution reverts
  /\ ca # NoAct /\ ca' = NoAct
  /\ UNCHANGED <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, lastC, clock, hist>>

RecordC == lastC' = [k |-> ca.k, from |-> st]

CSpam == \* designateSpam: Pending at EXECUTION [POC; ABI WrongState(uint8)]
  /\ ca.k = "Spam" /\ st = "Pending"
  /\ Enter("Spam") /\ RecordC /\ ca' = NoAct
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, clock, vetoed, vwT, execAt>>

CVoid == \* voidProposal: Active at EXECUTION [POC; ABI WrongState(uint8), ProposalVoided(id,false)]
  /\ ca.k = "Void" /\ st = "Active"
  /\ Enter("Voided") /\ RecordC /\ ca' = NoAct
  /\ UNCHANGED <<t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, clock, vetoed, vwT, execAt>>

CRaise == \* raiseClass: Pending, strictly stricter class, preparation restarts [ABI NotStricter, postVote.prepRestartOffset]
  /\ ca.k = "Raise" /\ st = "Pending" /\ cls < MaxClass
  /\ \E c \in (cls + 1)..MaxClass : cls' = c
  /\ rr' \in {rr, TRUE}                        \* [A-11] a stricter class may add Risk Review, never remove it
  /\ dl' = t + Prep
  /\ RecordC /\ ca' = NoAct
  /\ UNCHANGED <<st, t, w, vEnd, anc, vExt, grounds, ovr, lq, retry, scA, clock, hist>>

CRR == \* council Risk Review approval; ETA sooner than the GLF's [POC role note; ABI EtaImmutable]
  /\ ca.k = "RR"
  /\ IncidentRecheck => (st \in {"RiskReview", "Timelock"} /\ anc = ca.inc)
  /\ ~(st = "Timelock" /\ scA)
  /\ RecordC /\ ca' = NoAct /\ scA' = TRUE
  /\ CASE st = "Timelock" ->
            dl' = Min(dl, Max(t, anc + TL)) /\ UNCHANGED <<st, enW, phFrz, phStop, term, visTL>>
       [] st = "RiskReview" ->
            IF WithTimelock THEN Enter("Timelock") /\ dl' = Max(t, anc + TL)
                            ELSE Enter("Queued") /\ dl' = t + ExecW
       [] OTHER ->   \* reachable only without the re-check: the approval is recorded, nothing moves
            UNCHANGED <<st, dl, enW, phFrz, phStop, term, visTL>>
  /\ UNCHANGED <<t, w, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, clock, vetoed, vwT, execAt>>

(* ---------- governance clock [ABI GovernanceClock] ----------------------- *)
FreezeStart(k) == \* freeze(kind) [ABI FreezeAlreadyActive, HardFreezeCooldown, WindowBudgetExhausted]
  /\ frz = "none"
  /\ k = "hard" => w >= lastHard + HardCooldown
  /\ FreezeBounded => Used < Budget
  /\ frz' = k
  /\ fEnd' = IF FreezeBounded
             THEN w + Min(IF k = "hard" THEN HardCap ELSE SoftCap, Budget - Used)  \* [POC freezeBudget hint]
             ELSE Horizon + 1                                                   \* NC2: no cap, no budget
  /\ UNCHANGED <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, fz, lastHard, maint, hist>>

Unfreeze == \* unfreeze() via a council Unfreeze action [ABI NoActiveFreeze]
  /\ frz # "none"
  /\ frz' = "none" /\ lastHard' = IF frz = "hard" THEN w ELSE lastHard
  /\ UNCHANGED <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, fEnd, fz, maint, hist>>

MaintOn ==  \* beginMaintenance [ABI NotVotingPower, MaintenanceAlreadyActive; A-7 no cap in the ABI]
  /\ WithMaint /\ ~maint /\ maint' = TRUE
  /\ UNCHANGED <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, frz, fEnd, fz, lastHard, hist>>

MaintOff == \* endMaintenance [ABI NoActiveMaintenance]
  /\ WithMaint /\ maint /\ maint' = FALSE
  /\ UNCHANGED <<st, t, w, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, frz, fEnd, fz, lastHard, hist>>

(* A keeper settles within SettleDelay unfrozen ticks of vote end [A-3].    *)
SettleOK == SettleDelay < 0 \/ ~(st = "Succeeded" /\ ~Stopped /\ t >= vEnd + SettleDelay)

Tick ==
  /\ w < Horizon /\ ~Urgent /\ SettleOK
  /\ w' = w + 1
  /\ t' = IF Stopped THEN t ELSE t + 1
  /\ fz' = {x \in (fz \cup (IF frz # "none" THEN {w} ELSE {})) : x > w - Period}   \* rolling window [A-6]
  /\ IF frz # "none" /\ w + 1 >= fEnd
     THEN frz' = "none" /\ lastHard' = IF frz = "hard" THEN w + 1 ELSE lastHard
     ELSE UNCHANGED <<frz, lastHard>>
  /\ phFrz'  = phFrz + (IF frz # "none" THEN 1 ELSE 0)
  /\ phStop' = phStop + (IF Stopped THEN 1 ELSE 0)
  /\ vwT' = vwT + (IF st = "VetoWindow" /\ ~Stopped THEN 1 ELSE 0)
  /\ UNCHANGED <<st, dl, vEnd, anc, vExt, grounds, ovr, lq, cls, rr, retry, scA, ca, lastC, fEnd, maint,
                 visTL, vetoed, term, enW, execAt>>

Next ==
  \/ DOpen \/ DClose \/ DVetoEnd \/ DRRExpire \/ DTLEnd \/ DQExpire
  \/ LateVote \/ Settle \/ Veto \/ ExtendVeto \/ Override \/ GLFApprove \/ Execute \/ MechVoid
  \/ \E k \in Kinds : Create(k)
  \/ CDrop \/ CSpam \/ CVoid \/ CRaise \/ CRR
  \/ \E k \in {"soft", "hard"} : FreezeStart(k)
  \/ Unfreeze \/ MaintOn \/ MaintOff
  \/ Tick

Spec == Init /\ [][Next]_vars

(* ---------------------------- properties -------------------------------- *)
TypeOK == st \in States /\ t \in 0..Horizon /\ w \in 0..Horizon /\ t <= w

\* P1: bounded arrival at a terminal state, freezes included, and absorption.
P1u == ~term => t <= UBound                       \* governance time to the first terminal state
P1w == ~term => w <= WBound                       \* wall time, freezes and maintenance included
P1b == term => st \in Terminal                    \* once terminal, always terminal
P1bStrict == term => (st \in Terminal \/ (WithOverride /\ vetoed) \/ retry)  \* absorption except the two documented exits
\* P2: a council action takes effect only in the state it requires [POC governance.ts:38-41].
P2 == lastC = NoC \/ lastC.from \in Req[lastC.k]
\* P3: an executed proposal passed through the timelock, at least classTimelock after its anchor, and was never vetoed.
P3a == st = "Executed" => (visTL /\ execAt >= anc + TL)
P3b == st = "Executed" => ~vetoed
P3  == P3a /\ P3b
\* P4: a freeze cannot stretch any one window by more than the freeze budget.
P4  == phFrz <= P4Bound                           \* freezes only
P4m == phStop <= P4Bound                          \* freezes and maintenance
ClockBudget == FreezeBounded => Used <= Budget    \* the clock's own budget invariant
\* P5: Succeeded is transient.
P5 == st = "Succeeded" => w - enW <= P5Bound
\* X1 (exploratory): the GLF had at least one open, unfrozen tick of veto window before execution.
X1 == st = "Executed" => vwT > 0
=============================================================================
