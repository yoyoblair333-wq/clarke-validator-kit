# Pre-registration: GLSim JSON-RPC conformance against studionet

Committed before any paired run. Changes after this commit go to `PREREG_AMENDMENTS.md`, dated, with the reason.

## Question

The GenLayer docs (genlayer-docs `264e880`, `pages/developers/intelligent-contracts/tooling-setup.mdx:240-250`) say GLSim "implements the GenLayer JSON-RPC protocol" and that frontends and integration tests can point at it. Does GLSim answer the JSON-RPC calls that genlayer-js 2.2.0 and genlayer-py 0.20 make the same way studionet (hosted GenLayer Studio) does? This study measures the protocol layer only: methods, envelopes, error codes, field names and types, status values, receipts, fee and vote records, and messages. Contract-execution differences GLSim inherits from running the Python runner natively were measured in `research/direct-mode-fidelity`; they are re-checked here only in a 5-case carry-over.

## Arms and pins

| Arm | What | Pin |
|:--|:--|:--|
| G | GLSim from genlayer-testing-suite source, `glsim --validators 5 --seed g36 --no-browser` | `aa8f27fa87e76702a8b62aa6445b4b49320ca93c` (version string 0.30.0-rc.2); GenVM runner bundle `v0.6.0-rc16` (what the loader resolves when the GitHub API refuses the version query) |
| G2 | GLSim from PyPI `genlayer-test==0.30.2` (wheel sha256 `3cd0408a…e226`), raw scenarios only | same flags |
| S | studionet, `https://studio.genlayer.com/api`, chain id 61999 | Studio version unknown in advance; every response's headers are logged |
| SDKs | genlayer-py `0.20.0rc1` (PyPI), genlayer-js `2.2.0` (npm, viem 2.58.10) | source reading at genlayer-py `38dc2bec…b435`, genlayer-js `87ddb682…2ce7` |
| Reference code | genlayer-studio `v0.123.6` `41c7366b…82af` | |

Contracts (`contracts/`): the same Box contract in two flavours, because the two arms cannot load the same file. Studionet accepts only the v0.2 runner `py-genlayer:1jb45aa8…` with the v0.2 API (`gl.Contract`); GLSim at `aa8f27f` cannot run that file (pilot P0, and `research/direct-mode-fidelity`, which found the same for Direct Mode). GLSim gets `py-genlayer:latest` with the v0.3 API (`gl.contract.Contract`, `gl.contract.get_at`, `emit(on="decided")` in place of `emit(on="accepted")`). The method names, signatures, storage and behaviour are identical; `diff` of the bodies shows only those two lines. Code-carrying fields are therefore masked (rule N6).

SDK clients: arm G uses each SDK's `localnet` chain with the endpoint set to GLSim (what the docs tell users to do); arm S uses each SDK's `studionet` chain. Every request goes through a local recording proxy (`harness/rpcproxy.py`), so the wire traffic of both arms is logged in the same format.

## Pilot P0 (disclosed, not scored)

Before this pre-registration, GLSim (arm G) was started and sent: `eth_chainId`; `gen_getTransactionLifecycle` (answered `-32601`); a genlayer-py deploy of a v0.3-API contract pinned to runner `1zr6nqk5…` (not in the `v0.6.0-rc16` bundle: reported `FINALIZED` with to_address zero and the error in `genvm_result.stderr`); then a deploy of a v0.2 file and a `py-genlayer:latest` file, both failing with `Failed to load contract: unexpected end of memory`. After a restart, a `py-genlayer:latest` deploy and read worked, and a v0.2 file failed with `name 'gl' is not defined`. No request was sent to studionet. Scenario X01 turns the "poisoned after a failed load" observation into a scored scenario.

## Method inventory (static, from SDK call sites)

`harness/extract_methods.py` → `data/method_inventory.json` lists every method-name literal in genlayer-js `src/` and genlayer-py `genlayer_py/`, with file and line, against GLSim's `RPC_METHODS` (`glsim/server.py:1095-1132`, 33 entries) and Studio's `@rpc.method` registrations (`backend/protocol_rpc/rpc_methods.py`). Wallet-side names (genlayer-js `PROVIDER_METHODS`, `src/client/client.ts:39-46`, plus `wallet_*`/`personal_*`) are excluded because they go to the browser wallet. Result: the SDKs name 21 node methods; 7 are not registered in GLSim:

