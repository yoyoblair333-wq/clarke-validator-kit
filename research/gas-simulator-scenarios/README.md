# Gas Simulator scenarios, forced on a live network: 13 controlled experiments on studionet

**The earlier [gas-simulator-testnet](../gas-simulator-testnet/) study watched what Bradbury happened to settle. This one sets each scenario up on purpose. A purpose-built contract, FeeLab, forces agreement, disagreement, leader or validator timeouts, and appeals that keep or flip the outcome. Ten of the thirteen designed scenarios were produced on GenLayer studionet (46 settled transactions in all). I read the fee settlement the network recorded and rebuilt the same consensus attempts in the Labs fee simulator (commit `101c31e`). In all 55 rounds the simulator paid exactly what the network paid, appeal bonds and appellant payouts included, and its 24 invariants held. The differences are in what studionet does around the simulator: which validators it cancels, how it counts the leader's own vote, and who funds the appellant's profit.**

Date: December 4, 2026. Network: studionet (chain 61999, `studio.genlayer.com/api`), via genlayer-py 0.19.2. All transactions were sent from a throw-away key.

## Key numbers

| | |
|---|---|
| Scenarios designed / produced on studionet | 13 / 10 (S12 produced up to an admitted appeal; S05 and S13, both "no majority", never occurred) |
| Settled transactions recorded and compared | 46 (55 consensus attempts, 276 validator receipts) |
| Rounds where the simulator's payout equals the network's | **55 of 55** (every transaction: 46 / 46) |
| Appeal bonds and appellant payouts equal | 5 / 5 appeals (bonds 1,400 and 2,300; payouts 0, 3,500, 5,750) |
| Simulator invariants passing | 46 / 46 |
| Sender bill = execution + time units × price + 15% overlay + appellant profit | 46 / 46 |
| Validator receipts cancelled by Studio's quorum short-cut (recorded `idle`) | 75 of 276 (27%) |
| Transactions that change if the leader's own vote is forced to AGREE (the on-chain convention) | 17 of 46 |

## Method

1. **One contract, many levers.** [`contracts/fee_lab.py`](contracts/fee_lab.py) is a GenVM contract whose only job is to steer consensus:
   - `agree()` is deterministic, so every validator re-executes it and agrees.
   - `vote(p)` makes each validator agree with probability p% (`os.urandom` inside the validator function). `vote(0)` forces a unanimous disagreement.
   - `flag(addr)` and `gate(addr)` read the parity of a balance through the network's own JSON-RPC. I flip that parity between the original round and the appeal with a 1-wei faucet call, so the appeal jury sees a different world from the first committee.
   - `stall(role)`, `stall_if(addr)` and `split()` spin until Studio's 600-second execution deadline stops them. That forces leader timeouts, validator timeouts and agree/disagree/timeout splits.
2. **Send and record.** [`scripts/run_scenarios.py`](scripts/run_scenarios.py) sends each scenario with explicit fee settings (leader/validator time units, funded rotations, funded appeal rounds). It appeals inside the 30-second window when the scenario needs it, waits for `FINALIZED`, and saves the complete `eth_getTransactionByHash` record to [`data/raw/`](data/raw/). Retried scenarios keep every try; [`data/scenarios/`](data/scenarios/) says which try qualified.
3. **What studionet exposes.** The fee record is `data.fee_accounting`. Per round it gives the rule applied and the time units paid (`settlement_rounds`), plus bonds (`appeal_bonds`, `appeal_bond_settlements`), refunds and the sender's charge. It does **not** give per-participant payouts or burns. Every consensus attempt in `consensus_history.consensus_results` carries the leader's receipt, the leader's own validation and each validator's vote.
4. **Rebuild in the simulator.** [`scripts/to_sim.py`](scripts/to_sim.py) turns each attempt into a simulator `Rotation`, each round into a `Round` and each appeal into an `Appeal`, and runs `process_transaction` and `check_all_invariants`. The mapping rules are documented at the top of the file. Two of them are choices:
   - Studio's `idle` becomes `TIMEOUT`, which is how Studio reveals it to Consensus.
   - The leader's vote is the leader's own validation vote as Studio recorded it. The alternative, forced `AGREE`, is run too and reported.
5. **Compare.** [`scripts/compare.py`](scripts/compare.py) compares time units paid per round. That is leader plus validators, plus any forfeited bond Studio distributes to them, because the simulator pays that inside the same round. It also compares the appellant's bond and payout, and checks the sender's bill.

## Results by scenario

