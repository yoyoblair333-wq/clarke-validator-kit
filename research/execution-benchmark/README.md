# What does a GenLayer contract actually cost to run? 20 workloads, 132 studionet transactions, fee vs time

**Author:** 3books (ForeignRiches Capital, Clarke validator operator) · **Date:** 4 Dec 2026 (UTC)

**The question:** when a contract author changes how much a call stores, sends, computes, fetches or emits, what happens to the fee, the time to acceptance, the rounds and the validator seats? **The answer, measured one knob at a time against a `noop()` baseline:** scanning a 2,000-entry TreeMap took **24.5 s to acceptance instead of 3.9 s (+20.6 s, 95% CI 19.9–22.4)** and cost **exactly the same fee, to the base unit**. On studionet, 13 of the 20 workload levels (64 KB of storage, 200 new TreeMap or DynArray slots, a 64 KB argument, a million-step loop, a 64 KB larger deploy, a contract holding 256 KB of state) left the execution fee identical to `noop()`. The fee followed one formula in 132 of 132 receipts, `gas = 314,512 + 16 × (receipt bytes − 1,032)` at 250,000,000 per gas, and receipt bytes grow only with the agreed output of non-deterministic blocks. So what a builder pays for heavy deterministic work is time, not fee. Non-deterministic blocks added 0.03–0.15%; the two things that moved the fee materially were a 4 KB agreed output (+20.9%) and one emitted message (2.66× a `noop()` net, plus a 0.12 GEN escrow; checked against the account balances to the base unit).

All 132 transactions and the 3 child transactions their messages created are listed with their hashes in [`docs/LIVE_EVIDENCE.md`](docs/LIVE_EVIDENCE.md) and [`data/tx_hashes.csv`](data/tx_hashes.csv). Trimmed raw transactions are in [`data/transactions.jsonl.gz`](data/transactions.jsonl.gz), one metrics row per transaction in [`data/metrics.jsonl`](data/metrics.jsonl), and every table below is generated in [`data/summary.md`](data/summary.md) / [`data/summary.json`](data/summary.json).

---

## Key numbers

| | Result |
|---|---|
| Transactions | 132 sent (126 planned jobs + 5 lane deploys, which form the 6.8 KB deploy cell, + 1 state fill), **132/132 accepted in round 1** (95% CI 97–100%), 0 send failures. 3 child transactions from messages |
| Fee formula | `proposalReceipt.estimatedGas = 314,512 + 16 × (receiptBytes − 1,032)`, `receiptBytes = 1,024 + eqBlocksOutputsLength`, fee = gas × 250,000,000: **exact in 132/132 receipts** |
| Workloads with a fee identical to `noop()` (78,628 ×10⁹ base units) | **13 of 20**: rewrite 64 KB; +10 and +200 TreeMap entries; +200 DynArray values; 1, 16 and 64 KB arguments; 100k and 1M loop steps; `noop()` and a full scan on a contract holding 2,000 entries + 256 KB; deploys of 6.8 KB and 72 KB source. Storage fee bucket: 0 in 132/132 |
| Each extra `strict_eq` web block | **+0.64 s** to acceptance (slope, 95% CI 0.41–0.87) and **+40 ×10⁹** (+0.05% of a round) |
| One LLM block (one prompt, one-word answer) | **+3.8 s** median (CI 2.2–5.6), +24 ×10⁹ (+0.03%). Putting a web fetch inside the same block added nothing measurable (+3.8 s, CI 3.3–5.7) |
| Agreed output of a non-deterministic block | **+4 ×10⁹ per byte** (16 gas × 250,000,000): 4 KB of output = +16,452 ×10⁹ = **+20.9%**, time unchanged (+0.4 s, CI −0.7–1.3) |
| Scanning 2,000 TreeMap entries (12,007 storage reads) | **+20.6 s** (CI 19.9–22.4). Leader ran 5.1 s, validators 13.9 s median (2.7× the leader). Fee +0 |
| 1M-step pure-Python loop | +0.55 s of leader execution per million steps (CI 0.29–0.79), +1.6 s to acceptance (CI −0.1–2.3), fee +0 |
| Holding a lot of state, without touching it | `noop()` on a contract with 2,000 entries + 256 KB: −0.5 s (CI −1.7–0.2), fee +0. **State size costs nothing; touching it does** |
| One emitted message | Parent fee **+52,028 ×10⁹ (+66.2%)**, plus a child transaction that paid a full 78,628 ×10⁹: **2.66× a `noop()` net**. The parent also escrows the message budget (120,000,000 ×10⁹ = 1,526× a `noop()`), refunded when the child finalizes. Lane balances match the receipts to the base unit (5/5 accounts) |
| Idle validator seats | 218 of 528 (41%, CI 37–46%). Heavy cells 48% vs light 39%, Fisher p = 0.09 (no evidence of a difference) |

