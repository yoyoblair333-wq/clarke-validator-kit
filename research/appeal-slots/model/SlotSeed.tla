------------------------------ MODULE SlotSeed ------------------------------
(***************************************************************************)
(* Who holds slot 1, and how far the last revealer can steer it.           *)
(*                                                                         *)
(* N revealers each commit a value in 0..M-1 at activation.  AdvN of them  *)
(* are one adversary.  The eligible list is ids 1..K plus any sybil ids    *)
(* K+1..K+n the adversary registered.  The seed is the sum of revealed     *)
(* values mod M (a withheld value counts as 0, and the withholder is       *)
(* struck); the slot-1 holder is id (seed mod (K+n)) + 1.  Honest          *)
(* revealers always reveal; the adversary reveals in any order, after      *)
(* seeing everything revealed before it.                                   *)
(*                                                                         *)
(* Design "commit" (the proposal): eligibility closes before any reveal    *)
(* and every value is committed, so the adversary chooses only reveal or   *)
(* withhold.  Design "free" (negative control): the last revealer's value  *)
(* is not committed, so it may reveal any value.  Design "late" (negative  *)
(* control): registration stays open during reveals.  GuardBug (mutant):   *)
(* the commit design, with the registration guard left out.                *)
(*                                                                         *)
(* P3 bounds the adversary's influence set -- the slot-1 holders it can    *)
(* choose among -- by 2^AdvN, the union bound for AdvN binary choices.     *)
(* P3r checks the state machine never realises a holder outside the       *)
(* commit design's declared influence set.                                 *)
(***************************************************************************)
EXTENDS Naturals, Integers, FiniteSets

CONSTANTS N, M, K, S, AdvN, Design, GuardBug

Revealers == 1..N

VARIABLES val,     \* committed values
          adv,     \* adversarial revealers
          acted,   \* acted[r] \in {"pending", "rev", "wh"}
          rv,      \* revealed value, -1 if withheld or pending
          nsyb,    \* sybil ids registered
          nclose,  \* sybil ids registered when registration closed
          phase,   \* "reg", "reveal" or "drawn"
          holder   \* slot-1 holder once drawn, 0 before

vars == <<val, adv, acted, rv, nsyb, nclose, phase, holder>>

RECURSIVE SumOver(_, _)
SumOver(f, T) == IF T = {} THEN 0
                 ELSE LET x == CHOOSE y \in T : TRUE IN f[x] + SumOver(f, T \ {x})

Contribution(r) == IF rv[r] >= 0 THEN rv[r] ELSE 0
SeedNow == SumOver([r \in Revealers |-> Contribution(r)], Revealers) % M
HolderOf(seed, n) == (seed % (K + n)) + 1

RegOpen == phase = "reg" \/ (phase = "reveal" /\ (Design = "late" \/ GuardBug))

Init == /\ val \in [Revealers -> 0..(M - 1)]
        /\ adv \in {T \in SUBSET Revealers : Cardinality(T) = AdvN}
        /\ acted = [r \in Revealers |-> "pending"]
        /\ rv = [r \in Revealers |-> -1]
        /\ nsyb = 0
        /\ nclose = 0
        /\ phase = "reg"
        /\ holder = 0

Register == /\ RegOpen
            /\ nsyb < S
            /\ nsyb' = nsyb + 1
            /\ UNCHANGED <<val, adv, acted, rv, nclose, phase, holder>>

Close == /\ phase = "reg"
         /\ phase' = "reveal"
         /\ nclose' = nsyb
         /\ UNCHANGED <<val, adv, acted, rv, nsyb, holder>>

Reveal(r) == /\ phase = "reveal"
             /\ acted[r] = "pending"
             /\ acted' = [acted EXCEPT ![r] = "rev"]
             /\ rv' = [rv EXCEPT ![r] = val[r]]
             /\ UNCHANGED <<val, adv, nsyb, nclose, phase, holder>>

Withhold(r) == /\ phase = "reveal"
               /\ r \in adv
               /\ acted[r] = "pending"
               /\ acted' = [acted EXCEPT ![r] = "wh"]
               /\ UNCHANGED <<val, adv, rv, nsyb, nclose, phase, holder>>

RevealFree(r, v) == /\ Design = "free"
                    /\ phase = "reveal"
                    /\ r \in adv
                    /\ acted[r] = "pending"
                    /\ \A q \in Revealers \ {r} : acted[q] # "pending"
                    /\ acted' = [acted EXCEPT ![r] = "rev"]
                    /\ rv' = [rv EXCEPT ![r] = v]
                    /\ UNCHANGED <<val, adv, nsyb, nclose, phase, holder>>

Draw == /\ phase = "reveal"
        /\ \A r \in Revealers : acted[r] # "pending"
        /\ phase' = "drawn"
        /\ holder' = HolderOf(SeedNow, nsyb)
        /\ UNCHANGED <<val, adv, acted, rv, nsyb, nclose>>

Done == phase = "drawn" /\ UNCHANGED vars

Next == \/ Register \/ Close \/ Draw \/ Done
        \/ \E r \in Revealers : Reveal(r) \/ Withhold(r)
        \/ \E r \in Revealers, v \in 0..(M - 1) : RevealFree(r, v)

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
HonestSum == SumOver([r \in Revealers |-> IF r \in adv THEN 0 ELSE val[r]], Revealers)

\* What the adversary can add to the seed under each design's rules.
CommitChoices == {SumOver([r \in Revealers |-> IF r \in T THEN val[r] ELSE 0], Revealers) : T \in SUBSET adv}
DesignChoices == IF Design = "free" THEN 0..(M - 1) ELSE CommitChoices
DesignSybils  == IF Design = "late" \/ GuardBug THEN nclose..S ELSE {nclose}

Influence(choices, sybils) == {HolderOf((HonestSum + x) % M, n) : x \in choices, n \in sybils}

TypeOK == /\ phase \in {"reg", "reveal", "drawn"}
          /\ nsyb \in 0..S
          /\ holder \in 0..(K + S)

\* P3: the adversary's influence set over slot 1 has at most 2^AdvN members.
P3 == phase = "drawn" => Cardinality(Influence(DesignChoices, DesignSybils)) <= 2 ^ AdvN

\* P3r: the realised holder is inside the commit design's declared influence set.
P3r == phase = "drawn" => holder \in Influence(CommitChoices, {nclose})
=============================================================================