Network amount / simulator amount, in time units (leader 100, validators 200 unless stated). Transaction ids open on studionet with `eth_getTransactionByHash`. Rows are compared rounds.

| # | Scenario (how it was forced) | Outcome on studionet | Rounds: network / simulator (simulator label) | Tx |
|---|---|---|---|---|
| S01 | Normal agree, `agree()`, three fee settings | Accepted | 100/200: **900/900** · 300/300: **1,200/1,200** · 30/600: **1,830/1,830** (NORMAL_ROUND) | `0xc68c684e52…`, `0x298cabc559…`, `0xe2ed608b55…` |
| S02 | Majority agree, disagreeing minority, `vote(60)`, 3 tries | Accepted (try 3); try 1 ended MAJORITY_DISAGREE | **700/700**, all three tries match | `0xf3cda99276…` |
| S03 | Disagreement, no rotation funded, `vote(0)` | Undetermined | **700/700** | `0xe951b246ae…` |
| S04 | Disagreement, 2 rotations funded, `vote(0)` | Leader Rotation ×2 → Undetermined | **1,600/1,600** (in the simulator, each rotated-out leader gets 50) | `0x8e4947d340…` |
| S05 | No majority from agree/disagree only, `vote(50)`, 6 tries | Never: 6 × MAJORITY_AGREE/DISAGREE | all 6 tries match; see edge case 7 | `S05_no_majority_try1…6` |
| S06 | Validator appeal, outcome kept, `agree()` + appeal | Accepted → Validator Appeal Failed | r0 **700/700** · r1 **2,800/2,800** (1,400 fee + 1,400 forfeited bond; APPEAL_VALIDATOR_UNSUCCESSFUL); bond 1,400 = 7 × 200 | `0xc30c2a95e1…` |
| S07 | Validator appeal, outcome flipped, `flag()` + switch + appeal | Accepted → Validator Appeal Successful → Accepted | r0 **0/0** (SKIP_ROUND) · r1 **1,200/1,200** · r2 **2,500/2,500**; appellant paid **3,500 = 2.5 × 1,400** on both sides | `0xe748d7d39b…` |
| S08 | Undetermined, leader appeal succeeds, `gate()` + switch + appeal | Undetermined → Leader Appeal Successful | r0 **0/0** · r1 **0/0** · r2 **1,300/1,300**; bond 2,300, appellant paid **5,750 = 2.5 × bond** | `0x3274711894…` |
| S09 | Undetermined, leader appeal fails, `vote(0)` + appeal | Undetermined → Leader Appeal Failed | r0 **700/700** · r2 **3,598/3,598** (1,300 fee + 2,298 of the 2,300 bond; SPLIT_PREVIOUS_APPEAL_BOND) | `0x4e9ad36ffc…` |
| S10 | Leader timeout, 1 rotation funded, `stall("leader")` | Leader Timeout (no rotation used) | **50/50** (LEADER_TIMEOUT_50_PERCENT) | `0x5967ee9d93…` |
| S11 | All validators time out, `stall("validators")` | Validators Timeout | **1,100/1,100** | `0x4229dfd788…` |
| S12 | Leader timeout, then appeal succeeds, `stall_if()` + switch + appeal | Leader Timeout. The appeal was sent 5 s after the decision and admitted, then rolled back with its bond refunded (`appeal_committee_unavailable`); see edge case 5 | **50/50** | `0xcff06f6f9e…` |
| S13 | No majority from an agree/disagree/timeout split, `split()`, 6 tries | Never: 4 × Validators Timeout, 1 × Accepted, 1 × Undetermined | all 6 tries match (700, 1,100, 700, 700, 700, 700) | `S13_no_majority_split_try1…6` |

Every other recorded transaction also matches: the probes, the extra tries, the transactions whose appeal missed the window, and six sent by a runner I stopped and restarted (`X_*`; one of them, `X_extra_4abe8795`, is a second successful leader appeal with the same 2,300 bond and 5,750 payout). The full list is in [`results/comparison.txt`](results/comparison.txt).

## Edge cases found

