# Pre-registration: deep appeal paths on studionet against the October fee simulator

Frozen on December 5, 2026, before the first studionet transaction of this study. The sha256 of this file is in `PREREG.sha256`, and the commit that adds it is pushed before any transaction is sent. Machine-readable twin: [`prereg/plan.json`](prereg/plan.json) (scenarios, levers, fee settings, step order, qualifying rules, budget). Anything changed after the first transaction goes in `PREREG_AMENDMENTS.md`, dated, with the reason.

## Pinned sources

| What | Pin |
|---|---|
| Labs fee simulator | `genlayerlabs/genlayer-fee-distribution-simulator` at `101c31e` |
| Studio (settles studionet) | `genlayerlabs/genlayer-studio` tag `v0.123.6` (commit `41c7366`) |
| Mapping from a studionet record to simulator inputs | `research/gas-simulator-scenarios/scripts/to_sim.py`, loaded by path and never edited, sha256 `5d4312590deb9fde2f253481fec9f6c367ee0c716a83e91c2d7e88b496cef733` |
| Steering contract | [`contracts/fee_lab_deep.py`](contracts/fee_lab_deep.py), sha256 in `prereg/plan.json` |
| F-B01 reference vectors | simulator `consensus_vectors/f_b01_replay_origin_jury.json`, sha256 in `prereg/plan.json` |

## What I read before freezing, and what it changed

These are source readings and offline runs, not studionet results. They shaped the scenarios below.

1. **The spec's literal D1/D2 order cannot happen on either stack.** The spec asks for a validator appeal that succeeds, then a second validator appeal on the new result. Studio refuses any appeal once a validator appeal has succeeded: `_appeal_admission_context` raises `CanNotAppeal` when `has_terminal_validator_appeal(...)` is true (`backend/protocol_rpc/endpoints.py:2136–2141`, `backend/consensus/history.py:218–226`: "a successful validator review made the next normal round final"). The simulator has the same rule (`specification/state_machine/graph.py:87–110`, `is_protocol_valid_path`). So:
   - D1 and D2 are frozen as the chain both stacks allow and that Studio's fee code calls "chained validator appeals" (`backend/protocol_rpc/fees.py:877–882`): a first validator appeal that **fails**, then a second validator appeal on the same result, which **succeeds** (D1) or **fails** (D2).
   - The literal order is kept as a one-try probe, **P1**: a successful validator appeal, then a second appeal on the recomputed result. Expected: Studio refuses it. A refusal agrees with the simulator. An admitted appeal would be a finding.
2. **D6 is dropped before any transaction.** Studio v0.123.6 has no funded recomputation. Its only recomputation is the ancestor rewind (`rollback_transactions`, `backend/consensus/base.py:1542–1588`), which calls `reset_transaction_for_recomputation` (`backend/database_handler/transactions_processor.py:2257–2300`). That call wipes the descendant's `consensus_history` and sets `rotation_count = 0`. It spends no rotation allowance and keeps no earlier generation. No RPC method triggers it. The simulator's model (`docs/RECOMPUTE_WORK.md`, commit `28c62a0`) keeps every generation's work and spends one assigned rotation per replay. This is a design difference I can document from source. It is not a measured divergence, and nothing is simulated in its place.
3. **The simulator pays a chained successful validator appeal from the wrong bond (offline, candidate Bug Report BR1).** In `core/round_fee_distribution/appeal_validator_successful.py:50–59`, the payout bond is computed without `appeal_round_index`. The failed-appeal file passes it (`appeal_validator_unsuccessful.py:70–79`). On the simulator's own path `AGREE → VALIDATOR_APPEAL_UNSUCCESSFUL → VALIDATOR_APPEAL_SUCCESSFUL → AGREE`, the second appellant is charged 2,200 and paid 3,500, which is 2.5 × the first appeal's 1,400 bond and not 2.5 × 2,200 = 5,500. All 24 invariants pass. Passing the argument gives 5,500, and the simulator's 1,088 tests still pass (1,083 passed, 5 skipped). Reproduction: `scripts/br_chained_payout.py`; fix: `bug_reports/BR1_fix.diff`.
   - **Prediction P-D1:** Studio pays `successful_appeal_reward(bond)` on the bond it admitted (`fees.py:4481–4482`). So I expect H1 to **fail on D1's second payout**, with Studio at 2.5 × its bond and the simulator at 2.5 × 1,400. A match would mean Studio shares the simulator's rule.
