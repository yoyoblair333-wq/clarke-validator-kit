# Replicating the genlayer-js test suites, then running the SDK against studionet

**Does GenLayer's official JavaScript SDK pass its own tests, and do its documented flows work on the hosted studionet today?** Mostly yes. At the v2.2.0 release commit, the unit suite passes 290 of 290. The SDK already fixes the problem that broke every genlayer-py contract test: on a fee-enabled chain it refuses a deploy or write without `fees` *before* sending anything, instead of letting it revert on chain. On studionet, the deploy, read, write, fee-estimate and simulation flows from the README all worked. I found 4 real problems, each with a patch and a re-run. (1) The testnet smoke suite reports 9 passes that happen even when the network cannot be reached. (2) `fundAccount()` refuses studionet, although studionet accepts the call and genlayer-py allows it. (3) 8 README examples do not compile against the SDK's own types; one of them silently connects to localnet. (4) `debugTraceTransaction`, documented without a network caveat, is not served by studionet. Two genlayer-py findings reproduce exactly: the `py-genlayer:test` and `:latest` runners are rejected, and a message-emitting write without `messageAllocations` ends CANCELED.

Date: 4 December 2026, 20:07 to 20:38 UTC. Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999). Author: 3books / ForeignRiches Capital, Clarke validator operator. Nothing was filed upstream; the patches are proposals.

Every number below is in [`data/results/summary.json`](data/results/summary.json), which names its source file and field. [`verify.py`](verify.py) recomputes each one from the raw logs without sharing code with the builder (result at the end).

## Key numbers