1. **Studio cancels the slowest validators once the outcome is fixed, and they go unpaid.** When the remaining votes can no longer change the result, Studio cancels the validators still running and records them as `idle` (`CONSENSUS_VALIDATOR_QUORUM_REACHED`, 0 ms). This hit 75 of 276 validator receipts (27%). For the outcome, Studio's source (`determine_consensus_from_votes`) counts `idle` as disagreement. For fees it counts it as a timeout, so a cancelled validator is outside an agree majority and unpaid. The simulator, given the same convention, burns its `validatorsTimeout`; studionet does not report burns. Rounds in which every validator that finished agreed therefore paid 700, 900 or 1,100 units at the same 100/200 setting, depending on how many were cancelled first. In S11 it went the other way: two validators cancelled after 0 ms were paid as members of the timeout majority, while the three that ran the full 600 seconds were paid the same.
2. **The leader can vote against its own receipt on Studio.** Studio has the leader validate its own proposal, and in FeeLab's steering methods that check often votes against it: `disagree` in 23 and `timeout` in 4 of the 46 attempts with a leader's own validation. Studio then settles the leader's validator share by that vote. The simulator's path generator, and the on-chain convention it documents, treat the proposal as the leader's implicit AGREE. Forcing that convention changes the payout in 17 of 46 transactions, by at least one validator fee. In S03 it even changes the outcome class: with the leader counted as AGREE, 1 agree / 2 disagree / 2 timeout is no majority, and everyone is paid (1,100 instead of 700).
3. **The appellant's profit comes out of the sender's deposit.** In both successful appeals the sender's charge contains `appeal_profit_spent`: 2,100 = 1.5 × the 1,400 bond (S07) and 3,450 = 1.5 × 2,300 (S08). With it the sender identity holds exactly. Without it, those two transactions are the only ones that don't balance. The appellant receives 2.5 × the bond on both studionet and the simulator, which is the ratio the [appeal-economics study](../appeal-economics/) found on chain 4221. On Studio, the extra 1.5× is visibly billed to the original sender.
4. **A funded rotation is not used after a leader timeout.** S10 funded one rotation. The leader timed out after 600 seconds, and the transaction stopped at `Leader Timeout` with no second leader. It was charged 50 units (half the leader fee) plus 8 overlay, 58 wei in all at studionet's price of 1 wei per unit. The simulator agrees (LEADER_TIMEOUT_50_PERCENT). Ten minutes of a leader slot cost the sender 58 wei, which echoes the [timeout-economics](../timeout-economics/) finding that failing transactions were nearly free.
5. **A leader-timeout appeal had no committee to run.** In S12 the appeal was sent 5 seconds after the Leader Timeout decision and was admitted. Studio then refunded its 1,100-unit bond (`refunds`: reason `appeal_committee_unavailable`) and finalized the Leader Timeout. On studionet the timed-out round records only the leader, because the validators never ran. The simulator has the same rule from the other side: `path_to_transaction` refuses a leader-timeout appeal against a round with one member or fewer (`CanNotAppeal`, mirroring `RoundsCreation.createNewLeaderTimeoutAppealRound`). So on studionet a leader timeout ends the transaction, and the "leader-timeout appeal" paths in the simulator cannot be exercised there.
6. **Time units are not wall-clock seconds.** In S11 Studio reports `validatorTimeunitsUsed` = 1,800 (three validators × 600 s) but pays 1,000 validator units (5 × 200). The allocation caps what is paid; the time actually spent doesn't.
7. **"No majority" can't come from agree and disagree alone.** With five seats, Studio's tally always finds a majority among agree and disagree+idle, so six tries of `vote(50)` never gave NO_MAJORITY. A split needs real timeouts, so S13 has each seat agree, disagree or stall with odds of 1/3. That should give a no-majority split about 37% of the time. In six tries it never did: four ended with three or more timeouts (Validators Timeout), one Accepted and one Undetermined. All six match the simulator. I did not find out why three-timeout rounds came up more often than the odds suggest. NO_MAJORITY was not produced.
8. **A forfeited leader-appeal bond leaves dust.** In S09 the 2,300 bond was split among the replay's aligned validators: 2,298 was distributed and 2 went back to the sender (`senderRefund`). The simulator reproduces the 3,598 exactly.
9. **GenVM's clock does not move inside a non-deterministic block.** The first probe tried to wait 20 seconds with `time.time()`. The loop never ended, and the leader was cut off at 600 seconds. A contract can't use wall-clock waits.
10. **The 30-second appeal window is hard to hit through the public RPC.** A full `eth_getTransactionByHash` took 3–17 s, and `gen_estimateLatestAppealCharge` sometimes timed out. Seven recorded appeal attempts missed the window (one was rejected with `CanNotAppeal`) before the runner switched to the 0.3 s `gen_getTransactionStatus`, skipped the quote and over-paid. Studio refunds the surplus (16,718 and 17,700 units recorded as `surplusRefund`). All the missed tries are kept and compared.
11. **The 15% overlay is the developer/DAO share.** On every transaction, overlay = ⌊units × 1500 / 8500⌋. That is the same 85/10/5 rounding the [fee-split study](../fee-split/) found on Bradbury, now confirmed on a network where it can be set up on purpose.

