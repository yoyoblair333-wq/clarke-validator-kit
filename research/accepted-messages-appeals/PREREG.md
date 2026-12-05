# Pre-registration: `on='accepted'` messages under real appeals

Written 5 Dec 2026, before any study transaction was sent. Nothing in sections 1 to 8 may change
after the first scored run except through a dated amendment at the end of this file, committed
before the run it affects.

## 1. Question

The GenLayer docs warn about messages emitted with `on='accepted'`:

- `genlayer-docs@264e880`, `pages/developers/intelligent-contracts/features/interacting-with-intelligent-contracts.mdx`, lines 80–85: if the emitting transaction is appealed, (1) "the message should not have been emitted — but it was already sent and cannot be recalled", and (2) "the message (or a similar one) is emitted again. This can repeat across multiple appeal rounds — up to ~6 times depending on the validator set size." The receiver "must be idempotent".
- Same commit, `features/messages.mdx` lines 27 and 134–146: the child transaction is created when the parent reaches the stated status; "the re-execution may emit the message again"; an outcome-changing appeal leaves a message that "cannot be taken back".

Nobody has measured either effect. This study measures them on GenLayer studionet and tests a
small receiver library, `glonce`, that is meant to neutralise both.

## 2. What the pinned source predicts (read before running)

`genlayer-studio@c940729` (23 Jul 2026, the newest Studio commit available; the live studionet is newer):

- `backend/consensus/base.py` `AcceptedState.handle` (lines ~2788–2875): child transactions for
  `on='accepted'` messages are created from the leader receipt's `pending_transactions` every time
  the transaction passes through `AcceptedState`; the comment says "Cumulative: child emission
  happens on every acceptance round (including appeal re-acceptance)".
- `backend/consensus/decisions.py` `decide_accepted` (line 305 on): a validator appeal that FAILS
  (outcome kept) also passes through `AcceptedState`, with round `VALIDATOR_APPEAL_FAILED`. So a
  kept appeal should re-emit every accepted message once, with an identical payload.
- `base.py` lines ~1190–1225: a validator appeal that SUCCEEDS restores the contract's pre-state
  and sets the transaction back to PENDING; it is re-executed and, if accepted again, emits again
  from the new receipt. Nothing cancels children already created (no code path touches
  `triggered_transactions` on rollback; `rollback_transactions` only resets newer transactions
  with the same `to_address`).
- `base.py` `has_appeal_capacity` / `get_extra_validators`: each failed appeal adds validators
  (2n+2, then 3n+3, then 5n+3 … with n = 5); studionet reported 20 validators on 5 Dec 2026
  (`sim_getAllValidators`), so the source suggests only a few appeals fit, fewer than the docs'
  "~6". This is a weak prediction: the live network is newer than the source.

## 3. Instrument

- `contracts/emitter.py` (parent). `act(sink, switch)` reads the parity of `switch`'s balance
  through Studio's JSON-RPC inside a non-deterministic block (validators agree only if they read
  the same parity, the FeeLab `flag()` probe of `research/gas-simulator-scenarios`), bumps `seq`
  and stores the outcome, then emits:
  - slot 0, `on='accepted'`: `sink.deliver(seq, 0, "ping:<parity>")`, always;
  - slot 1, `on='accepted'`: `sink.deliver(seq, 1, "approve")`, only if parity is odd;
  - `on='finalized'`: `sink.commit(seq, [[idx, payload], ...])` with exactly the accepted items
    of this execution, always.
- `contracts/sink.py` (receiver). Every delivery is appended to `log` in execution order, and fed
  to three receivers side by side: **naive** (`credits += 1` per "approve"), **keyed**
  (first-write-wins on sender + seq + idx, the "dedupe by parent and message index" pattern) and
  **glonce** (embedded verbatim from `glonce/glonce.py`).
