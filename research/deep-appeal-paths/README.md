# Deep appeal paths, forced on studionet: chained appeals, replay-origin juries and funder attribution against the October simulator

**The earlier [gas-simulator-scenarios](../gas-simulator-scenarios/) study forced 13 single-appeal scenarios on studionet and found the Labs fee simulator paid exactly what the network paid. This study goes further down the appeal tree: two appeals on one transaction, a validator jury called on a leader replay that timed out (the simulator's October F-B01 rule), and a second appeal paid for by a different address (the N-B02 funder rule). Before sending anything I read both code bases and ran the simulator offline. Three things came out of that. First, the simulator pays the second appellant in a chain of validator appeals from the first appeal's bond: 3,500 instead of 5,500. That is a one-line bug with a checked fix. Second, the spec's literal "successful appeal, then appeal again" path is forbidden by both Studio and the simulator. Third, Studio has no funded recomputation to test. The live studionet arm is frozen and ready but has not been run yet, because studionet was in use by another study.**

Status: **pre-registered, offline arm done, live arm prepared and not run.** Date: December 5, 2026. Simulator `101c31e`; Studio `v0.123.6`; the mapping to simulator inputs is the earlier study's `to_sim.py`, unchanged (sha256 checked by `verify.py`).

## Key numbers (offline)

| | |
|---|---|
| Scenarios designed | 6 (D1–D6) plus one probe (P1); D6 dropped before any transaction |
| F-B01 reference cases reproduced through `to_sim.py` in reverse | **4 / 4** (the fifth is a manual fixture the simulator itself says it cannot settle) |
| Earlier S06 and S07 records through this comparator | 5 / 5 rounds, 2 / 2 appeals |
| Comparator catches a 1-unit change in the second appeal's bond | yes, and only that field |
| Simulator: chained successful validator appeal, bond / payout | **2,200 / 3,500** (2.5 × the *first* bond); with the fix 2,200 / 5,500 |
| Simulator tests with the fix applied | 1,083 passed, 5 skipped, 0 failed |
| Studionet transactions sent | **0** (budget about 60, hard cap 70) |

## What was found before any transaction

1. **The simulator pays a chained appeal from the wrong bond.** Take the path `AGREE → validator appeal fails → validator appeal succeeds`. The second appellant is charged 2,200 (11 × 200) but paid 3,500, which is 2.5 × the first appeal's 1,400. `appeal_validator_successful.py` computes the bond without `appeal_round_index`, while the failed-appeal file passes it. All 24 invariants pass, so nothing in the simulator catches it. The draft report, reproduction and one-line fix are in [`bug_reports/`](bug_reports/). The live D1 scenario will show which rule Studio follows. Studio's code pays 2.5 × the bond it admitted, so I pre-registered that H1 should fail on D1's second payout.
2. **"Succeed, then appeal again" is impossible on both stacks.** After a successful validator appeal, Studio refuses any further appeal (`has_terminal_validator_appeal` → `CanNotAppeal`), and the simulator's `is_protocol_valid_path` forbids it too. So D1 and D2 were frozen as the chain both stacks allow: a failed appeal, then a second appeal on the same result. The literal order is kept as a one-transaction probe (P1) that should be refused.
3. **There is no funded recomputation on Studio (D6 dropped).** Studio's only recomputation is the rewind of later transactions after a successful appeal. It wipes their history and resets their rotation count, spends no rotation allowance and keeps no earlier generation. No RPC method reaches it. The simulator's model (September 14, `28c62a0`) keeps every generation and spends one rotation per replay.
4. **Studionet's 20-validator pool is too small for a full second jury.** The second validator jury is scheduled at 11 seats, but only 8 validators are unused after 5 + 7. Studio runs a short jury and still prices the bond at 11 seats. In D3 the jury is scheduled at 13 seats after 16 validators have been used, so it will run with about 4. The comparison uses the jury that actually ran.
5. **Why the earlier S12 lost its leader-timeout appeal.** Studio refunds such an appeal with `appeal_committee_unavailable` when the stored committee of the timed-out round is empty. D4 waits 8 seconds after the decision, checks that field, and funds a rotation per round.

## Method

1. **Contract.** [`contracts/fee_lab_deep.py`](contracts/fee_lab_deep.py) has every FeeLab method from the earlier study plus `jury(a, b)`. That lever reads two balance parities. While a is even, every validator disagrees, so round 0 ends Undetermined. Once a is odd and while b is even, the validators spin until Studio's deadline, so the leader-appeal replay ends in a validators timeout. Once both are odd, the validators agree, so the jury overturns the timeout. That reaches the F-B01 route `LEADER_APPEAL_* → LEADER_RECEIPT_MAJORITY_TIMEOUT → VALIDATOR_APPEAL_*`.
2. **Scenarios** (frozen in [`PREREG.md`](PREREG.md) and [`prereg/plan.json`](prereg/plan.json)):
   - **D1:** a failed validator appeal, then a successful one.
   - **D2:** a failed validator appeal, then a second failed one.
   - **D3:** Undetermined, then a leader appeal whose replay times out, then a jury appeal sent by a second funder.
   - **D4:** a leader timeout, then an admitted leader-timeout appeal.
   - **D5:** the D1 path with funder A inside the sender's quota and funder B beyond it.
   - **P1:** the literal D1 order, expected to be refused.
   - **S06r and S07r:** re-runs of the earlier S06 and S07.
   Each scenario gets up to 3 tries. A scenario that never occurs is reported as not produced.
3. **Runner.** [`scripts/run_deep.py`](scripts/run_deep.py) follows each scenario's frozen steps: flip a switch, send, wait for a decision, appeal from the named key role. It records every try in full and stops at the hard cap of 70 signed transactions. Validator configuration blocks are removed from saved records.
4. **Comparison.** [`scripts/compare_deep.py`](scripts/compare_deep.py) rebuilds each record with `to_sim.py` (unchanged) and compares by role:
   - time units per round, with forfeited bonds included as the earlier study did;
   - every appeal's bond and payout, in order;
   - for D5, each funder's net cost against the simulator's attribution ledger. [`scripts/attribution_case.py`](scripts/attribution_case.py) builds the ledger input, and its mapping is frozen in that file.
5. **Vectors.** [`scripts/vectors.py`](scripts/vectors.py) writes `consensus_vectors/studionet_deep_appeal_paths.json`, one case per produced path, in the field layout of the simulator's own sidecars (`schemaVersion` 2). Observed and simulated values are kept apart.

## Run the live arm

```bash
bash research/deep-appeal-paths/scripts/run_live.sh
```

It clones the simulator at `101c31e` into `research/deep-appeal-paths/sim` if `SIM` is not set. It runs `scripts/run_deep.py all` through `uv` with genlayer-py 0.19.2, which uses about 60 transactions and takes up to about 90 minutes because D3 and D4 each wait out a 600-second timeout. Then it writes `results/`, the vector file and `MANIFEST.sha256`, and runs `verify.py`. The runner is resumable.

## Verify

```bash
python3 -I research/deep-appeal-paths/verify.py                       # integrity, wording, keys, scrub
SIM=/path/to/sim python3 -I research/deep-appeal-paths/verify.py      # + controls, BR1 and every number recomputed
```

Without a simulator checkout the simulator checks print SKIP with the reason, as do the live checks until the live arm has run.

## Limits

- **Studionet is not Bradbury.** Studio's Python settlement runs it, with 5-seat first committees and a 20-validator pool, far from the simulator's 40-validator fixture. Only role-level quantities transfer. A match means Studio and the simulator agree, not that the consensus contracts do.
- **Round totals, not seats.** Studionet reports what each round paid, not to whom. Per-seat amounts in the vector file are simulator output and are labelled as such.
- **The H3 ledger input is a mapping.** Studio's records do not use the simulator's attribution schema. The mapping is frozen in `scripts/attribution_case.py`, and a divergence there may come from the mapping as much as from either stack.
- **Not yet run.** No number in this folder comes from a new studionet transaction.

## Files

- `PREREG.md`, `PREREG.sha256`, `prereg/plan.json`, `prereg/wording_hashes.json`: the frozen plan.
- `contracts/fee_lab_deep.py`: the steering contract.
- `scripts/`: `run_deep.py` and `lab_deep.py` (live arm), `compare_deep.py`, `attribution_case.py`, `summarize.py` and `vectors.py` (analysis), `controls.py` and `f_b01_reverse.py` (negative controls), `br_chained_payout.py` (BR1), `run_live.sh` and `manifest.py`.
- `data/controls/`: offline control results. `data/synthetic/D1_synthetic.json`: the clearly synthetic record behind control C2.
- `bug_reports/`: the BR1 draft and fix.
- `RESULTS.md`: the results so far. `verify.py`, `MANIFEST.sha256`.

---
Part of [clarke-validator-kit](../../README.md) · by Blair White / ForeignRiches Capital (Clarke validators "ForeignRiches Capital | I" and "| II").