4. **Studionet's pool is 20 validators.** Round 0 uses 5 and a first jury 7. A second validator jury is scheduled at 11 seats (`VALIDATORS_PER_ROUND`, `fees.py:24`), but only 8 unused validators remain. Studio runs a short jury in that case (`allow_short=True`, `base.py:1367`) and quotes `jury_count = min(scheduled, available)`. The bond still uses the scheduled size (`calculate_min_appeal_bond`, `fees.py:2872`). Predicted second bond: 11 × 200 = 2,200. In D3 the jury is scheduled at 13 seats after 5 + 11 have been used, so a short jury of about 4 is expected. to_sim.py gives the simulator the real votes, so a short jury is compared as it ran.
5. **Why S12 lost its leader-timeout appeal.** `process_leader_timeout_appeal` refunds the appeal with `appeal_committee_unavailable` when `leader_timeout_validators` is empty (`base.py:1253–1258`). D4 therefore waits 8 s after the decision and reads that field before it appeals. It funds one rotation per round, so the quote's replacement allowance is not zero.

## Scenarios (frozen)

Fee settings: leader 100, validator 200 time units in every scenario. Each scenario gets at most 3 tries (P1: 1). A try qualifies only if its recorded consensus attempts match the rule in `prereg/plan.json`. A scenario with no qualifying try is reported as **not produced**, with the reason, and is never simulated in its place. Every try is recorded and compared, qualifying or not.

| # | Path (Studio attempt names) | Lever | Funded | Appellants |
|---|---|---|---|---|
| D1 | Accepted → Validator Appeal Failed → Validator Appeal Successful → Accepted | `flag(sw)`; the switch is flipped only between the two appeals | rotations [0,0,0], appealRounds 2 | sender, sender |
| D2 | Accepted → Validator Appeal Failed → Validator Appeal Failed | `agree()` | rotations [0,0,0], appealRounds 2 | sender, sender |
| D3 | Undetermined → Leader Appeal Successful (replay ends in a validators timeout) → Validator Timeout Appeal Successful *or* Validators Timeout Appeal Failed | new `jury(a, b)`: a even → disagree; a odd, b even → validators spin; both odd → agree. a is flipped before the leader appeal, b before the jury appeal | rotations [0,0,0], appealRounds 2 | funder A, funder B |
| D4 | Leader Timeout → Leader Timeout Appeal Successful | `stall_if(sw)`, flipped after the timeout; appeal sent 8 s after the decision | rotations [1,1], appealRounds 1 | sender |
| D5 | the D1 path | `flag(sw)` | rotations [0,0], appealRounds **1**, so the second appeal is beyond the sender's quota | funder A (in quota), funder B (beyond quota) |
| D6 | funded recomputation | none | — | dropped (item 2 above) |
| P1 | Accepted → Validator Appeal Successful → Accepted, then a second appeal | `flag(sw)` flipped before the first appeal | rotations [0,0,0], appealRounds 2 | sender; refusal expected |

D3 and D4 run on separate contract instances (`lab_jury`, `lab_timeouts`), because studionet processes one contract's transactions in order and a 600-second stall would hold up the rest.

## Hypotheses and how each is judged

All comparisons are by role and quantity, never by address (the simulator abstracts identity). Studionet committees are 5 seats in round 0, not the 40-validator fixture, so only role-level quantities transfer. A match shows that Studio and the simulator agree, not that the Clarke consensus contracts do.

