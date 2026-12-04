# How accurate are GenLayer's fee estimates? SDK estimate vs actual charge, 69 studionet transactions across nine transaction types

**I compared GenLayer's fee estimates with what 69 finalized studionet transactions actually cost, across nine transaction types. The simulation-based estimate (`estimate_transaction_fees_for_write`, which `genlayer estimate-fees <address> <method>` also uses) predicted the cost of every leader attempt to within 0.0051%. Its deposit was 1.2 to 4.8 times the final charge and never ran short in 52 sends; the margin is padding plus funded rotations. The estimate with no simulation locks 0.1 GEN, 1,267 to 1,272 times what a single-attempt transaction costs. Studio's own default fee came up 0.09% short on a web fetch in 3 of 3 probes: the transaction finalized anyway and 72 Gwei of execution cost went uncollected. A budget below the floor is rejected at submission. The Labs simulator rebuilds the time-unit payouts exactly (69/69), but on studionet time units make up less than 2×10⁻¹¹ of the charge.**

Date: December 3, 2026 (transactions sent 02:41 to 03:21 UTC on December 4). Network: GenLayer studionet (chain 61999). SDKs: genlayer-py 0.19.2, genlayer-js 2.2.0, GenLayer CLI 0.40.3 (read, not run). Simulator: [genlayer-fee-distribution-simulator](https://github.com/genlayerlabs/genlayer-fee-distribution-simulator) at `101c31e`. Data: [`data/runs.jsonl`](data/runs.jsonl) (every estimate made before every send), [`data/transactions.jsonl.gz`](data/transactions.jsonl.gz) (all 69 transactions as studionet returned them, with `fee_accounting`), [`results/per_tx.csv`](results/per_tx.csv), [`results/summary.md`](results/summary.md), [`results/summary.json`](results/summary.json).

This is not a repeat of my [simulator-vs-testnet study](../gas-simulator-testnet/) (simulator vs 236 Bradbury settlements, payouts address by address), of the replicated Labs simulator suite (issue #41), or of the [controlled-scenario study](../gas-simulator-scenarios/) (forced consensus outcomes). Those ask whether the simulator distributes fees correctly. This one asks whether the number a developer is told to deposit before sending matches what the transaction ends up costing.

---

## Key numbers

| | Value | n |
|---|---:|---:|
| Simulation point estimate vs the costliest real leader attempt | ratio 1.000000 to 1.000051 | 61 transactions |
| Targeted deposit / final charge, single-attempt transactions | 4.80 | 43 |
| Targeted deposit / final charge, multi-LLM call | 1.60 to 4.80 | 6 |
| Targeted deposit / final charge, all-disagree call (4 attempts) | 1.20 | 6 |
| Targeted sends that exceeded their execution budget | **0** | 52 |
| Static SDK default deposit (`estimate_transaction_fees()`, CLI deploy default) | 0.1000 GEN | |
| Static default / final charge, single attempt | 1,267 to 1,272 | 51 |
| Studio default fee (`sim_getFeeConfig.defaultFees`) on a web fetch | **0.09% short; accepted anyway, 72 Gwei uncollected** | 3 of 3 |
| Execution budget below the floor (0.8 × targeted) | reverted `BudgetTooLow` at submission | 2 of 2 |
| Cost of one leader attempt, simple write | 78,628 Gwei (0.0000786 GEN) | |
| Extra cost of 64 KB of storage, an LLM call, a web fetch | 0, +24 Gwei, +296 Gwei | 12, 8, 8 |
| Time units as a share of the charge | at most 1.65 × 10⁻¹¹ | 69 |
| Labs simulator, a priori (all agree): time units exact | 2 of 60 | |
| Labs simulator, rebuilt from the votes: time units exact, 24 invariants pass | **69 of 69** | |
| Appeals executed | **0** (2 quotes obtained, 8 attempts) | |

---

## Method

**Contract.** [`contracts/fee_matrix.py`](contracts/fee_matrix.py) has one method per transaction type: `simple()` (counter increment), `fetch(url)` (one `gl.nondet.web.get`, strict equality on status and the first 64 bytes), `llm_one()` (one `exec_prompt`, answer reduced to YES/NO), `llm_multi(3)` (three prompts in one non-deterministic block), `store_big(n)` with n = 1,024, 16,384 and 65,536 characters, and `disagree()` (every validator rejects the leader, which forces leader rotations). Deploys of the same contract are the seventh type. It was deployed at `0xdF78a5a40fE2e8A56707A042bE11a9D78c572e5e` (deploy tx `0xfe272899…`).

**Estimators, verified in the installed code** (names differ only in case between the SDKs):

| Estimator | genlayer-py 0.19.2 | genlayer-js 2.2.0 | CLI 0.40.3 | What it does on studionet |
|---|---|---|---|---|
| Static | `estimate_transaction_fees(options)` | `estimateTransactionFees` | `genlayer estimate-fees` with no target; also `deploy` with no fee flags | Reads `sim_getFeeConfig`, defaults to leader/validator allocations 100/200, 3 rotations, and an execution budget per round of max(floor, receiptGasPrice × 100,000,000) = 0.025 GEN, then computes the deposit locally |
| Targeted | `estimate_transaction_fees_for_write(address, function_name, args)` | `estimateTransactionFeesForWrite` | `genlayer estimate-fees <address> <method>`; also `write` with no fee flags | Calls `sim_estimateTransactionFees`, which simulates the call and returns Studio's `recommendedPreset`: budget per round = 1.2 × the simulated execution fee, rotations as requested (3 by default) |
| Studio default | (none; `sim_getFeeConfig` → `defaultFees`) | | | A fixed preset: budget = the 78,852 Gwei floor, 0 rotations, deposit 78,852,000,002,588 wei |

Neither SDK nor the CLI has a simulation-based estimate for deploys, so deploys were sent with the static default, which is what `genlayer deploy` sends.

**Runs.** [`scripts/run_matrix.py`](scripts/run_matrix.py) records all four estimates immediately before each send, sends with the targeted estimate (static default for deploys), waits for `FINALIZED`, and saves the full transaction. Each type used its own throw-away key so types could run in parallel. Probes then sent deliberately low fees: Studio's default for `fetch`, `llm_multi` and `simple`; 0.8 × the targeted budget for `simple`; and 0 funded rotations for `disagree`. [`scripts/run_appeal.py`](scripts/run_appeal.py) tried to appeal accepted and undetermined transactions.

**Actual cost.** From each transaction's `data.fee_accounting`: charged = `primary_fee_spent` + `message_fee_consumed`. In all 69 transactions this equals `paid_fee_value` − `total_refunded` exactly. Components: `execution_fee_consumed` (receipt and storage buckets of `execution_fee_report.chargeableExecution`), time units (`settlement_rounds[].timeUnitAmount` × locked `genPerTimeUnit`), and the overlay (`time_unit_overlay_spent`). Per-attempt fees come from `historical_execution_attempts`.

**Simulator prediction** ([`scripts/sim_predict.py`](scripts/sim_predict.py)). The simulator models time units only. *A priori*: the round the sender budgets for, with the leader and four validators all agreeing at the transaction's own 100/200 allocation. *Rebuilt*: the round actually played, from `consensus_history`. Each attempt becomes a Rotation, idle votes map to TIMEOUT, and the leader's vote is its own validation vote. I compare the simulator's net sender cost with the settled time units.

---

## Results

### 1. The simulation predicts each attempt's cost almost exactly; the deposit margin comes from padding and rotations

| Type | n | Attempts per tx | Charged, median GEN | Costliest attempt / simulation point | Targeted deposit / charged | Static default / charged |
|---|---:|---|---:|---:|---:|---:|
| simple | 12 | 1 (12) | 0.00007863 | 1.000000 | 4.80 | 1,272 |
| fetch | 8 | 1 (8) | 0.00007892 | 1.000000 | 4.80 | 1,267 |
| llm_one | 8 | 1 (8) | 0.00007865 | 1.000000 | 4.80 | 1,271 |
| llm_multi | 6 | 1 (3), 2 (2), 3 (1) | 0.00011802 | 1.000051 | 1.60 to 4.80 | 953 (median) |
| store_1k | 4 | 1 (4) | 0.00007863 | 1.000000 | 4.80 | 1,272 |
| store_16k | 4 | 1 (4) | 0.00007863 | 1.000000 | 4.80 | 1,272 |
| store_64k | 4 | 1 (4) | 0.00007863 | 1.000000 | 4.80 | 1,272 |
| deploy | 8 | 1 (8) | 0.00007863 | (no estimator) | (static sent) | 1,272 |
| disagree | 6 | 4 (6) | 0.00031469 | 1.000000 | 1.20 | 318 |

The targeted deposit is 1.2 × (rotations + 1) × the simulated attempt fee, plus time units. With the default 3 rotations that is 4.8 attempts' worth, so a transaction that finishes in one attempt is charged 1/4.8 of its deposit. `llm_multi` rotated its leader in 3 of 6 transactions; its charge doubled or tripled, and the deposit still covered it. `disagree` used all three funded rotations every time, and its charge came to exactly 1/1.2 of the deposit. The only deviation from the point estimate was a single `llm_multi` attempt that produced a receipt one byte longer than the simulation's (78,684 vs 78,680 Gwei). The rows `simple` and `disagree` include 4 and 2 transactions sent by the appeal runner, where no appeal went through; they are ordinary sends with the targeted estimate.

The excess is refunded at finalization (`total_refunded`), so an over-estimate costs locked capital, not GEN. The median refund was 0.0003 GEN for a targeted simple write and 0.0999 GEN for a deploy sent with the static default.

### 2. What a transaction costs on studionet is the size of its receipt

The proposal receipt of every one of the 69 transactions fits one formula, and every attempt fee in `historical_execution_attempts` is a value it produces:

> fee per attempt = receiptGasPrice (250,000,000 wei) × (314,512 + 16 × (receiptBytes − 1,032))

- **Storage was not charged.** The storage bucket was 0 in all 69 transactions, including 12 storage writes of up to 64 KB. A read of the contract after a 16 KB write returned `blob_len` 16,384, so the writes did land.
- **LLM and web work was not metered.** The GenVM execution bucket was 0 everywhere. An LLM call cost 24 Gwei more than a plain write (6 more receipt bytes) and a web fetch 296 Gwei more (74 bytes), entirely through the non-deterministic output that goes into the receipt.
- **Time units are negligible.** `genPerTimeUnit` is 1 wei, so the 700 to 2,850 time units paid per transaction plus the 15% overlay come to at most 1.65 × 10⁻¹¹ of the charge. This matches the [fee-split study](../fee-split/), where Bradbury's time-unit pool was 0.04% of fees.

### 3. Where estimates are too low

| Probe | n | What happened |
|---|---:|---|
| Studio default fee on `fetch` | 3 | Budget 78,852 Gwei per round; the attempt cost 78,924. **Accepted and finalized**, `executionBudgetExceeded: true`, overrun 72 Gwei. The sender was charged the budget (paid 78,852,000,002,588; refunded the unused time units only). The 72 Gwei was recorded as consumed but not collected from anyone. |
| Studio default fee on `simple`, `llm_multi` | 2 + 2 | Fine: those receipts fit under the floor. Nothing rotated with 0 rotations funded. |
| 0.8 × targeted budget on `simple` (75,483 Gwei < 78,852 floor) | 2 | EVM submission reverted with `BudgetTooLow` (receipt status 0, gas used 0). No GenLayer transaction was created. |
| 0 funded rotations on `disagree` | 2 | One attempt, then `Undetermined` (charge 78,672 Gwei). With 3 funded rotations the same call made 4 attempts every time. Funding changes the consensus path, not only the bill. |

Studio's default covers a receipt of up to 1,088 bytes, which is 56 bytes of non-deterministic output beyond a plain write. Anything larger overruns it.

I did not observe `FeesDistributionMissing` or any failed transaction from under-funding. On studionet the failure modes are a revert at submission (below the floor) or an accepted transaction with an uncollected overrun (above the floor, below the cost). Whether the second case fails or reverts on Bradbury is not tested here.

### 4. Where estimates are too high

- **The static estimate** (no simulation, default options) locks 0.1 GEN. That is 1,267 to 1,272 times a single-attempt transaction and 318 times a four-attempt one. The cause is its execution budget of receiptGasPrice × 100,000,000 gas = 0.025 GEN per round; the SDK source marks this as a provisional heuristic ("~20x observed dev-env consumption … replace with telemetry-derived default"). The [controlled-scenario study](../gas-simulator-scenarios/) builds its fees with this estimator, so its deposits are this size too.
- **The static appeal estimate.** Funding one appeal round in the static estimate adds 0.05 GEN. Studio's appeal quote (`get_appeal_quote`) for two of my transactions was 188,707 and 188,813 Gwei of funding plus a bond of 1,400 and 2,300 time units (wei at 1 wei per unit), so the static figure is about 265 times the quote. Neither appeal executed (section 6), so I could not compare the quote with an actual appeal charge.
- **The targeted estimate** over-funds by design: by 4.8× for anything that finishes in one attempt.

### 5. The Labs simulator: exact on payouts, silent on the bill

- **Rebuilt from the realised votes, the simulator reproduced the settled time units in 69 of 69 transactions,** rotations included, and all 24 invariants passed. Idle validators were treated as timeouts: unpaid, and not charged to the sender.
- **A priori it predicts 1,100 time units** (all five agree) and was exact in only 2 of 60 main transactions. Studionet committees usually had one or two idle validators (700 or 900 units), and rotations raised the figure to 1,150 to 2,850. On studionet the simulator's a-priori number is an upper bound only for a transaction that settles in one attempt.
- **It does not model the execution budget, receipt, storage or message fees** (its README says so). Those are more than 99.99999999% of the charge here. It cannot be used to size a deposit, and it does not claim to.

### 6. Appeals could not be produced

I made eight appeal attempts: six on accepted `simple()` transactions and two on `disagree()` transactions that ended Undetermined. Studionet's finality window is 30 seconds (`sim_getFinalityWindowTime`). Four never got a quote before finalization (`CanNotAppeal`). Two runners were stopped before they finished, and both of those transactions finalized unappealed ([`data/unrecorded.json`](data/unrecorded.json)). One got a quote, but the SDK's second quote inside `appeal_transaction` failed. One got a quote and its EVM appeal reverted with `CanNotAppeal` (`0x29971c98…`). No appeal round ran, so there are no measured appeal costs. The [simulator-vs-testnet study](../gas-simulator-testnet/) has three real appeals from Bradbury, priced in time units.

---

## Recommendations for app developers (studionet, December 2026)

| Transaction type | Rotations observed | Fund rotations | Execution budget per round | Why |
|---|---|---:|---|---|
| Deterministic write, storage write, deploy | 0 in 32 | 1 | simulated fee × 1.05, never below the floor | The point estimate was exact. Unused rotations are refunded, so one spare costs nothing but locked capital. |
| Web fetch / single LLM call with short, fixed output | 0 in 16 | 1 | simulated fee + 4 Gwei × (max output bytes − simulated output bytes), at least × 1.05 | Cost is linear in receipt bytes, at 4 Gwei per byte. Size the margin to the longest output the call can return. The SDK's 1.2 covers about 3,900 extra bytes. |
| Several LLM calls, or any call validators may disagree on | up to 2 of 3 (multi-LLM); 3 of 3 (forced disagreement) | 3 (SDK default) | simulated fee × 1.2 (SDK default) | Rotations multiply the cost by up to 4. With 0 funded, a disagreement ends in Undetermined after one attempt. |
| Any type | | | **never** Studio's `defaultFees` when the output may exceed 56 bytes | It overran on a web fetch in 3 of 3 probes, silently. |

1. **Use the targeted estimator** (`estimate_transaction_fees_for_write` / `estimateTransactionFeesForWrite` / `genlayer estimate-fees <addr> <method>`) for writes. In 52 sends it was never short.
2. **Don't send the static estimate unless you can lock 0.1 GEN per transaction.** It's 1,270 times what a write costs. It is refunded, but it has to be in the account.
3. **For deploys there is no simulation-based estimator.** A deploy of this contract cost the same as a plain write (1,032-byte receipt). `estimate_transaction_fees({"executionBudgetPerRound": <floor × 1.05>, "rotations": [1]})` would have covered all eight.
4. **Check `executionBudgetExceeded` in `fee_accounting`** after sending. On studionet an under-funded transaction still finalizes, so the flag is the only sign.

Suggestions for GenLayer: replace the 100,000,000-gas default with the measured receipt formula (the SDK's TODO asks for that), and make an overrun above the floor either revert or top up rather than finalize with the cost uncollected.

---

## Reproduce

```bash
python3 -m venv /tmp/glv && /tmp/glv/bin/pip install genlayer-py==0.19.2 requests pytest
git clone https://github.com/genlayerlabs/genlayer-fee-distribution-simulator /tmp/labsim
git -C /tmp/labsim checkout 101c31e && pip install -r /tmp/labsim/requirements.txt

cd research/fee-estimate-accuracy/scripts
# live runs (studionet; throw-away keys are created in ~/.config/glkit/keys.json, outside the repo)
/tmp/glv/bin/python run_matrix.py deploy 8               # the first deploy writes data/contract.json
for t in simple fetch llm_one store_1k store_16k store_64k; do /tmp/glv/bin/python run_matrix.py $t 8; done
/tmp/glv/bin/python run_matrix.py llm_multi 6; /tmp/glv/bin/python run_matrix.py disagree 4
/tmp/glv/bin/python run_matrix.py fetch 3 --fee-mode studio_default --tag lowfee
/tmp/glv/bin/python run_matrix.py simple 2 --budget-scale 0.8 --tag scale08
/tmp/glv/bin/python run_matrix.py disagree 2 --fee-mode sdk_rotations0 --tag rot0
/tmp/glv/bin/python run_appeal.py 3

# analysis (no network); --pack folds new data/raw/*.json into data/transactions.jsonl.gz
SIM=/tmp/labsim python3 analyze.py --pack
cd .. && SIM=/tmp/labsim python3 -m pytest -q tests     # 11 tests
```

The tests check that every recorded send is accounted for, that charged = locked − refunded, the receipt-fee formula for every receipt and every attempt, zero storage charges, the 0.01% point-estimate bound, that no targeted send was short, the fetch overrun, the `BudgetTooLow` reverts, the simulator rebuild, and that `per_tx.csv` regenerates from the raw data. Published snapshot: `data/transactions.jsonl.gz` sha256 `62b9bf58…a7bba`.

Every transaction hash is in `results/per_tx.csv` and `data/runs.jsonl`. Two transactions sent by the appeal runner finished after their runner was stopped, so their pre-send estimates were not saved. They are listed in [`data/unrecorded.json`](data/unrecorded.json) (simple writes, 1 attempt each) together with the three reverted EVM submissions, and are not in the tables.

## Limits

- **Studionet only.** Studionet runs Studio's fee mirror with its own prices (receipt gas 250 Mwei, 1 wei per time unit, storage not charged). Bradbury and Clarke use the on-chain FeeManager (`calculateRoundFees`), so their absolute numbers, their storage pricing and their behaviour on overrun may differ. Nothing here was run on chain 4221.
- **Small samples:** 4 to 12 transactions per type and 2 to 3 per probe. The point-estimate result rests on 61 transactions and 83 leader attempts. Rotation frequencies for `llm_multi` (3 of 6) are not a rate.
- **One contract, short outputs.** Outputs were fixed or nearly fixed in length (≤ 80 characters), so the per-byte rule is measured but output-length variance is not. Large storage writes cost nothing here; that tells you nothing about networks that price storage.
- **The CLI was read, not run.** The table of estimators comes from its source (`src/commands/contracts/estimateFees.ts`, `fees.ts`). Its estimates go through genlayer-js, which I also read and did not run. All measurements used genlayer-py.
- **"Uncollected" is my reading.** The 72 Gwei overrun is `execution_fee_consumed` minus what the sender was charged for execution. Who absorbs it is not shown in `fee_accounting`.
- **No appeal ran,** so appeal estimates are compared only with Studio's quote.
- **The simulator's a-priori case is my choice** (all five agree at 100/200). The `MAJORITY_AGREE` path in its own examples includes two non-agreeing validators and gives 700.
- **Studionet was under load.** Two sends failed before submission (`sim_getFeeConfig` / `sim_estimateTransactionFees` unavailable, "all 8 execution slots occupied"). They are listed in `results/summary.md`. Treat RPC failures as a reason to retry the estimate, not to fall back to defaults.

---
Part of [clarke-validator-kit](../../README.md) · by Blair White / ForeignRiches Capital (Clarke validators "ForeignRiches Capital | I" and "| II").
