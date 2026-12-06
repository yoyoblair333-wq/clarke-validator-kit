# Pre-registration: Studio's fee settlement against the Labs fee simulator, path by path, offline

Frozen before the first comparison between the two code bases. Nothing below was chosen after seeing a differential result. The only code that has run against both code bases so far is the calibration gate (section 6), which compares each side with its own published vectors, not with the other side.

## 1. Question

Does GenLayer Studio's fee settlement (`backend/protocol_rpc/fees.py`, `settle_fee_accounting`, at tag `v0.123.6`) pay, refund and charge the same amounts as the Labs fee-distribution simulator (`genlayer-fee-distribution-simulator` at `101c31e`) on every consensus path the simulator generates? Both are imported in-process. There is no network, no database and no node. Transactions sent: 0.

## 2. Pinned inputs

| Input | Pin | sha256 |
|---|---|---|
| genlayer-studio | tag `v0.123.6`, commit `41c7366b4384e6d2f50133d51b3c242bf50282af`, tree `25c585c1399ee36bff96188f764093d375a60c29` | |
| `backend/protocol_rpc/fees.py` (7,332 lines) | | `6ec18599ee91ceeae365b1c80d5df0d9cf12fbfb97d10de0520d7b6fc12e450c` |
| `backend/consensus/history.py` | | `0769295c5da8d74b9e7a5710beecf8bcf4fa0b257d5a54304759430acf54aade` |
| `backend/consensus/types.py` | | `32f20164a1d5459c5d4b2350f0687a39a4aa2ae332375b6e835009b0bf80d790` |
| `backend/node/genvm/origin/fees.py` | | `c28c179176676fbd3f94a04a920bce6ffc3e02912467b75137640583ce576488` |
| `backend/consensus/decisions.py` (label source for the mapping) | | `ab085c3af504f9905b3e1a5573be2b73c1a03f0a8a919f51061d66d1dbea4865` |
| `tests/unit/test_studio_fees.py` | | `1eff1d3ea3354cdaeec9a523325712ff4a8630d0c8336339fb5f56db4e7855f8` |
| `tests/fixtures/fee_simulator_appeal_quotes.json` (27 quotes) | | `f4cf3e8ce13f672efeea50e9b718c6a9a3c1722ec4db27d75081d2bb8a635ff3` |
| genlayer-fee-distribution-simulator | commit `101c31ea73c393ff1de546bdadf4addd520a56cd`, tree `f9993f5c0c40f63b221d32c720782c70a5de27c5` | |
| `src/fee_simulator/core/path_to_transaction.py` | | `4192660f8033012b7674b9a170283a131cf2fa2a3c6d476ef5e9c8aa7653daf7` |
| `.../path_analysis/path_generator.py` | | `dbc142db93b6b808bff6cdd5a310d9664f9314c6905df68f4e66ba8e562a0d59` |
| `.../state_machine/graph.py` | | `bf31437758bf9ddd6a1a74482ec6d6bfed842e2eaa88bbbf99f9ed3550230b81` |
| `src/fee_simulator/core/transaction_processing.py` | | `a705d2d26aa2011c4b750eb617e52bfde8cb43cc4addc122f8b4e86b90d1f903` |
| `src/fee_simulator/core/replay_origin_jury_vectors.py` | | `82a39ed4426e10cfe757aa6e6afaedff629519b67b6f135773aefba75fedbea8` |
| `research/deep-appeal-paths/bug_reports/BR1_fix.diff` (for NC2) | | `2cdefe6956608ab50db11e02cc60505aaad123b93351999dde4f15c091760443` |
| `data/paths_2_8.json` (this folder) | 1,472 paths; sha256 of the compact list `ba2c4a0c68113707dbc1d056fb34840956804cb1c26f2edb6c8e44279403ed07` | `8e82eeb05183116a65076e7bbd7e803a7ca706f8e155f9e1424b95da2a837557` |
| `scripts/adapter.py` | | `67b390e0df76cd6dd81b2d20a680211e2bdaedb6120fa44a1e25dabe1b9a8a07` |
| `scripts/compare.py` | | `5d0f01899642c94a2d0caf118203eba027edcbc7eed7e435213b0da8909189a2` |
| `scripts/run_differential.py` | | `61908243d46938294532e38f16e822d81cdba5ce0769343ff03a654aac81f534` |
| `scripts/calibration.py` | | `15453a9e0d6139a9bf8b64a5adf49878f2a2f8c0e269cb15098a9a2d6828fd0b` |
| `results/calibration.json` (gate result, section 6) | | `8e615ff719b9f4f7f06065f4e3ae75d1aaad4f3484cbdc0ef421ee4875cfbf28` |