Brackets are 95% intervals: Wilson for proportions, percentile bootstrap (10,000 resamples, fixed seed) for medians, differences of medians and slopes. Fees are studionet base units, never converted to money.

---

## How this differs from existing kit work

| Kit study | Its question | Overlap with this one |
|---|---|---|
| [`../equivalence-benchmark/`](../equivalence-benchmark/) | Fixed tasks, **varies the equivalence principle** | None in design. Here the principle is fixed (`strict_eq` on a small canonical value, so every call agreed in round 1) and the **workload** varies |
| [`../fee-estimate-accuracy/`](../fee-estimate-accuracy/) | Does the SDK's fee **estimate** match the charge? | **Material overlap on one point, said plainly:** it already observed (n = 8–12 each) that 64 KB of storage was not charged and that an LLM call and a web fetch cost +24 and +296 Gwei through receipt bytes. This study confirms that at n = 132 and writes down the exact formula it follows (which reproduces those two numbers: 6 and 74 bytes × 16 gas × 0.25 Gwei). Everything else here is new: time to acceptance and per-phase execution time, calldata, compute, slot counts, state size, deploy size, the 0–3 block dose-response, output-size scaling, messages and their child transactions, and the balance check |
| [`../gas-simulator-scenarios/`](../gas-simulator-scenarios/) | **Forces consensus outcomes** (disagree, timeout, appeal) to test the Labs fee simulator | None. Here no outcome was forced; every transaction agreed and no simulator is used |
| [`../fee-split/`](../fee-split/) | Where Bradbury fees **go** (85/10/5 split) | None. This is about what a contract **causes** to be charged, on studionet |
| [`../benchmarks/`](../benchmarks/) | Greybox effectiveness, LLM calls/tokens per write in real contracts, accuracy | None. That cost profile counts calls statically; this one measures receipts on chain |

What only this study answers: **for each design choice a builder makes, how many seconds and how many base units does it add, with intervals, from one controlled contract.**

---

## 1. Design

**One contract, one knob per method.** [`contracts/exec_bench.py`](contracts/exec_bench.py) (`ExecBench`, GenVM v0.2.16 SDK, `genvm-lint` passes):

| Method | What it varies |
|---|---|
| `noop()` | baseline: one `u256` counter increment |
| `store_blob(n)` | rewrite one `str` field with n characters (content changes every call) |
| `tm_put(k)` / `arr_push(k)` | insert k new `TreeMap[u256, str]` entries (32-character values) / append k `DynArray[u256]` values |
| `tm_scan()` | read every TreeMap entry |
| `fill(k, n)` | builds the "fat" contract: 2,000 entries + a 256 KB string |
| `echo(data)` | takes a large argument and stores only its length |
| `burn(iters)` | pure-Python integer loop (LCG) |
| `nd(k, kind, out_bytes)` | k separate `gl.eq_principle.strict_eq` blocks; `web` = one GET of `https://example.com/` reduced to `status:length`, `llm` = one prompt with a YES/NO answer, `both` = GET and prompt in the same block; `out_bytes` pads each block's agreed output with a fixed string |
| `emit_self(k)` | emits k messages to this contract's `noop()`, on acceptance |
| deploy | the same source, and the same source followed by 64 KB of comment lines |

**Cells** (in [`scripts/plan.py`](scripts/plan.py)): 21 cells, n = 10 for the baseline and the non-deterministic cells (where variance is), n = 5 for deterministic cells, n = 3 for messages and the padded deploy (fees there turned out exact, so n bounds only the timing). Total 132 transactions, under the 150 budget.

**Run.** Studionet, 4 Dec 2026, 18:29–18:52 UTC. Four "main" lanes (each its own throw-away account and its own deployment of the identical source, SHA-256 `bcaf5aa4…`) plus a "fat" lane for the state-size cells and padded deploys. Jobs were shuffled with a fixed seed **rep by rep**, so the first 20 jobs were one of every cell (that rep doubled as the pilot and is included) and every cell was sampled across the whole 23-minute window. A drift check found none: baseline reps 5–9 minus reps 0–4 = −0.06 s (CI −0.76–2.0), and the "Δ vs noop" figures computed against only the baseline runs of the same reps agree with the ones below (e.g. scan +20.6 s, 3 web blocks +1.8 s, 1 LLM block +3.8 s).