- Each parent gets a fresh switch address funded with 1 wei (odd). **Outcome kept:** the switch
  is left alone, the appeal jury reads the same parity and agrees, the appeal fails. **Outcome
  flipped:** 1 more wei is funded (even) after round 0 is accepted and before the appeal; the
  jury disagrees, the appeal succeeds, the re-execution reads "even", emits no approve and a
  `ping:even`, and commits `[[0, "ping:even"]]`.
- Fees: `estimate_transaction_fees_for_write` (the only estimate that allocates message budgets),
  computed once per arm and reused; `appealRounds` set to the number of appeals wanted. Appeals:
  `appeal_transaction` with the decision id and value from `gen_estimateLatestAppealCharge`, or,
  if the quote is slow, decision id = appeals already made + 1 and value 10^6 wei (Studio refunds
  surplus). Parents are sent one at a time; the next is sent only after the previous one is
  FINALIZED (an appeal resets newer transactions on the same contract to PENDING).

## 4. Arms and qualification

| Arm | Appeals | Switch | Qualifies if the parent's `consensus_results` rounds are | N |
|---|---|---|---|---|
| A0_no_appeal (negative control) | 0 | unchanged | exactly `["Accepted"]` | 8 |
| A1_kept_x1 | 1 | unchanged | first `Accepted`, exactly 1 `Validator Appeal Failed`, no `Successful` | 8 |
| A2_kept_x2 | 2 | unchanged | first `Accepted`, exactly 2 `Validator Appeal Failed`, no `Successful` | 8 |
| A3_flipped | 1 | odd → even before appeal | first `Accepted`, 1 `Validator Appeal Successful`, last `Accepted` | 8 |
| A4_cap (exploratory) | until refused (max 8) | unchanged | first `Accepted`, ≥ 1 `Failed`, no `Successful` | 2 |

Order: round-robin A0, A1, A3, A2 until each has 8 qualifying parents or 12 tries; then A4.
Every try is kept and reported; non-qualifying tries (missed appeal window, unexpected outcome)
are listed separately and excluded from the per-arm statistics, but their deliveries stay in the
Sink and count for the glonce test (section 6, H6), which runs over everything the Sink received.
A pilot parent (arm `P_pilot`, one kept appeal) may be sent first to check the machinery; it is
reported and never scored.

## 5. Measured quantities

For each parent transaction P with final `seq` s (from the Emitter's stored outcomes):

- **(a)/(b) Deliveries.** `D(slot)` = number of Sink `log` entries of kind `A` for (P's address,
  s, idx). Also `C_acc(P)` = children with `triggered_on = accepted` in P's
  `triggered_transactions`, and `C_fin(P)` = children with `triggered_on = finalized`.
- **Duplicate** = an accepted delivery whose (slot, payload) was already delivered before.
  Duplicates per slot = D(slot) − number of distinct payloads in that slot.
- **Orphan** = an accepted delivery whose (slot, payload) is NOT in P's final item list, i.e. the
  list that P's final execution would commit (computed from the Emitter's final stored outcome:
  odd → `[[0,"ping:odd"],[1,"approve"]]`, even → `[[0,"ping:even"]]`), independently of glonce.
- **Lost** = a final item never delivered on the accepted lane.
- **(c) Delay.** For each accepted child, (child `created_at`) minus (the parent's `ACCEPTED`
  timestamp in the `monitoring` of the acceptance round that created it), and (child's own
  `ACCEPTED` monitoring time) minus the same. Children are matched to acceptance rounds in order
  of `created_at`. Descriptive: median, min, max.
- **(d) Ordering.** For each parent with ≥ 2 accepted deliveries: is the Sink's execution order the
  same as the children's `created_at` order? Is the parent's `commit` executed after all of that
  parent's accepted deliveries (else the late ones are "stale")?
- **Re-emission rate per appeal** = extra accepted deliveries of slot 0 / admitted appeals.

Proportions get 95% Wilson score intervals. Counts are reported per arm with every hash.

## 6. Predictions (frozen)

