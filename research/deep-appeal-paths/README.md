# Deep appeal paths, forced on studionet: chained appeals, replay-origin juries and funder attribution against the October simulator

**The earlier [gas-simulator-scenarios](../gas-simulator-scenarios/) study forced 13 single-appeal scenarios on studionet, and the Labs fee simulator paid exactly what the network paid. This study goes further down the appeal tree on studionet (30 transactions, December 5, 2026):**

- **two appeals on one transaction;**
- **a validator jury called on a leader replay that timed out (the simulator's October F-B01 rule);**
- **a second appeal paid for by a different address (the N-B02 funder rule).**

**Every appeal bond agreed between the two stacks. The money did not always agree, in three places:**

- **The simulator under-pays the winner of a second appeal: 3,500 instead of 5,500. This is a one-line bug, found offline before the run and confirmed live.**
- **Studio pays a timed-out leader replay that the jury threw out; F-B01 says to skip it.**
- **Studio refunds the second funder everything and bills the original sender for that funder's appeal.**

**Two more things came up. Studio can never run a leader-timeout appeal: it charges the bond, then refunds it. And the "succeed, then appeal again" path is refused, as both stacks' rules say.**

Status: **done.** Pre-registered in `PREREG.md` (sha256 `ad1c56ba…9b09`, pushed in `8e096346` before the first transaction). Amendments A1–A3 are in `PREREG_AMENDMENTS.md`. Simulator `101c31e`; Studio `v0.123.6`; the mapping to simulator inputs is the earlier study's `to_sim.py`, unchanged (sha256 checked by `verify.py`). Network: studionet (chain 61999). Sent from throw-away keys (`deep-appeal-*`).

## Key numbers

| | |
|---|---|
| Scenarios designed / produced | 6 + probe / D1, D2, D3, D5 and P1 produced; D4 not produced in 3 tries (Studio bug BR2); D6 dropped (Studio has no funded recomputation) |
| Signed transactions | 30 (4 deploys, 11 writes, 15 appeals) of about 60 budgeted, hard cap 70; plus 14 faucet calls |
| Settled transactions compared | 11; 7 match exactly by the frozen rule |
| Appeal bonds equal, network vs simulator | **9 / 9** (1,400, 2,200, 2,300, 2,600) |
| Appellant payouts equal | 7 / 9; the two that differ are BR1 (D1, D5: 5,500 on studionet vs 3,500 in the simulator) |
| H1 / H2 / H3 | **not supported / not supported / not supported** (details below) |
| Negative controls | earlier S06/S07 5/5 rounds; 1-unit bond change caught; F-B01 reference cases 4/4 through `to_sim.py` in reverse; S06 and S07 re-run live: 100% |

## What was found

1. **The simulator pays the second appellant from the first appeal's bond (BR1, simulator).** Path: validator appeal fails, then a second validator appeal on the same result succeeds. Studionet charged 2,200 and paid **5,500** (2.5 × 2,200) in both D1 and D5. The simulator charges 2,200 but pays **3,500** (2.5 × the first appeal's 1,400). `appeal_validator_successful.py` computes the payout bond without `appeal_round_index`, and all 24 invariants pass. I found it offline, pre-registered the prediction, and studionet confirmed it. The one-line fix ([`bug_reports/BR1_fix.diff`](bug_reports/BR1_fix.diff)) gives 5,500 and keeps the simulator's suite green (1,083 passed, 5 skipped).
2. **Studio pays the leader replay that a validator jury overturned (BR3, Studio vs F-B01).** In D3 the full F-B01 route happened on studionet: Undetermined, then a leader appeal whose replay timed out, then a validator jury, sent by a second funder, that overturned the timeout. Bonds (2,300 and 2,600) and payouts (5,750 and 6,500) agree with the simulator. The 2,600 jury bond is exactly F-B01's figure, although only 8 of the 13 scheduled jurors existed on studionet. But Studio pays the overturned replay **2,300** units from the sender, and the simulator skips it, as F-B01 says. Studio's skip rule leaves any round recorded under an appeal's name alone, and Studio records the replay as `Leader Appeal Successful`.
3. **Studio bills the sender for a beyond-quota funder's appeal (H3, Studio vs N-B02).** In D5, funder B's appeal went beyond the sender's one funded appeal round and succeeded. Studionet refunded funder B every wei of its appeal funding. The sender's deposit paid the jury, the replacement round, its execution and the 3,300 appellant profit. The simulator's attribution ledger charges funder B for all of that. Funder A (in quota, failed) is 0 on both sides.
4. **No leader-timeout appeal can run on Studio v0.123.6 (BR2, Studio).** All three D4 tries were admitted, charged a 2,200 bond, and then refunded as `appeal_committee_unavailable`. That happened although the timed-out round's committee (4 validators) was stored before each appeal. The worker's appeal claim query never loads `leader_timeout_validators`, so the check at `base.py:1253` always sees it empty. This is also why the earlier S12 failed.
5. **Agreements.** The literal "succeed, then appeal again" order (P1) was refused with `CanNotAppeal`, which is what both stacks' rules say. S06 and S07 re-run live match 100%. Leaving aside BR1, every amount on the chained paths agrees in order. The only other difference is numbering: Studio leaves a zero-fee `empty_round` between two validator appeals, and `to_sim.py` does not (amendment A3).
6. **Before the run.** Studio has no funded recomputation to test (D6 dropped). Its only recomputation is a rewind that wipes history and spends no rotation allowance. Studionet stalled one transaction for over 20 minutes (amendment A2); it later finalized, and the scenarios moved to a fresh copy of the contract.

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
- **One try each.** D1, D2, D3 and D5 each qualified on their first try. Single transactions show what the code does; they say nothing about rates.

## Files

- `PREREG.md`, `PREREG.sha256`, `prereg/plan.json`, `prereg/wording_hashes.json`: the frozen plan.
- `contracts/fee_lab_deep.py`: the steering contract.
- `scripts/`: `run_deep.py` and `lab_deep.py` (live arm), `compare_deep.py`, `attribution_case.py`, `summarize.py` and `vectors.py` (analysis), `controls.py` and `f_b01_reverse.py` (negative controls), `br_chained_payout.py` (BR1), `run_live.sh` and `manifest.py`.
- `data/controls/`: offline control results. `data/synthetic/D1_synthetic.json`: the clearly synthetic record behind control C2.
- `data/raw/`: every studionet record (validator configuration removed). `data/scenarios/`: what each try did and which try qualified. `data/runs.json`, `data/budget.json`: contracts, accounts, transaction count.
- `results/`: `comparison.{txt,json}` (every try) and `summary.json` (the scenario table and the verdicts).
- `consensus_vectors/studionet_deep_appeal_paths.json`: one case per produced path, in the simulator's own sidecar layout (`schemaVersion` 2). Observed values are kept apart from simulator-computed per-seat awards. The simulator's conformance script (`scripts/12_check_consensus_vector_conformance.py`) reads the older `*_compressed.json` pattern files, so this sidecar drops into `consensus_vectors/` beside `f_b01_replay_origin_jury.json` rather than into that script.
- `bug_reports/`: BR1 (simulator, with fix), BR2 (Studio), BR3 (Studio vs F-B01).
- `RESULTS.md`: tables per scenario and hypothesis. `PREREG_AMENDMENTS.md`. `verify.py`, `MANIFEST.sha256`.

---
Part of [clarke-validator-kit](../../README.md) · by Blair White / ForeignRiches Capital (Clarke validators "ForeignRiches Capital | I" and "| II").