**Measures, all from the finalized transaction** ([`scripts/receipts.py`](scripts/receipts.py)):
- *Decided:* round 0 `PENDING` → `ACCEPTED` of the last round, from the node's monitoring timestamps (not my client's clock). *Leader run* and *validator run*: `PROPOSING.LEADER.RUN_START→RUN_END` and the median of `COMMITTING.VALIDATOR_i.RUN_START→RUN_END`.
- *Rounds:* entries in `consensus_history.consensus_results`. *Seats:* leader + validator receipts per round (leader + 4 here). *Idle seats:* validator receipts with vote `idle`.
- *Fee:* `data.fee_accounting`, parsed the same way as [`../fee-estimate-accuracy`](../fee-estimate-accuracy/scripts/analyze.py): charged = `primary_fee_spent` + `message_fee_consumed` (= `paid_fee_value` − `total_refunded` in 132/132); `execution_fee_report.proposalReceipt` for `estimatedGas`, `receiptBytes`, `eqBlocksOutputsLength`; `chargeableExecution` for the receipt and storage buckets; `messageReveal` for messages; `historical_execution_attempts` per attempt. Child transactions are fetched through `triggered_transactions`.
- *Balance check* ([`scripts/verify_balances.py`](scripts/verify_balances.py)): each lane account received 2 × 10²¹ from the faucet and did nothing else, so its balance must equal 2 × 10²¹ − Σ charged + Σ child refunds.

## 2. Results

![Time to acceptance per cell](charts/time_by_cell.png)