## Recommendations

1. **Studio: put per-participant payouts and burns in `fee_accounting`.** Round totals let a simulator be checked, but not one validator's pay. Edge cases 1 and 2 would be visible directly with per-participant data.
2. **Studio/Consensus: settle the leader's own validation consistently.** Either Studio adopts the implicit-AGREE convention, or the simulator gains a "leader validates its own receipt" mode and a test vector for it.
3. **Don't treat a quorum cancellation as a timeout in fees.** A validator stopped by the network because its vote no longer mattered did nothing wrong. Pay it (or at least don't penalize it), and give it its own vote code so explorers can tell it from a real timeout.
4. **Document who funds the appellant's profit.** On Studio it is the original sender's deposit. If Bradbury does the same, it answers the gap the appeal-economics study could not trace; if not, the two should be aligned.
5. **Add three cases to the simulator's test vectors:** a leader timeout with a funded but unused rotation; a validators-timeout round in which cancelled validators share the timeout majority; and the 2-unit dust refund of a forfeited leader-appeal bond.
6. **SDK: an appeal path that does not depend on a slow quote round trip.** `appeal_transaction` quotes first, and on a congested RPC the quote alone can use most of the 30-second window.

## Reproduce

```bash
git clone https://github.com/genlayerlabs/genlayer-fee-distribution-simulator sim   # commit 101c31e
pip install -r sim/requirements.txt pytest
# compare the published snapshot (no network needed)
SIM=sim python scripts/compare.py          # writes results/comparison.{txt,json}
SIM=sim pytest -q tests/
# produce the scenarios again (needs genlayer-py >= 0.19 and a studionet connection)
python scripts/run_scenarios.py deploy && python scripts/run_scenarios.py fast
python scripts/run_scenarios.py slow       # ~10 min per timeout
python scripts/run_scenarios.py split      # ~10 min per try
```

A new run will produce new transactions with different validators, so amounts can differ (for example in how many validators were cancelled). What should hold is the match between the network and the simulator on the new data.

## Limits

- **Studionet is not Bradbury.** It runs Studio's Python implementation of consensus and of the fee settlement, with LLM-backed simulated validators, a 600-second execution deadline and a 30-second appeal window. A match here means the Labs simulator and Studio's settlement agree. Bradbury's contracts were checked in the earlier study.
- **Round totals, not addresses.** Studionet reports what each round paid in total, not to whom, and no burns. Per-participant amounts in `results/comparison.json` are simulator output.
- **Two mapping choices.** `idle` → TIMEOUT, and the leader's recorded vote. Both are stated above; the alternative for the leader is run and reported.
- **Not produced:** NO_MAJORITY from agree/disagree votes alone (impossible by Studio's tally, edge case 7); any leader-timeout appeal round; a validators-timeout appeal (not attempted); deterministic violations (not attempted). NO_MAJORITY from an agree/disagree/timeout split was attempted 6 times without success (edge case 7), and a leader-timeout appeal was admitted but rolled back (edge case 5).
- **Small sample.** 46 transactions, sent on December 4, 2026. Randomised scenarios (S02, S05, S13) were retried until they qualified, and every try is kept.
- **Price.** studionet locks 1 wei per time unit, so the time-unit layer is tiny in GEN next to the execution fee (about 7.9 × 10¹³ wei per attempt). This study compares units, as the simulator does.

## Files

- `contracts/fee_lab.py`: the steering contract (`fee_lab_v1.py` was deployed for S01–S12, `fee_lab_v0_probe.py` for the probes; the current file adds `split()`).
- `scripts/run_scenarios.py`, `scripts/lab.py`: send, appeal and record. `scripts/to_sim.py`, `scripts/compare.py`: rebuild and compare. `scripts/manifest.py`: freeze the snapshot.
- `data/raw/*.json`: full studionet records. `data/scenarios/*.json`: what each run did (switch flips, appeal timing, which try qualified). `data/runs.json`: contracts, switch addresses, sender.
- `results/comparison.txt`, `results/comparison.json`: the comparison, including simulator per-participant output.
- `tests/test_scenarios.py`: snapshot integrity, sender identity, network-vs-simulator match, the leader-convention effect, and an offline mapping test.

---
Part of [clarke-validator-kit](../../README.md) · by Blair White / ForeignRiches Capital (Clarke validators "ForeignRiches Capital | I" and "| II").