- **NC1 (negative control, A0):** D = 1 for every emitted slot, 0 duplicates, 0 orphans, in 8/8.
- **H1 (kept appeals duplicate):** mean D(slot 0) > 1 in A1 and A2. Point prediction from the
  source: D = 1 + (failed appeals) for both slots, i.e. 2 in A1 and 3 in A2, in ≥ 7/8 parents each.
- **H2 (flips orphan):** in A3, ≥ 1 orphan in 8/8 parents. Point prediction: 2 orphans
  (`ping:odd`, `approve`) and the final `ping:even` delivered once, so D(slot 0) = 2 with two
  different payloads and D(slot 1) = 1 with 0 legitimate.
- **H3 (negative control, finalized lane):** exactly 1 `commit` per finalized parent in every
  arm (C_fin = 1 and one `F` entry), carrying exactly the final item list.
- **H4 (exploratory, cap):** on studionet (20 validators) the number of admitted failed appeals
  before refusal is ≤ 3, so D ≤ 4, below the docs' "~6". Reported whatever the value.
- **H5 (naive receivers are wrong):** the naive counter over-credits by 1 per failed appeal in
  A1/A2 and by 1 per A3 parent; first-write-wins keeps `ping:odd` (the overturned payload) for
  8/8 A3 parents.
- **H6 (glonce passes):** over everything the Sink received: 0 duplicate deliveries applied,
  0 orphaned approvals left credited after the commit, 0 final items lost (every final item
  either applied on the fast path or applied at commit), and `g_credits` = number of parents whose
  final outcome is odd. The Python mirror (`scripts/receivers.py`) replaying the on-chain `log`
  must reproduce the contract's counters exactly. glonce passes only if all of these hold.
- **Delay and ordering** have no point prediction; the expected direction is "in order".

A prediction that fails is reported as failed. If studionet does not re-emit on appeal at all,
that is a finding against the docs, not a failure of the study.

## 7. Analysis and verification

`scripts/analyze.py` (stdlib only) reads `data/raw/` and `data/runs.json` and writes
`results/summary.json` and `results/summary.md`. `verify.py` (stdlib only) re-runs the unit tests,
recomputes every headline number from the raw data, compares it with `results/summary.json`
and checks `MANIFEST.sha256`. Tests: `tests/test_glonce.py` (stdlib) and the optional
`tests/test_contracts_direct.py` (genlayer-test direct mode).

## 8. Budget and stopping

About 60–100 sent transactions (2 deploys, ~36–48 parents, ~40 appeals). Studionet's RPC allows
500 requests per hour; the runner waits out rate limits. If time or the rate limit stops the run
early, every arm reached is reported with its actual N (minimum 5 qualifying for a per-arm
claim); arms below 5 are reported as incomplete.

## Amendments

### Amendment 1 (5 Dec 2026, committed 11:47 UTC; after the pilot and 1 scored A0 parent, before any other scored parent)

- **What happened.** For the first A1 parent the targeted fee estimate
  (`estimate_transaction_fees_for_write`) returned "execution failed"; the runner fell back to the
  static estimate, which carries no message budget (`totalMessageFees` 0). That parent
  (`0x79bfcd0b6d…`, listed in `data/runs.json`) stopped in REVEALING with no decision for more than
  10 minutes and, because Studio runs one contract's transactions in order, blocks the first
  Emitter's queue.
- **Changes.** (1) Every later parent reuses ONE fee object: the pilot's targeted estimate, which
  carries message allocations for the three messages; there is no static fallback. (2) A second
  Emitter (`emitter_b`, the same `contracts/emitter.py`) is deployed and all later parents use it;
  the Sink is unchanged. (3) Deliveries are keyed by (emitter address, seq) in the analysis. (4)
  The stuck parent is non-qualifying and reported; the A0 parent already scored on the first
  Emitter stays scored. Arms, predictions, qualification rules and N are unchanged.