| Cell | What it varies | n | Accepted (round 1) | Idle validator seats | Decided median [95% CI] (s) | Δ vs noop [95% CI] (s) | Leader run (s) | Validator run (s) | Fee, median (×10⁹) | Fee vs noop |
|---|---|---|---|---|---|---|---|---|---|---|
| `base` | `noop()` baseline | 10 | 10/10 (72–100%) | 14/40 | 3.9 [3.2, 4.2] | — | 0.55 | 1.48 | 78,628 | 0 |
| `deploy_base` | deploy, 6.8 KB source | 5 | 5/5 (57–100%) | 7/20 | 2.7 [1.9, 3.6] | −1.2 [−2.1, −0.1] | — | — | 78,628 | 0 |
| `deploy_pad64k` | deploy, +64 KB source | 3 | 3/3 (44–100%) | 5/12 | 4.0 [1.9, 4.3] | 0.1 [−2.2, 0.8] | — | — | 78,628 | 0 |
| `blob_64k` | rewrite a 64 KB string | 5 | 5/5 (57–100%) | 8/20 | 4.0 [2.9, 4.4] | 0.1 [−1.0, 0.8] | 0.60 | 1.45 | 78,628 | 0 |
| `tm_put_10` | TreeMap +10 entries | 5 | 5/5 (57–100%) | 8/20 | 3.8 [2.5, 3.9] | −0.1 [−1.3, 0.6] | 0.55 | 1.38 | 78,628 | 0 |
| `tm_put_200` | TreeMap +200 entries | 5 | 5/5 (57–100%) | 8/20 | 4.7 [4.4, 5.7] | **0.8 [0.4, 1.9]** | 0.78 | 1.93 | 78,628 | 0 |
| `arr_push_200` | DynArray +200 values | 5 | 5/5 (57–100%) | 8/20 | 3.4 [3.1, 3.6] | −0.4 [−0.9, 0.2] | 0.54 | 1.21 | 78,628 | 0 |
| `fat_noop` | `noop()` on 2,000-entry / 256 KB contract | 5 | 5/5 (57–100%) | 7/20 | 3.4 [2.2, 4.1] | −0.5 [−1.7, 0.2] | 0.41 | 1.18 | 78,628 | 0 |
| `fat_scan` | scan 2,000 TreeMap entries | 5 | 5/5 (57–100%) | 10/20 | **24.5 [23.8, 26.0]** | **20.6 [19.9, 22.4]** | 5.06 | 13.87 | 78,628 | 0 |
| `calldata_1k` | 1 KB argument | 5 | 5/5 (57–100%) | 8/20 | 3.9 [2.9, 4.4] | 0.0 [−1.1, 0.7] | 0.50 | 1.53 | 78,628 | 0 |
| `calldata_16k` | 16 KB argument | 5 | 5/5 (57–100%) | 8/20 | 3.8 [3.5, 5.0] | −0.0 [−0.5, 1.2] | 0.54 | 1.38 | 78,628 | 0 |
| `calldata_64k` | 64 KB argument | 5 | 5/5 (57–100%) | 6/20 | 4.2 [4.0, 4.3] | 0.4 [−0.2, 1.0] | 0.54 | 1.43 | 78,628 | 0 |
| `burn_100k` | 100k-step loop | 5 | 5/5 (57–100%) | 9/20 | 3.8 [3.2, 4.4] | −0.1 [−0.8, 0.6] | 0.50 | 1.25 | 78,628 | 0 |
| `burn_1m` | 1M-step loop | 5 | 5/5 (57–100%) | 10/20 | 5.5 [3.8, 6.2] | 1.6 [−0.1, 2.3] | 1.25 | 1.89 | 78,628 | 0 |
| `web_1` | 1 web block | 10 | 10/10 (72–100%) | 16/40 | 4.4 [3.6, 4.7] | 0.5 [−0.3, 1.1] | 0.71 | 1.46 | 78,668 | +0.05% |
| `web_2` | 2 web blocks | 10 | 10/10 (72–100%) | 17/40 | 4.7 [4.0, 4.8] | **0.8 [0.1, 1.4]** | 0.74 | 1.58 | 78,708 | +0.10% |
| `web_3` | 3 web blocks | 10 | 10/10 (72–100%) | 17/40 | 5.7 [5.2, 6.5] | **1.8 [1.2, 2.7]** | 1.22 | 2.24 | 78,748 | +0.15% |
| `llm_1` | 1 LLM block | 10 | 10/10 (72–100%) | 20/40 | 7.7 [6.1, 9.5] | **3.8 [2.2, 5.6]** | 2.35 | 3.22 | 78,652 | +0.03% |
| `both_1` | 1 block: web + LLM | 10 | 10/10 (72–100%) | 18/40 | 7.7 [7.2, 9.6] | **3.8 [3.3, 5.7]** | 2.41 | 2.97 | 78,684 | +0.07% |
| `web_1_out4k` | 1 web block, 4 KB agreed output | 5 | 5/5 (57–100%) | 7/20 | 4.2 [3.3, 5.1] | 0.4 [−0.7, 1.3] | 0.77 | 1.57 | **95,080** | **+20.92%** |
| `emit_1` | emit 1 message | 3 | 3/3 (44–100%) | 5/12 | 4.1 [2.6, 4.4] | 0.2 [−1.5, 0.9] | 0.61 | 1.63 | **130,656** + child 78,628 | **+66.17%** (2.66× net) |

