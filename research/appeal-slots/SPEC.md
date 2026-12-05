# Lottery-assigned appeal slots with fallbacks: protocol text (frozen 5 Dec 2026)

This is a candidate design written to answer the four constraints that Part 4 leaves open after Corollary D.4: availability, bribery, fallback delay and selection manipulation (`part-4-multi-agent-appeal-games.txt:762–768`; Part 4 calls the corollary "a mechanism-design candidate, not a description of the current protocol"). It is not a description of GenLayer's consensus contracts, which are private. GenLayer Labs may already have a design of its own.

## 1. Scope

One decision of one transaction: the first `Accepted`, `Undetermined` or `LeaderTimeout` of a round, and the appeal window `W` that starts at the decision's timestamp `t0`. Studio's window is 30 s (`gas-simulator-scenarios`: `appealDeadline − timestamp_awaiting_finalization` = 30 s on 41 of 44 unappealed studionet records, 31 s on 3). Bradbury's is about 1,800 s (`appeal-window`). Everything below happens again for each decision that can be appealed.

## 2. Who is eligible

- **Registry.** An address is an appellant if it holds a standing registration in an appellant registry, with a small deposit `d` that is slashed only for the misbehaviour in §4.3.
- **Snapshot.** The eligible list `E` for a transaction is the registry as it stood in the block in which the transaction was activated. Registrations made later do not count for this transaction. This is the rule against selection manipulation: nobody can add identities once the randomness in §3 can be computed.
- **Pools.** A pool is a registry entry whose bond comes from an escrow. Members pay their contributions `c_i` into the escrow before the snapshot. The escrow must hold the bond `B` of the rung being appealed, or the pool is skipped like an absent holder. A pool files through one executor address; the executor cannot withdraw from the escrow.

## 3. The lottery

- **Randomness.** `seed = H("appeal-slots/v1" ‖ txId ‖ round ‖ s)`, where `s` is randomness that was fixed before the decision and before the snapshot closed. The natural `s` is the ECVRF output that already advances `recipientRandomSeed` when the transaction is activated (protocol-randomness page, as cited in `pq-committee-vrf`). An ECVRF output is unique for its key, so its holder cannot choose it; it can only withhold it.
- **Withholding.** If an input to `s` is withheld, the protocol uses a public fallback in its place (the next activator's draw in v0.6) and strikes the withholder. With `c` inputs controlled by one party, that party can choose among at most `2^c` seeds.
- **Order.** Slot order is `E` sorted by `H(seed ‖ address)` ascending. Slot 1 goes to the first address, slot 2 to the second, and so on.

## 4. Slots and filing

### 4.1 Slots

Slot `j` (`j = 1 … F+1`) opens at `t0 + (j−1)·L`.

- **Exclusive rule (the proposal tested first).** Slot `j` closes at `t0 + j·L`. Only its holder may file while it is open.
- **Cumulative rule (alternative).** Slot `j` stays open until `t0 + W`. From `t0 + (j−1)·L` on, holders `1 … j` may all file.

There is no open phase after the last slot. With `F + 1 ≥ |E|` every eligible actor gets a slot. Slot boundaries are fixed by `t0`, so a fallback holder needs to observe only one thing: whether an appeal has already been admitted.

### 4.2 Admission

An appeal transaction carries the bond `B` (or, for a pool, a call that moves the escrow). The contract admits it if and only if all three hold when it is included:

1. the window is open (`now < t0 + W`);
2. the sender holds a slot that is open under the rule in force;
3. no appeal has been admitted for this decision.

Otherwise the call reverts and the bond is not taken. Holders that follow the protocol file at the opening of their slot, once, and only if no appeal has been admitted.

### 4.3 Bribery and absence

A holder that is offline, or paid to sit out, is **absent**. Its slot lapses and the next one opens on schedule. To stop an appeal, a briber has to keep every willing holder out, not just the first; with `F + 1 = |E|` that is all of them. Registration deposits are not slashed for absence, which cannot be told apart from a briber's payment.

## 5. Bonds, escrow and refunds

- **Single holder.** The holder posts `B` with the call. If the call reverts, `B` stays with the holder.
- **Pool.** On admission the whole escrow becomes the bond.
  - **Success:** the appellant's payout is `P = B + ⌊ζ·B⌋`, the bond plus the profit, paid from the sender's deposit as on studionet (`gas-simulator-scenarios`, edge case 3). Member `i` receives `⌊P·c_i / B⌋`. The rounding remainder goes to the largest contributor, and a tie goes to the lowest address.
  - **Failure:** the bond is forfeited and distributed as today.
  - **Not admitted** (the pool's slot lapsed, it was absent, another appeal was admitted, or the window closed): at window close every member gets back exactly `c_i`.
- **Conservation.** Each step moves funds between accounts and never creates or destroys them. At settlement nothing is left in escrow or in a bond lock.

## 6. Parameters to size

- `L`: slot length.
- `F`: number of fallback slots.
- `W`: window length.

The constraint that binds is the submission latency `d`: the time from the moment a holder may file to the moment its transaction is included. Under the exclusive rule, a holder lands in its slot only if `d < L`, and the last slot must open before `W`. Under the cumulative rule, a holder lands in time only if `(j−1)·L + d < W`.

## 7. What is checked, and where

| Constraint (Part 4) | Property | Model |
|---|---|---|
| availability | P1a: whenever a present actor wants to appeal, one is admitted within `W`; P1b: the same with everyone willing and up to `f` absent | `model/SlotAppeal.tla` |
| (exclusivity) | P2: at most one appeal admitted; P2s: no protocol-following submission wasted as a duplicate | `model/SlotAppeal.tla` |
| selection manipulation, last revealer | P3: at most `2^c` slot-1 holders reachable; P3r: the realised holder is inside the commit design's influence set | `model/SlotSeed.tla` |
| (pooled bonds) | P4a: conservation; P4b: nothing stranded; P4c: exact refunds, pro-rata payouts | `model/SlotAppeal.tla` |
| fallback delay | sizing of `L`, `F`, `W` against measured latencies | `scripts/sizing.py` |
| bribery | modelled as absence (P1b with up to `f` absent) | `model/SlotAppeal.tla` |

Integration cost (gas, storage) is not measured, because the consensus contracts are private. The design needs one registry snapshot root per activation, one seed per decision, one admitted flag per decision and one escrow record per pool. These are estimates of what has to be stored, not measurements.
