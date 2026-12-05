----------------------------- MODULE SlotAppeal -----------------------------
(***************************************************************************)
(* Lottery-assigned appeal slots with fallbacks, for one decision of one   *)
(* transaction (Part 4, Corollary D.4, written as a concrete protocol).    *)
(*                                                                         *)
(* Time is discrete: one tick is one unit of the appeal window W.  Slot j  *)
(* (1-based, in lottery order) opens at tick (j-1)*L.  Under Rule "excl"   *)
(* it closes at j*L; under "cum" the right persists to the window end;    *)
(* "open" is today's rule (anyone, any time, first valid wins).            *)
(* A submission lands 0..MaxLat ticks after it is sent.  It is admitted    *)
(* if, when it lands, the window is open, the sender may still file under  *)
(* the rule and (with Guard) no appeal has been admitted.  Otherwise it is *)
(* rejected and its bond is refunded to where it came from.                *)
(*                                                                         *)
(* Actor 1 is a pool: members M1 and M2 put C1 and C2 into escrow before   *)
(* the decision; the pool's bond is the escrow.  Every other actor posts   *)
(* its own bond B = C1 + C2.  A successful appeal returns the bond plus    *)
(* Profit = floor(B * ZN / ZD), paid from the sender's deposit.  A failed  *)
(* appeal forfeits the bond to the jury.                                   *)
(*                                                                         *)
(* All behaviours are finite (every action except Done moves time, a      *)
(* submission or the phase forward), so the liveness property is stated   *)
(* as an invariant on the terminal phase, and TLC's deadlock check guards  *)
(* against a run that stops before it.                                     *)
(***************************************************************************)
EXTENDS Naturals, Integers, FiniteSets

CONSTANTS K,          \* number of eligible actors (snapshot at activation)
          F,          \* number of fallback slots after slot 1
          L,          \* slot length in ticks
          W,          \* appeal window in ticks
          MaxLat,     \* largest submission latency in ticks
          MaxAbsent,  \* most actors that are absent (offline or bribed)
          Rule,       \* "excl", "cum" or "open"
          Guard,      \* TRUE: the contract admits at most one appeal
          PayoutRule, \* "dust": rounding remainder to the larger contributor; "floor": no remainder rule
          C1, C2,     \* pool contributions
          ZN, ZD      \* return on a successful appeal is ZN/ZD of the bond

Actors  == 1..K
Pool    == 1
M1      == K + 1
M2      == K + 2
Singles == 2..K
Accts   == Singles \cup {M1, M2}
B       == C1 + C2
Profit  == (B * ZN) \div ZD
Paid    == B + Profit
Share1  == (Paid * C1) \div B
Share2  == (Paid * C2) \div B
Dust    == Paid - Share1 - Share2
Total   == K * B + Profit

Perms == {p \in [1..K -> Actors] : \A i, j \in 1..K : i # j => p[i] # p[j]}

VARIABLES order,      \* order[j] = holder of slot j (the lottery's outcome)
          willing,    \* actors that want to appeal this decision
          absent,     \* actors that cannot act (offline, or paid to sit out)
          t,          \* current tick
          sub,        \* sub[a] = tick a's submission was sent, -1 if none in flight
          submitted,  \* actors that have sent a submission
          admitted,   \* actors whose appeal was admitted
          dup,        \* submissions rejected because an appeal was already admitted
          late,       \* submissions rejected for landing outside the sender's right
          wallet, escrow, locked, sender, jury,
          outcome,    \* "none", "win" or "lose"
          phase       \* "window" or "done"

vars == <<order, willing, absent, t, sub, submitted, admitted, dup, late,
          wallet, escrow, locked, sender, jury, outcome, phase>>

RECURSIVE SumOver(_, _)
SumOver(f, S) == IF S = {} THEN 0
                 ELSE LET x == CHOOSE y \in S : TRUE IN f[x] + SumOver(f, S \ {x})

SlotOf(a) == CHOOSE i \in 1..K : order[i] = a

CanFile(a, tt) ==
    CASE Rule = "excl" -> SlotOf(a) <= F + 1 /\ (SlotOf(a) - 1) * L <= tt /\ tt < SlotOf(a) * L
      [] Rule = "cum"  -> SlotOf(a) <= F + 1 /\ (SlotOf(a) - 1) * L <= tt
      [] Rule = "open" -> TRUE

Ready(a) == /\ a \in willing \ absent
            /\ a \notin submitted
            /\ admitted = {}
            /\ CanFile(a, t)

Init == /\ order \in Perms
        /\ willing \in SUBSET Actors
        /\ absent \in {S \in SUBSET Actors : Cardinality(S) <= MaxAbsent}
        /\ t = 0
        /\ sub = [a \in Actors |-> -1]
        /\ submitted = {}
        /\ admitted = {}
        /\ dup = 0
        /\ late = 0
        /\ wallet = [x \in Accts |-> IF x \in Singles THEN B ELSE 0]
        /\ escrow = B
        /\ locked = [a \in Actors |-> 0]
        /\ sender = Profit
        /\ jury = 0
        /\ outcome = "none"
        /\ phase = "window"

Submit(a) ==
    /\ phase = "window"
    /\ t < W
    /\ Ready(a)
    /\ sub' = [sub EXCEPT ![a] = t]
    /\ submitted' = submitted \cup {a}
    /\ IF a = Pool
          THEN escrow' = escrow - B /\ UNCHANGED wallet
          ELSE wallet' = [wallet EXCEPT ![a] = @ - B] /\ UNCHANGED escrow
    /\ locked' = [locked EXCEPT ![a] = B]
    /\ UNCHANGED <<order, willing, absent, t, admitted, dup, late, sender, jury, outcome, phase>>

Land(a) ==
    /\ phase = "window"
    /\ sub[a] >= 0
    /\ sub' = [sub EXCEPT ![a] = -1]
    /\ IF (Guard => admitted = {}) /\ t < W /\ CanFile(a, t)
          THEN /\ admitted' = admitted \cup {a}
               /\ UNCHANGED <<dup, late, wallet, escrow, locked>>
          ELSE /\ UNCHANGED admitted
               /\ IF admitted # {}
                     THEN dup' = dup + 1 /\ UNCHANGED late
                     ELSE late' = late + 1 /\ UNCHANGED dup
               /\ IF a = Pool
                     THEN escrow' = escrow + locked[a] /\ UNCHANGED wallet
                     ELSE wallet' = [wallet EXCEPT ![a] = @ + locked[a]] /\ UNCHANGED escrow
               /\ locked' = [locked EXCEPT ![a] = 0]
    /\ UNCHANGED <<order, willing, absent, t, submitted, sender, jury, outcome, phase>>

Tick ==
    /\ phase = "window"
    /\ t < W
    /\ \A a \in Actors : ~Ready(a)                          \* holders file as soon as they may
    /\ \A a \in Actors : sub[a] >= 0 => t - sub[a] < MaxLat  \* latency is at most MaxLat
    /\ t' = t + 1
    /\ UNCHANGED <<order, willing, absent, sub, submitted, admitted, dup, late,
                   wallet, escrow, locked, sender, jury, outcome, phase>>

Settle(o) ==
    /\ phase = "window"
    /\ t = W
    /\ \A a \in Actors : sub[a] = -1
    /\ o \in (IF admitted = {} THEN {"none"} ELSE {"win", "lose"})
    /\ outcome' = o
    /\ phase' = "done"
    /\ wallet' = [x \in Accts |->
                    wallet[x]
                    + (IF x \in Singles /\ x \in admitted /\ o = "win" THEN locked[x] + Profit ELSE 0)
                    + (IF x = M1 THEN (IF escrow = B THEN C1 ELSE 0)
                                     + (IF Pool \in admitted /\ o = "win" THEN Share1 ELSE 0) ELSE 0)
                    + (IF x = M2 THEN (IF escrow = B THEN C2 ELSE 0)
                                     + (IF Pool \in admitted /\ o = "win"
                                           THEN Share2 + (IF PayoutRule = "dust" THEN Dust ELSE 0)
                                           ELSE 0) ELSE 0)]
    /\ escrow' = 0
    /\ locked' = [a \in Actors |->
                    IF a = Pool /\ a \in admitted /\ o = "win" /\ PayoutRule = "floor" THEN Dust ELSE 0]
    /\ sender' = IF o = "win" THEN sender - Profit * Cardinality(admitted) ELSE sender
    /\ jury' = IF o = "lose" THEN jury + B * Cardinality(admitted) ELSE jury
    /\ UNCHANGED <<order, willing, absent, t, sub, submitted, admitted, dup, late>>

Done == phase = "done" /\ UNCHANGED vars

Next == \/ \E a \in Actors : Submit(a) \/ Land(a)
        \/ Tick
        \/ \E o \in {"none", "win", "lose"} : Settle(o)
        \/ Done

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
(* Properties.  P1-P4 are the four constraints of the pre-registration.    *)

TypeOK == /\ t \in 0..W
          /\ phase \in {"window", "done"}
          /\ outcome \in {"none", "win", "lose"}
          /\ admitted \subseteq Actors
          /\ submitted \subseteq Actors

\* P1a: whenever some present actor wants to appeal, an appeal is admitted in the window.
P1a == phase = "done" => ((willing \ absent # {}) => admitted # {})

\* P1b (Corollary D.4 form): every eligible actor wants to appeal and at most MaxAbsent are absent.
P1b == phase = "done" => ((willing = Actors /\ absent # Actors) => admitted # {})

\* P2: no double filing -- at most one appeal is admitted for the decision.
P2 == Cardinality(admitted) <= 1

\* P2s: no protocol-following submission is wasted as a duplicate.
P2s == dup = 0

\* P4a: funds are conserved at every step.
P4a == SumOver(wallet, Accts) + escrow + SumOver(locked, Actors) + sender + jury = Total

\* P4b: at settlement nothing is left stranded in escrow or bond locks.
P4b == phase = "done" => (escrow = 0 /\ \A a \in Actors : locked[a] = 0)

\* P4c: refunds are exact; pooled winners get at least their pro-rata share.
P4c == phase = "done" =>
         /\ \A x \in Singles : x \notin admitted => wallet[x] = B
         /\ IF Pool \notin admitted THEN wallet[M1] = C1 /\ wallet[M2] = C2
            ELSE IF outcome = "win" THEN wallet[M1] >= Share1 /\ wallet[M2] >= Share2
            ELSE wallet[M1] = 0 /\ wallet[M2] = 0
=============================================================================