Environment: Python 3.13, a virtual environment with `rlp`, `eth_abi`, `eth_hash` + `pycryptodome` (Studio's fee module) and `pydantic` 2 (the simulator).

## 3. Path set

- **Main set:** every START→END path of 2 to 8 transitions from the simulator's `generate_all_paths(TRANSACTION_GRAPH, PathConstraints(2, 8, START, END))`: **1,472 paths** (the set the kit's `fee-simulator` sweep used). By appeal count: 5 with no appeal, 29 with one appeal, 1,438 with two or more (chained). 654 contain a replay-origin jury (a validator appeal whose source decision is a leader-appeal replay). 175 distinct appeal signatures.
- **Funder variant:** the 1,438 chained paths again, with a distinct appellant address per appeal (funder attribution).
- **Replay-origin variant:** the simulator's own `replay_origin_jury_vectors()` round-engine-generated cases (4 paths, its 40-address pool, its per-appeal funders). The fifth case there is a manual admission fixture that the round engine cannot settle and is out of scope.
- Addresses: `0x…0001` to `0x…07d0` (2,000), sender = last, appellant(s) = second-to-last and downwards. Leader 100, validators 200 time units. No funded rotations (the generator's default).

## 4. The adapter (simulator path → Studio inputs)

`scripts/adapter.py` holds the full mapping table, each row with the Studio line that defines the record shape. In short:

- Normal nodes map to `Accepted`, `Undetermined` (also `MAJORITY_DISAGREE`: Studio has no separate disagree status, and with no funded rotation a disagree majority ends Undetermined), `Validators Timeout` and `Leader Timeout`.
- A validator appeal becomes one entry with the jury's receipts. It is labelled `Validator [Timeout] Appeal Successful/Failed` according to the decision it appeals.
- A leader or leader-timeout appeal and its replay become **one** entry carrying the replay's receipts, as Studio stores them (`history.py:21-27`). Studio numbers it previous+2. A replay that times out keeps the appeal's label (`decisions.py:168,174,246`).
- `Leader Timeout Appeal Successful` is the fee module's own label (`fees.py:1013`). Studio's state machine writes `Accepted` for that case (`decisions.py:356`) and returns the appeal label (`:473`). The adapter uses the fee-module label, because the question is what the fee module settles.
- Votes keep their value. The leader's proposal is a leader receipt plus its own validation receipt, with the simulator's implicit AGREE.
- Schedule: leader/validator units from the simulator budget. `appealRounds` = the simulator budget's `appealRounds` (every appeal pre-funded by the sender, as the simulator assumes). Rotations are zeros and every other field is 0. `StudioFeePolicy()` defaults apply (raw time units, no overlay). Deposit = `required_fee_deposit` for 5 initial validators.
- Each appeal is admitted through `record_appeal_bond` with amount = the exact `calculate_appeal_charge` quote. `current_round` = `completed_consensus_round_index` of the history so far, the same function Studio's admission uses (`endpoints.py:2893`). `status` = the latest decision's status. The pool-dependent arguments are None (the simulator's pool is unbounded). `leader_timeout_live_seats` = the timed-out committee size.
- Settlement: `settle_fee_accounting(actual_final_round = completed_consensus_round_index(full history), num_of_validators=5, consensus_history=…)`.

## 5. Comparison rule (exact integers; `scripts/compare.py`)

Per path:

- **F1 round payout:** for each simulator round i, what leaders and validators earned (simulator) vs Studio's `timeUnitAmount` + forfeited bond distributed in that round + leader-timeout bond split paid in that round, at the mapped Studio round. A Studio round not mapped from any simulator round must pay 0.
- **F2 appeal bond:** per appeal, in order.
- **F3 appeal payout:** per appeal (the simulator's appellant earnings from that appeal's round up to the next appeal).
- **F4 sender net:** earned − cost vs refund − deposit.
- **F6 per-address net:** for every appellant address.
- **F7 bond remainder:** per appeal, the forfeited-bond amount paid to no participant: simulator appellant burn vs Studio `senderRefund`.
- **F5 deposit quote:** simulator sender cost vs Studio required deposit. Secondary, and not part of H1/H2.
- **F8 stake burns and slashes:** simulator only. Studio's fee module holds no stake. Reported, not scored.

A path **agrees** when F1, F2, F3, F4, F6 and F7 all agree. A Studio or simulator exception is its own outcome and counts as not agreeing. Per class tables group paths by appeal signature (e.g. `VA->VA+`) and by bucket (no appeal / single / chained / replay-origin). Studio-internal conservation (deposit + bonds + funding = round payouts + bond payouts + refund) and simulator conservation (Σcost = Σearned + appellant burns) are reported for every path as adapter sanity checks.

A **divergence class** is a distinct set of differing fields plus the Studio rule involved, minimised to the shortest path that shows it. Each class gets one reproduction in the style of `test_studio_fees.py`.

## 6. Calibration gate (passed before this file was frozen)

`scripts/calibration.py` → `results/calibration.json`, result **PASS**:

- A. Studio's own four simulator-named tests (`test_studio_fees.py:5935, 9538, 9555, 9665`), extracted verbatim by AST with the file's `_fees_distribution` helper and run in-process: 4/4 pass.
- B. Driven through the adapter the way the differential drives it, the adapter reproduces:
  - B1: path START→LEADER_TIMEOUT→END settles 50 paid / 1,050 refunded, with the identical `settlement_rounds` record.
  - B2: leader-timeout admission 1,100, and 3,300 with two funded rotations.
  - B3: all 27 fixture quotes through the adapter's status mapping.
  - B4: a successful appeal with bond 10^30+1 pays bond×5//2.

If a later change to the adapter breaks this gate, no differential result counts until it passes again.

## 7. Hypotheses

- **H1.** Studio and the simulator agree to the base unit (F1–F4, F6, F7) on **every single-appeal path** (29 paths). Supported iff 29/29 agree.
- **H2.** **At least one** chained-appeal or replay-origin path class diverges. Supported iff ≥ 1 such class has a path that does not agree.

Specific predictions, from the kit's live `deep-appeal-paths` study:

- **P1:** the BR1 signature `VA->VA+` diverges on F3 (simulator 3,500, Studio 5,500).
- **P2:** replay-origin paths whose jury succeeds diverge on F1 at the replay round (Studio pays the overturned replay; the simulator skips it).

These predictions are recorded, but they do not decide H2: H2 is decided by the measured classes.

## 8. Negative controls

- **NC1 determinism:** the main set run twice, in two processes, gives byte-identical records (same sha256).
- **NC2 wrong bond surfaces:** the BR1 path run with the unpatched simulator must show an F3 divergence. Run with a copy patched by `BR1_fix.diff`, the same path's F3 must agree. Both are required.
- **NC3 no-appeal paths:** all 5 no-appeal paths must agree on every field. A failure is reported as a failed control, and every divergence in the same field is then marked as possibly the adapter's.

## 9. Reporting rules

- Every number in the README is recomputed by `verify.py` (`python3 -I verify.py`, standard library only) from the committed records. It must pass from a clean `git archive` of the repository.
- Amendments go in `PREREG_AMENDMENTS.md`, dated, never edited into this file.
- **Private first:** a divergence that would strand, misdirect or double-charge funds, and that is not already public, is written up privately to the maintainers first. This folder then says only that a related report was sent, with no detail. The three differences already published in `research/deep-appeal-paths` (BR1, BR3 and the funder rule) are not new and are reported here normally.
- Limits stated up front:
  - Studio is a development environment, not the consensus contracts. A divergence shows that two Labs references disagree, not which one Clarke follows.
  - Studio reports round totals, not per-seat payouts, so per-address comparison covers the sender and the appellants; validators are compared per round.