| What | Number | Source |
|---|---:|---|
| Unit suite as CI runs it (`npm test` = `vitest --typecheck`), 15 files | **290 / 290 passed**, no type errors | `data/logs/01-unit.log` |
| Lint (`eslint . --ext .ts`) | clean | `data/logs/02-lint.log` |
| Smoke suite as documented (`npm run test:smoke`, 3 testnets) | 15 passed, 42 failed: all 42 `fetch failed` (testnet hosts blocked from this sandbox) | `data/logs/03-smoke.log` |
| ...of the 15 passes, passes that do not depend on the network answering | **9** (6 early `return`s, 3 `gen_call` checks that accept a transport failure) | runs 03 vs 05 in `tests.csv` |
| Smoke with patch 01, same blocked network | 6 passed, 45 failed, 6 skipped | `data/logs/05-smoke-patched.log` |
| Smoke pointed at studionet (patches 01+02) | 6 passed, 3 skipped (Bradbury-only), 10 not applicable (SDK refuses staking on Studio chains, by design) | `data/logs/10-smoke-studionet.log` |
| Studionet harness steps (README flows; mine) | 14: 13 as expected, 1 not ([S11](#studionet-harness), trace RPC missing) | `data/studionet/04-studionet-steps.jsonl` |
| SDK refuses no-fee deploy / write before sending | **yes / yes**, 0 transactions sent | steps S03, S09 |
| Time from send to observed FINALIZED, simple deploys and writes | 61.1 to 77.9 s (5 transactions) | steps S04 to S07, S12 |
| Generic `estimateTransactionFees()` vs Studio's per-write quote, same write | 100000000000010352 vs 377414400010352 wei: **265 times larger** | step S10 |
| README TypeScript blocks / blocks that fail to compile | 15 / 6 (8 distinct defects, plus 4 non-defects such as `"0x..."` placeholders) | `data/logs/07*.log` |
| ...after patch 04 | **0 defects** (4 non-defects remain) | `data/logs/09-readme-typecheck-patched.log` |
| Unit suite with patch 03 | 292 / 292 (290 + 2 new tests) | `data/logs/06-unit-patched.log` |
| Studionet budget used: transactions / peak requests in one minute / non-200 responses | **9** of 80 / **20** of 30 / 0 | the three request logs |

## How this differs from existing kit work

| Kit item | What it did | What this adds |
|---|---|---|
| [research/replicate-genlayer-py](../replicate-genlayer-py/) | Ran genlayer-py's unit, smoke and contract e2e suites; the contract suite failed 11/11 on studionet (F1 no fees, F2 runner, F3 old API, F4 message allocations) | The **JavaScript** SDK, a separate codebase with its own suites. genlayer-js has no studionet e2e suite in its repo (its live tests run in `genlayerlabs/genlayer-e2e`, which is not public), so I re-pointed its own smoke suite at studionet and wrote a harness from its README flows. Each py root cause is re-tested from JS (table below): F1 is **already fixed** in JS, F2 and F4 **reproduce**, and 4 JS-only problems are new. |
| [research/docs-vs-code](../docs-vs-code/) | Checked that the 19 genlayer-js methods the docs name exist in 2.2.0 (they all do), on docs.genlayer.com | Checks whether the **SDK's own README examples compile and run** against the SDK's own types: 8 defects in 6 blocks, one with a silent runtime effect. Different document, and a deeper check than "the method exists". |
| [research/fee-simulator](../fee-simulator/) | Fee arithmetic and invariants in the simulator | Live fee behaviour through the JS SDK: the client-side no-fee refusal, generic vs per-write quote (265 times), and the need for `messageAllocations` on writes that emit messages. |

## Method

| Item | Value |
|---|---|
| Repo / commit | `genlayerlabs/genlayer-js` @ `87ddb682946f09e8824774d293e1c12796012ce7` = tag `v2.2.0` = head of `v2` and `v2-dev`; npm `latest` is 2.2.0 ([`data/inputs/repo-refs-and-toolchain.txt`](data/inputs/repo-refs-and-toolchain.txt)) |
| Why not `main` | The default branch `main` is at `1b7f50a` (10 June 2026, package version 1.1.8). The repo's own `docs/BRANCHING.md` calls `v2-dev` the active line, and a workflow is meant to fast-forward `main` to it; `main` is an ancestor of `v2`, so that is possible, but it has not happened. Why, I did not check. |
| Toolchain | node 22.23.5, npm 10.9.9, `npm ci` from the repo's lockfile, vitest 2.1.1, TypeScript 5.6.2, viem 2.29.0 |
| Network | hosted studionet. `sim_getFeeConfig` reports `enabled: true` (step S01) |
| Account | one throw-away key, role `rjs` in `~/.config/glkit/keys.json`, created under `keys.json.lock` with mode 0600 and never printed. Funded with test GEN through `sim_fundAccount`. Leak scan: 0 hits |
| Politeness | every studionet request goes through [`scripts/throttle_fetch.mjs`](scripts/throttle_fetch.mjs): User-Agent `glkit-replicate-genlayer-js/0.1`, at least 2.1 s between requests, at most 30 in any 60 s, and a transaction budget checked **before** sending. Sent hashes are stored in `data/studionet/state.json` and looked up on resume instead of being re-sent (used once, after a session restart) |

What I ran, in order (all in [`run_all.sh`](run_all.sh)):

1. The repo's suites, exactly as CI and its docs run them: `npm test`, `eslint`, `npm run test:smoke`.
2. [`scripts/studionet_e2e.mjs`](scripts/studionet_e2e.mjs), a 14-step harness that runs the README's documented flows against studionet. **These steps are mine, not Labs' tests.** The contracts are in [`contracts/`](contracts/). One is the genlayer-py Storage fixture verbatim, so the runner results compare directly.
3. The patched checkout (patches 01 to 04 applied): smoke on the blocked network, unit suite, smoke pointed at studionet, and the patched `fundAccount` on studionet.
4. [`scripts/readme_typecheck.py`](scripts/readme_typecheck.py): every `typescript` block in the README is compiled alone against the SDK's built `.d.ts`. Names the reader is meant to supply (addresses, a key) are declared; inside complete examples nothing else is. Plus an offline runtime probe ([`scripts/readme_runtime_probe.mjs`](scripts/readme_runtime_probe.mjs), network disabled).

## Results

### The repo's own suites

| Suite | As documented | With patches | Notes |
|---|---|---|---|
| Unit (`npm test`) | **290 / 290** | 292 / 292 (patch 03 adds 2) | offline; includes the `.test-d.ts` type tests |
| Lint | clean | patched files clean | run without `--fix` so the checkout stays unmodified |
| Smoke, Asimov / Bradbury / Clarke | 15 pass, 42 fail | patch 01: 6 pass, 45 fail, 6 skip | every failure is `fetch failed`: this sandbox's proxy does not allow the testnet RPC hosts (environment, not the SDK) |
| Smoke, studionet (patch 02 adds the option) | not possible unpatched | 6 pass, 3 skip, 10 "not applicable" | the 10 are staking reads; the SDK throws `Staking is not supported on studio-based networks` on purpose |

The 9 passes that do not need the network (`data/results/summary.json` → `smoke_vacuous_pass_tests`):
- 6 tests start with `if (name !== "Bradbury") return;`, so on Asimov and Clarke they pass without running. Patch 01 changes them to `it.skipIf(...)`, which reports them as skipped.
- 3 `gen_call should be available` tests catch any error and only check that it is not "method not found". `fetch failed` is not, so the test passes when the host is unreachable. Patch 01 also rejects transport errors. On studionet the patched test passes for the right reason: studionet answered with RPC error -32001 "Contract … not found" (`data/logs/10-smoke-studionet-requests.jsonl`).

Smaller test note, not patched: `getTransaction should decode without crashing on a recent finalized tx` only fetches the block number and never calls `getTransaction`.

### Studionet harness

| Step | What (README flow) | Result |
|---|---|---|
| S01 | chain id, fee policy | 61999, fee policy enabled |
| S02 | fund the account | SDK `fundAccount()` **throws** `Client is not connected to the localnet`. The raw `sim_fundAccount` RPC is accepted. (A first attempt errored before the fallback was added; both records are in the steps log.) |
| S03 | deploy **without** fees | SDK throws `fees are required on this chain…` and **sends 0 transactions** (as the README says) |
| S04 | deploy the genlayer-py fixture as-is (`py-genlayer:test`, old API) | FINALIZED with FINISHED_WITH_ERROR, leader `invalid_contract runner malformed` (same as genlayer-py F2) |
| S05 | current API with `py-genlayer:latest` | same rejection (same as genlayer-py) |
| S06 | current API with the pinned runner hash; read `get_storage` | FINISHED_WITH_RETURN, reads `"hello"` |
| S07 | write with `estimateTransactionFeesForWrite`, then the README's wait call with its defaults | FINALIZED 61.3 s after sending; the README-default wait returned after 34.1 s |
| S08 | read after the write | `"world"`. The second read passes the README's `stateStatus: "accepted"`, which is **not a `readContract` option** and is ignored, so this step does not test accepted-versus-final reads |
| S09 | write **without** fees | refused before sending, 0 transactions |
| S10 | `simulateWriteContract(includeReceipt)` → `estimateTransactionFeesFromSimulation` | works. `feeAccounting` is returned and the from-simulation quote equals the per-write quote. The generic estimate is 265 times larger |
| S11 | `getTransaction` lifecycle, `getTriggeredTransactionIds`, `debugTraceTransaction` | first two work. **`debugTraceTransaction` fails**: studionet answers that `gen_dbg_traceTransaction` does not exist |
| S12 | deploy a Caller contract that emits one message | FINISHED_WITH_RETURN |
| S13 | message-emitting write with the generic estimate (no `messageAllocations`) | leader FINISHED_WITH_RETURN, but the transaction ends **CANCELED** (status 8) after a 10-minute wait. No child transaction; the target still reads `"world"` (same as genlayer-py F4) |
| S14 | the same write with `estimateTransactionFeesForWrite` (1 message allocation) | FINALIZED; the child transaction FINALIZED; the target reads `"via-forwrite"` |

Transactions: `data/studionet/tx/*.json` (simplified receipts) and the hashes in `data/studionet/state.json`.

### README examples (`data/results/readme_diagnostics.csv`)

| README line (pinned) | Defect | Effect |
|---|---|---|
| 79 to 80 | missing comma after `args: []` (tsc reports it on line 80) | syntax error. It also hid the next row from the compiler |
| 80 | `stateStatus: "accepted"` | not a `readContract` option. TypeScript rejects it; plain JS ignores it silently. The real option is `transactionHashVariant` |
| 90 | `createClient({ network: localnet })` | `network` is not a client option. **Runtime probe:** `createClient({network: studionet})` gives chain id **61127 (localnet)**, because the client falls back to localnet (`src/client/client.ts:145`) |
| 99 | `value: 0` | typed as bigint (`0n`); runtime effect not tested |
| 103 | `hash: txHash` | `txHash` is undefined; the example names it `transactionHash` |
| 104 | `TransactionStatus.FINALIZED` | not imported in that example. The `status` option is also deprecated in favour of `waitUntil` (the SDK prints a warning, `data/logs/04-studionet-run1.log`) |
| 384 | MetaMask example reads `txHash` before declaring it | `ReferenceError` at runtime |
| 474 | `createOperatorRegistration` | used but not imported (it is exported by the package) |

The "Writing a transaction" example also sends no `fees`, so on studionet it would throw (step S09). Patch 04 adds a per-write fee quote to it.

## Root causes

| # | Problem | Class | Evidence | Patch |
|---|---|---|---|---|
| J1 | Smoke suite: 9 passes that do not need the network (early `return`, `gen_call` accepting transport errors) | **Test bug** | runs 03 vs 05 | [01](patches/01-smoke-no-vacuous-passes.patch) |
| J2 | Smoke suite can only target the three testnets | Test limitation (not a bug) | test source | [02](patches/02-smoke-select-networks-incl-studionet.patch) adds `SMOKE_CHAINS`; the default is unchanged |
| J3 | `fundAccount()` checks `chain.id === localnet.id`, so it refuses studionet and studioDevnet, though studionet serves `sim_fundAccount`. genlayer-py checks "is a Studio chain" ([`genlayer_py/accounts/actions.py#L23`](https://github.com/genlayerlabs/genlayer-py/blob/38dc2bec7d739f546f25a9b9d31959dc5c61b435/genlayer_py/accounts/actions.py#L23)) | **SDK bug** (cross-SDK inconsistency) | S02 | [03](patches/03-fundAccount-allow-all-studio-chains.patch): `!chain.isStudio`; 2 unit tests; patched SDK funded on studionet (`data/studionet-patched/`) |
| J4 | 8 README examples do not compile; `network:` silently means localnet | **Docs bug** | typecheck runs 07, 07b; probe 08 | [04](patches/04-readme-examples-compile.patch): 0 defects left |
| J5 | `debugTraceTransaction` (`gen_dbg_traceTransaction`) not served by studionet; the README gives no network caveat | **Studionet behaviour + docs gap** | S11 | none (whether Studio has an equivalent was not checked) |
| J6 | `py-genlayer:test` and `:latest` runner headers rejected; only a pinned hash deploys | **Studionet behaviour / outdated fixture** (same as py F2) | S04, S05, S06 | none (fixture issue lives in genlayer-py) |
| J7 | A write that emits a message without `messageAllocations` is accepted, then ends CANCELED | **Usage + studionet behaviour** (same as py F4). The JS README does document `messageAllocations` | S13 vs S14 | none. Usability note: the generic estimate could warn, or `writeContract` could, when the target method emits |
| J8 | Testnet RPC hosts unreachable | **Environment** (sandbox proxy) | run 03 | none |

### Compared with the genlayer-py findings

| genlayer-py root cause | In genlayer-js 2.2.0 |
|---|---|
| F1: `fees=None` reverts on chain with `FeesDistributionMissing` | **Fixed by design.** The SDK checks the fee policy and throws before sending (S03, S09; `src/contracts/actions.ts` `_resolveTransactionFees`) |
| F2: `:test` and `:latest` runners rejected | **Same** (S04, S05), with the identical leader payload |
| F3: fixtures use the pre-v0.3 contract API | Not applicable: genlayer-js ships no contract fixtures. The py fixture still fails from JS (S04) |
| F4: message-emitting write canceled without `messageAllocations` | **Same** (S13), and fixed the same way with the per-write quote (S14) |
| F5: smoke suite cannot reach the testnet RPC | **Same environment limit.** In JS it is worse: the suite reports 9 passes regardless (J1) |
| F6: Studio rate limit and DB errors | **Not seen.** 0 non-200 responses and no RPC errors other than the expected ones, at 20 requests per minute or fewer |
| Docs: README example that would not run | **Same class, more of it:** 8 defects in the JS README (J4) |
| New in JS only | J1 vacuous smoke passes, J3 `fundAccount` guard, J5 trace RPC missing on studionet |

Overlap verdict: the shared *network* findings (F2, F4) reproduce exactly from a second SDK, which makes them studionet properties rather than SDK quirks. The *SDK* findings do not overlap: the JS SDK has fixed py's biggest one (F1), and its own problems are different (J1, J3, J4, J5).

## Patches and re-runs

All four apply cleanly, in order, to the pinned commit (`git apply`, checked in a fresh checkout). Re-runs:

| Patch | Re-run | Before → after |
|---|---|---|
| 01 smoke honesty | smoke, blocked network | 15 pass / 42 fail → 6 pass / 45 fail / 6 skip; the 9 network-independent passes are gone |
| 02 smoke network choice | smoke with `SMOKE_CHAINS=Studionet` | could not run → 6 pass / 3 skip / 10 not applicable |
| 03 `fundAccount` on Studio chains | unit suite; S02 with the patched build | 290 → 292 pass; `fundAccount` on studionet: throws → works (1 transaction) |
| 04 README examples | typecheck | 8 defects → 0 |

## Limits

- **No testnets.** The sandbox proxy blocks `rpc.testnet-chain.genlayer.com` and the other testnet hosts, so the smoke suite's real targets were not reached. Bradbury-only checks and staking reads are untested here.
- **The JS SDK's real e2e suite was not run.** It lives in `genlayerlabs/genlayer-e2e`, which this session could not access (private or absent). My 14 harness steps are a substitute built from the README; they are not Labs' tests.
- **One pass each.** Each studionet step ran once (S02 twice). The finality times (61 to 78 s) are single observations on a shared network on one evening. The README's default wait (3 s × 10 retries) returned after 34.1 s here, a thin margin. genlayer-py's tests took 87 to 434 s. I make no claim about how often the default times out.
- S13's 10-minute wait ended with the transaction CANCELED. I did not read the vote records to confirm the NO_MAJORITY path that genlayer-py saw.
- The pinned runner hash comes from genlayer-py's study (genlayer-project-boilerplate). Studionet's rejection of `:latest` may be deliberate policy.
- The typecheck uses strict mode off and declares reader-supplied names. A stricter setup would report more; I counted only errors a reader would hit.
- Lint was run without `--fix` (CI uses `--fix`). That does not change what is reported.

## Reproduce

```bash
./run_all.sh /tmp/replicate-genlayer-js     # clone + pin + npm ci, steps 1-11, then build, manifest, verify, leak scan, tests
```

About 25 to 35 minutes, mostly studionet finality (S13 alone waits up to 10 minutes). A re-run resumes from `data/studionet/state.json`: stored hashes are looked up, not re-sent.

| File | Purpose |
|---|---|
| [`run_all.sh`](run_all.sh) | every run in this README, in order |
| [`scripts/studionet_e2e.mjs`](scripts/studionet_e2e.mjs) | 14-step studionet harness (resumable, budgeted) |
| [`scripts/throttle_fetch.mjs`](scripts/throttle_fetch.mjs) | request spacing, User-Agent, transaction budget, request log (no request bodies) |
| [`scripts/vitest.studionet.config.ts`](scripts/vitest.studionet.config.ts) | runs the smoke suite with the throttle as a setup file |
| [`scripts/readme_typecheck.py`](scripts/readme_typecheck.py), [`scripts/readme_runtime_probe.mjs`](scripts/readme_runtime_probe.mjs) | README compile check and offline `network:` probe |
| [`scripts/keys_rjs.py`](scripts/keys_rjs.py) | creates role `rjs` under `keys.json.lock`; never prints the key |
| [`scripts/build_results.py`](scripts/build_results.py) | `tests.csv`, `studionet_steps.csv`, `readme_diagnostics.csv`, `summary.json` |
| [`scripts/make_manifest.py`](scripts/make_manifest.py) | `MANIFEST.json` (SHA-256, producer, inputs of all 52 data, patch and contract files) |
| [`verify.py`](verify.py) | independent re-derivation of every headline number from the raw logs |
| [`scripts/leak_scan.py`](scripts/leak_scan.py) | fails if any key from `keys.json`, or a private-key pattern, appears in this folder |
| [`tests/`](tests/) | 16 offline tests: parser, stats, manifest, leak scan, throttle |
| `data/logs/`, `data/results/`, `data/studionet/`, `data/studionet-patched/` | raw output of every run |

## Verified and not verified

**Verified by `python3 -I verify.py` (37 / 37 PASS):** every number in "Key numbers" and the tables above, re-derived from the plain-text vitest logs, typecheck logs and JSONL step and request logs; the governor limits (9 transactions, at most 20 requests in any clock minute across all three request logs); and all 52 SHA-256 hashes in `MANIFEST.json`. `pytest`: 16 / 16 pass. Leak scan: 0 hits against every key in `keys.json`.

**Read from source, not executed:** the fee guard's location (`_resolveTransactionFees`), the client's localnet fallback (`client.ts:145`), the genlayer-py `fund_account` check, and the CI and branch policy files.

**Not verified:** testnet behaviour; the private genlayer-e2e suite; why `main` is not fast-forwarded; whether studionet offers another trace method; whether S13 went through NO_MAJORITY; how often finality exceeds the README's default wait.