- **H1** (D1, D2, D4): on every compared round, the time units paid on the network equal the simulator's, and for every appeal the bond and the appellant payout are equal.
  - Network round amount = `settlement_rounds[r].timeUnitAmount` plus `bondDistributed` of any bond settled into round r. Simulator round amount = the round's leader and validator earnings. This is the rule from the earlier study's `compare.py`.
  - Appeal k = the k-th `appeal_bond_settlements` entry (bondIndex order) against the k-th simulator appeal round (APPEALANT cost and earned).
  - **Supported** if every compared quantity is equal in every produced H1 scenario. **Not supported** if any differs; each difference gets a minimal reproduction and a Bug Report draft. P-D1 above says I expect H1 to fail on D1's second payout.
- **H2** (D3): the jury appeal is priced and paid as a fresh validator jury (F-B01), not as the leader-timeout family.
  - **Supported** if all of these hold: the simulator labels the jury round `APPEAL_VALIDATOR_SUCCESSFUL` or `_UNSUCCESSFUL`, not `APPEAL_LEADER_TIMEOUT_*`; the network bond equals the simulator bond and equals 200 × Studio's scheduled jury size for that round; the payout is 2.5 × bond (success) or 0 (failure) on both sides; and H1's round rule holds on every round of D3.
- **H3** (D5): for each appellant other than the sender, the network net fee-side cost equals the simulator attribution ledger's consumed amount for that payer.
  - Network net = the sum of its bonds' `funding` minus the `fee_refund_settlements` credited to it.
  - Ledger = `core/attribution.py:settle_attribution` on the case that [`scripts/attribution_case.py`](scripts/attribution_case.py) builds. The mapping is frozen in that file's docstring: admissions from `appeal_bonds` (`extendsSchedule` → beyond quota), charges from the simulator's round FeeEvents, appellant profit, Studio's receipt fees as the opaque `executionBacking`, and Studio's actual overlay as the one routed overlay.
  - Bond principal is outside both sides. **Supported** if both funders are equal.
  - If Studio refuses the second funder's appeal, that refusal is the result, and H3 is reported as not testable.

Secondary, reported but not scored: the same comparison with the leader's vote forced to AGREE, the simulator's 24 invariants, and Studio's sender-bill identity.

## Negative controls

Offline, before freezing (results in `data/controls/`):

- **C1, harness drift.** The earlier study's recorded S06 and S07 go through this folder's comparator. Required: every round and appeal match. Result: **pass**, S06 2/2 rounds, S07 3/3 rounds, both appeals equal.
- **C2, comparator sensitivity.** A synthetic D1 record whose network side is written from the simulator's output. Required: the baseline matches, and the copy with the second appeal's bond raised by 1 unit is flagged on exactly that field. Result: **pass**, flagged `appeal 1 bond` only.
- **C3, F-B01 in reverse.** Each round-engine case of `f_b01_replay_origin_jury.json` is rewritten as a studionet-shaped record and run through to_sim.py unchanged. Required: labels, bond, payout, juror awards, vindication awards, dust, remedy awards and sender refund reproduce. Result: **pass, 4/4**. The all-idle case is a manual fixture that the simulator says its generic prepass cannot settle, so it is skipped by design.

Live: **S06r** and **S07r** re-run S06 and S07 on studionet. Required: they match 100%, as the originals did.

## Budget and keys

- About 60 signed transactions, with a hard cap of 70 enforced by the runner (`data/budget.json` counts deploys, writes and appeals). One try of everything is 24; every scenario at its maximum is 60.
- The new throw-away key roles are `deep-appeal-sender`, `deep-appeal-funder-a` and `deep-appeal-funder-b`. They live outside the repository and are never printed. Faucet calls are logged separately.
- Saved records have every validator `node_config` block reduced to its address.