Every transaction took exactly 1 round, so mean rounds is 1.00 in every cell and the per-transaction seat count was 5 throughout. Finalization (`FINALIZED`, which includes studionet's appeal window) took a median of 37 s overall and 58 s for the scan.

### 2.1 What the fee is made of

![Fee per cell relative to noop](charts/fee_by_cell.png)

Within every cell the execution fee was a single value (no spread at all), and across all 132 receipts:

```
estimatedGas = 314,512 + 16 × (receiptBytes − 1,032)        132/132 exact
receiptBytes = 1,024 + eqBlocksOutputsLength                132/132 exact
fee          = estimatedGas × 250,000,000 (receiptGasPrice)  132/132 exact
```

The constants are in the transaction's own `policy_snapshot`: `receipt_wrapper_bytes` 1,024, `calldata_gas_per_byte` 16, `receipt_gas_price` 250,000,000. `eqBlocksOutputsLength` is 8 for a call with no block and grows by each block's encoded agreed output (+10 bytes for the length-prefixed `200:577`, +6 for `YES`). Nothing else entered it: the storage bucket of `chargeableExecution` was 0 in 132/132 (with `gas_per_changed_slot` 1,000 in the policy), the GenVM execution bucket was 0, the transaction's own calldata (up to 64 KB) and the deploy's source size were not counted, and `gas_used` was 0 in every leader receipt. Time units were 700, 900 or 1,100 depending on how many validators voted rather than went idle, at 1 base unit each, so they are below 10⁻¹¹ of the fee. The charge is the same function of the receipt whatever the contract does in deterministic code.

**Messages** are the exception that costs real money. The parent's receipt gained a `messageReveal` charge of 208,112 gas (`consensusAdditionalGas`, 52,028 ×10⁹), making it 130,656 ×10⁹. The parent then funds the child with the message's budget, here the 120,000,000 ×10⁹ that `estimate_transaction_fees_for_write` allocated, and the child spends a normal 78,628 ×10⁹ and refunds the rest to the original sender when it finalizes. Net: 209,284 ×10⁹, 2.66× a `noop()`. The receipts alone show the parent "charged" 120,130,656 ×10⁹. The balance check shows the refund does come back:

| Lane | Transactions | Messages | Balance residual, receipts only | Residual with child refunds |
|---|---|---|---|---|
| main0, main1, main2 | 30, 29, 29 | 1 each | −119,921,372,000,009,294 each | **0** |
| main3, fat | 29, 15 | 0 | 0 | **0** |

### 2.2 Where the time goes

![Dose-response](charts/dose_response.png)

- **Non-deterministic blocks add seconds, not fee.** 0 → 1 → 2 → 3 web blocks: 3.9, 4.4, 4.7, 5.7 s (slope +0.64 s per block, CI 0.41–0.87). Leader execution rose 0.19 s and the median validator's 0.27 s per block; the rest is the commit/reveal wait for the slowest counted validator.
- **An LLM call is the expensive kind of non-determinism.** One one-word prompt added 3.8 s, six times a web block, with leader execution at 2.35 s instead of 0.71 s. Putting a web fetch inside the same block cost nothing extra (7.7 s either way).
- **Reading state is the most expensive thing measured.** `tm_scan` over 2,000 entries made 12,007 storage reads and took 24.5 s. Validators took 13.9 s median to re-execute it, against 5.1 s for the leader, so a heavy deterministic read is paid several times over in validation time. Writes were cheap in comparison: 200 TreeMap inserts added 0.8 s (CI 0.4–1.9), 200 DynArray appends nothing measurable (TreeMap inserts read the tree, 1,038 reads median for +200, against 9 for the DynArray).
- **Holding state is free; only touching it costs.** `noop()` on the contract with 2,000 entries and 256 KB took 3.4 s, no slower than on a fresh contract.
- **Compute is cheap until it is not.** 100k loop steps were invisible; 1M added 0.55 s of leader execution per million (CI 0.29–0.79) and +1.6 s end to end (CI −0.1–2.3, not separable from zero at n = 5).
- **Arguments and code size do not matter at these sizes.** A 64 KB argument: +0.4 s (CI −0.2–1.0). A deploy with 64 KB more source: same fee, 4.0 s against 2.7 s for the plain deploy (n = 3, CIs overlap).

## 3. Guidance for builders (studionet, GenVM v0.2.16)

1. **Budget time for non-determinism, not fee.** Each extra web block in a call costs about **+0.6 s** to acceptance (95% CI 0.4–0.9) and **0.05% of one round's fee**. An extra LLM block costs **about +3.8 s**. Merging a fetch and a prompt into one block costs no more than the prompt alone, so group work that is judged together into one block.
2. **Keep agreed outputs small; that is the only workload term in the fee.** Every byte a non-deterministic block returns into consensus costs 4 ×10⁹ base units (16 gas): 1 KB ≈ +5.2% of a `noop()`. Return a status, a number, a label or a hash, and do the bulk work in deterministic code after the block.
3. **One extra round costs more than anything in this table except a message.** All 132 calls here agreed in round 1 because every block returned a small canonical value. A rotation costs a whole additional receipt (78,628 ×10⁹, see [`../equivalence-benchmark`](../equivalence-benchmark/)), which equals the fee impact of about 2,000 web blocks or 19,700 bytes of agreed output.
4. **Avoid unbounded reads of storage in writes.** Iterating 2,000 TreeMap entries added 20 s, and validators spent 2.7× the leader's time on it. Keep running totals or indexes updated on write instead of scanning on read. Large state you do not touch costs nothing.
5. **Prefer `DynArray` appends to `TreeMap` inserts for append-only logs.** 200 appends: no measurable time; 200 inserts: +0.8 s and 115× the storage reads.
6. **A message is the one design choice that multiplies the fee.** Each emitted message costs the parent +66% and creates a child transaction with its own full fee (2.66× net here), and it locks the message budget until the child finalizes. With the SDK's targeted estimate that budget was 0.12 GEN, 1,526 times the net cost of a `noop()`. Batch messages where you can and make sure senders hold the escrow.
7. **Do not optimise storage size, argument size or code size for fees on studionet.** None of them changed the fee. They may on networks with a different policy (see Limits).

## 4. Limits

- **One network, one 23-minute window.** Studionet only, under its `policy_snapshot` of 4 Dec 2026 (storage price 250,000,000 per unit but a storage bucket of 0, `genPerTimeUnit` 1). Bradbury or Asimov may price storage, calldata or compute, and their committees and LLMs differ. The formula above is what studionet charged, not a protocol guarantee.
- **Small n in deterministic cells.** n = 5 (n = 3 for messages and the padded deploy) is enough for the fees, which had no spread, but timing intervals there are wide. A "+0" time change means "no effect larger than the CI", not "no effect".
- **No consensus failures by design.** Canonical outputs kept every call in round 1, so this measures the cost of workload in the happy path. Rotations, appeals and timeouts are covered by [`../equivalence-benchmark`](../equivalence-benchmark/) and [`../gas-simulator-scenarios`](../gas-simulator-scenarios/).
- **State grew during the run.** The main-lane TreeMaps grew with each `tm_put` (to 630 entries on the busiest lane), which is why `tm_put_10`'s storage reads ranged from 27 to 239 over the run. The "fat" contract was fixed at 2,000 entries before its cells ran.
- **One web source and one kind of prompt.** `https://example.com/` is small and fast; a slow or large page will cost more time per block. The LLM block is a one-word answer; long generations will take longer.
- **Messages: n = 3 and one fee setting.** The emit cell used `estimate_transaction_fees_for_write` (the only estimate that allocates a message budget). The 0.12 GEN escrow is that estimate's default allocation, not a minimum.
- **Idle seats were not controlled.** 41% of validator seats were idle (Studio's quorum short-cut). The heavier cells showed more idle seats (48% vs 39%), but the cell grouping was chosen after seeing the data and p = 0.09, so this is not a finding.
- **Leader and validator hardware is not observed.** The 2.7× validator/leader ratio on the scan is timing from monitoring timestamps; I cannot say whether it comes from hardware, cold caches or scheduling.

## 5. Reproduce

```bash
./run_all.sh            # lint, 63 tests, then analysis, charts and evidence from the shipped data
LIVE=1 ./run_all.sh     # also sends a fresh sample to studionet and collects it (resumable)
```

`scripts/run_bench.py` sends the plan (throw-away keys created in `~/.config/glkit/keys.json` under roles `xbench-*`, never printed or committed), `scripts/collect.py --wait` fetches every finalized transaction and its children, `scripts/analyze.py` writes the tables, `scripts/charts.py` the PNGs, `scripts/evidence.py` the hash list and `scripts/verify_balances.py` the balance check. The tests ([`tests/`](tests/)) run every contract method in genlayer-test 0.29.2 direct mode (web and LLM mocked, including a validator that sees a different page), and check the plan, the receipt parser, the fee formula against observed receipts, and the statistics helpers. `genvm-lint check contracts/exec_bench.py` passes.

## Files

| Path | What |
|---|---|
| `contracts/exec_bench.py` | The benchmark contract |
| `scripts/plan.py` | The 21 cells, n per cell, the shuffled job order |
| `scripts/run_bench.py` | Sends the plan on studionet (5 lanes, resumable) |
| `scripts/receipts.py` | Trims a transaction; turns it into a metrics row (timing, seats, fee fields) |
| `scripts/collect.py` | Fetches finalized transactions and their children |
| `scripts/analyze.py` | Tables, bootstrap and Wilson intervals, slopes, fee-formula check |
| `scripts/charts.py` | `charts/*.png` |
| `scripts/evidence.py` | `docs/LIVE_EVIDENCE.md`, `data/tx_hashes.csv` |
| `scripts/verify_balances.py` | Lane balances vs receipts → `data/balance_check.json` |
| `data/runs.jsonl` | Every send: job, lane, hash, client wall time |
| `data/run_log_*.txt` | Console logs of the pilot rep and the main run |
| `data/deployments.json` | The five contract addresses and deploy transactions |
| `data/transactions.jsonl.gz` | Trimmed raw transactions (all rounds, receipts, monitoring, `fee_accounting`) |
| `data/metrics.jsonl`, `data/summary.json`, `data/summary.md` | Per-transaction metrics and the generated tables |
| `docs/LIVE_EVIDENCE.md` | Every hash with its cell and receipt figures |