| Method | SDK call sites |
|:--|:--|
| `eth_call` | genlayer-js `src/types/clients.ts:36` (and viem's contract reads) |
| `gen_estimateLatestAppealCharge` | genlayer-js `src/contracts/actions.ts:709, 2451`; genlayer-py `genlayer_py/contracts/actions.py:462` |
| `gen_getContractCode` | genlayer-js `src/contracts/actions.ts:177, 195` |
| `gen_getTransactionLifecycle` | genlayer-js `src/contracts/actions.ts:2368`, `src/transactions/actions.ts:333, 348`; genlayer-py `genlayer_py/transactions/actions.py:669` |
| `sim_cancelTransaction` | genlayer-js `src/transactions/actions.ts:618` |
| `sim_getConsensusContract` | genlayer-py `genlayer_py/chains/actions.py:32` |
| `sim_getTransactionsForAddress` | genlayer-js `src/types/clients.ts:43` |

All 21 are registered in Studio. Methods reached only through viem or web3 internals (for example `eth_getBlockByNumber`) do not appear as literals; the wire logs of the SDK scenarios record them.

## Scenarios

60 scenarios, frozen in `prereg/scenarios.json` with each one's predicted verdict (`match` / `differs`) and, for `differs`, the field expected to differ. Layers: 30 raw JSON-RPC (R01-R30, identical payloads; addresses and hashes come from each arm's own objects), 16 genlayer-py (T01-T16), 8 genlayer-js (J01-J08), 5 carry-over (C_*), 1 GLSim-only (X01). Planned studionet transactions: 13 (cap: 30 including retries; brief cap 60).

## Normalisation (applied identically to both sides, in this order)

- N1. The JSON-RPC `id` and `jsonrpc` members are compared exactly (the harness sends the same id to both).
- N2. A string matching `^0x[0-9a-fA-F]{64}$` becomes `<H32>` (`<H32_ZERO>` if all zero).
- N3. A string matching `^0x[0-9a-fA-F]{40}$` becomes `<ADDR>` (`<ADDR_ZERO>` if all zero).
- N4. A string starting `YYYY-MM-DDT` becomes `<TS>`.
- N5. Volatile keys keep only their JSON type and, for strings, whether they are hex quantities: `blockNumber`, `blockHash`, `number`, `timestamp`, `created_at`, `gasUsed`, `cumulativeGasUsed`, `gasLimit`, `size`, `nonce`, `tx_slot`, `last_vote_timestamp`, `timestamp_awaiting_finalization`, `timestamp_appeal`, `appeal_processing_time`, `parentHash`, and the results of `eth_chainId`, `net_version`, `eth_blockNumber`.
- N6. Code-carrying keys are masked to their JSON type: `contract_code`, `code`, `contract_snapshot`, `contract_state`, and the deploy transaction's `data.contract_code`.
- N7. Inside error messages and other free text, N2 and N3 are applied to embedded substrings.
- N8. Nothing else is masked. In particular status names, error codes, vote values, fee values and key sets are compared as returned.

## Comparison and what counts as a divergence

Both normalised responses are walked together. Every path is classified `match`, `missing_in_glsim`, `missing_in_studionet`, `type_differs`, `length_differs` or `value_differs`. A scenario diverges if any path is not `match`. Severity:

- HIGH: the outcome class differs (result / JSON-RPC error / `null` / HTTP status other than 200), `error.code` differs, a value differs at a status-like key (`status`, `status_name`, `statusName`, `result_name`, `resultName`, `txExecutionResultName`, `execution_result`, `vote`, any value under `votes`), or an SDK call succeeds on one arm and throws on the other, or returns a different value.
- MEDIUM: a key present on one side only, a JSON type difference, or a list length difference.
- LOW: any other scalar value difference after normalisation, including error message text.

A scenario's verdict is `match` or `differs` with its highest severity. "Branches a frontend or test would take differently" = HIGH. Predictions are scored on the verdict only; whether the predicted field is among the differing paths is reported, not scored. SDK scenarios compare, per SDK call: outcome (`ok` / `throw` + exception class), the returned value (normalised), and the sequence of JSON-RPC methods the call sent (reported, not severity-scored).

## Controls

- NC1 R01 `eth_chainId`, NC2 R02 `eth_getBalance` of a fresh address, NC3 T02 deploy-and-read: all three must be `match`. If any is not, the normaliser is wrong: stop, fix, amend, re-run.
- NC4 repeat: every raw scenario that does not depend on a transaction (R01-R28) is sent to studionet twice, at least 30 s apart; the two normalised responses must match. A scenario whose repeats differ is reported as unstable and excluded from the divergence count.
- PC1 (comparator positive control, offline in `verify.py`): a studionet response with one key removed must yield MEDIUM; with `error.code` changed must yield HIGH; with only a hash changed must yield `match`.

## Studionet etiquette

One test key (role `glsim-conformance` in the local key file, never printed). One plain fee estimate fetched once and reused for every write except T09. User-Agent `glsim-conformance/1`. Checksummed addresses. Transaction polling every 30 s. The proxy spaces studionet requests at least 2 s apart, backs off on HTTP 429 or JSON-RPC `-32029` honouring `Retry-After` (60 s if absent), and stops at 400 studionet requests in total.

## Deliverables

Per-scenario and per-method conformance tables re-derived by `verify.py` (stdlib only) from the logs; minimal reproducers for each HIGH divergence; a drop-in pytest file for GLSim's `tests/glsim/` (failing where GLSim differs from studionet) and a two-endpoint conformance runner for CI; README with limitations. Any security weakness found is kept out of this folder.
