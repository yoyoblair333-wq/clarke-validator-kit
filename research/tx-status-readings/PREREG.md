# Pre-registration: one transaction, five readings

Frozen on 5 Dec 2026, before any decoder was run and before any studionet transaction was sent. Everything below is committed in the same commit as the pinned sources (`pinned/`, `SOURCES.json`), the extraction script (`scripts/extract.py`) and the contract (`contracts/status_lab.py`). Changes after this commit are listed as numbered deviations in the README.

## 1. Clients and pins

| id | client | pin | where its status vocabulary lives |
|:--|:--|:--|:--|
| JS1 | genlayer-js 1.2.0 (npm, the version `^1.1.8` resolves to; pinned by genlayer-project-boilerplate `e685f1f`, `package.json:14`, `frontend/package.json:25`) | tarball sha256 `d6c57bc9…6e26` | `dist/chunk-EY35NPSE.js` (compiled) |
| JSM | genlayer-js `main` (1.x line source) | `1b7f50a` | `src/types/transactions.ts` |
| JS2 | genlayer-js 2.2.0 | `v2.2.0` = `87ddb68` | `src/types/transactions.ts`, `src/transactions/actions.ts`, `lifecycleFallback.ts` |
| PY19 | genlayer-py 0.19.2 (PyPI wheel = tag `v0.19.2` `0a87db3`, files identical) | `0a87db3` | `genlayer_py/types/transactions.py`, `transactions/actions.py` |
| PY20 | genlayer-py 0.20 (`v0.20-dev` = `main`; no 0.20 release on PyPI) | `38dc2be` | same files |
| ST | GenLayer Studio backend | `v0.123.6` = `41c7366` | `models.py` (DB enum), `transactions_processor.py` (`TRANSACTION_STATUS_CODES`), `protocol_rpc/endpoints.py` (lifecycle names) |
| EX | Studio explorer | `41c7366` | `explorer/src/lib/types.ts`, `constants.ts`, `hooks/useTransactionPolling.ts` |
| GS | GLSim (genlayer-testing-suite) | `aa8f27f` | `glsim/state.py`, `glsim/server.py` |

How each decodes status (read from source, to be confirmed by the runs):

- **JS1** Studio path (`index.js` `getTransaction`): takes Studio's name, maps `ACTIVATED`→`PENDING`, converts the name to its own ordinal (`transactionsStatusNameToNumber`), stores the number in `status` and the name in `statusName`. Chain path: decodes the contract's ordinal with its own table (11 = `READY_TO_FINALIZE`, 12 = `VALIDATORS_TIMEOUT`, 13 = `LEADER_TIMEOUT`). `waitForTransactionReceipt` stops when `isDecidedState(String(status))`, which compares against its own ordinals.
- **JS2** Studio path: same name→number step with the protocol table (11 = `VALIDATORS_TIMEOUT`, 12 = `LEADER_TIMEOUT`, 13 = `LEADER_REVEALING`) and adds `lifecycle = transactionLifecycleFromStoredStatus(name, transaction.result)`. For `FINALIZED` the outcome comes from the **numeric** `result` (3 → `MAJORITY_TIMEOUT` → `"validators-timeout"`).
- **PY19/PY20** Studio path: `ACTIVATED`→`PENDING`, `lifecycle = transaction_lifecycle_from_protocol_status(name)`, and for finalized transactions the outcome comes from `result_name` (`"TIMEOUT"` is not a `TransactionResult` member they map, so no outcome). The `status` field is removed from the returned transaction.
- **ST** stores names (11, including `ACTIVATED`); `gen_getTransactionStatus` answers a name (positional form) or `{status, statusCode}` (object form, codes from `TRANSACTION_STATUS_CODES`, where `ACTIVATED` = 2 = `PROPOSING`); `gen_getTransactionLifecycle` answers protocol names (`"Accepted"`) and codes.
- **EX** treats `ACCEPTED`, `UNDETERMINED`, `LEADER_TIMEOUT`, `VALIDATORS_TIMEOUT`, `CANCELED`, `FINALIZED` as terminal; `useTransactionPolling` stops polling at a terminal status. Tabs: Completed = `ACCEPTED`,`FINALIZED`; Failed = `UNDETERMINED`,`LEADER_TIMEOUT`,`VALIDATORS_TIMEOUT`,`CANCELED`.
- **GS** has 5 names, including `FAILED`, which no other vocabulary has.

## 2. Extraction rule (frozen)

`scripts/extract.py` reads only: enum declarations (TS `export enum`, compiled `X["NAME"] = "value"`, Python `class X(str, Enum)` / `enum.Enum`), number-to-name tables (`{"N": Enum.MEMBER}`), name-to-code tables (`{"NAME": N}`), name tuples, explicit name sets/arrays (`DECIDED_STATES`, `_DECISION_STATUSES`, `TERMINAL_STATUSES`, the explorer tab arrays) and the explorer's `TransactionStatus` union type. Each target is located by one anchor regex that must match exactly one line; every entry keeps its 1-based line. Names are compared through `canon()` (upper case, non-alphanumerics removed), so `LeaderTimeout`, `LEADER_TIMEOUT` and `Leader Timeout` are one status. Consensus-result tables are extracted too (scope `result`) only because the SDKs' lifecycle projection reads them for finalized transactions.

Ground truth for an **ordinal** is the protocol table: the one Studio's own `gen_getTransactionLifecycle` emits (`_PROTOCOL_TRANSACTION_STATUS_NAMES`), which JS2, PY19 and PY20 also carry. Ground truth for a **Studio name** is the name itself; for a **Studio code**, `TRANSACTION_STATUS_CODES`. Ground truth for a **finalized transaction's outcome** is the last decided status observed live before `FINALIZED` (from the polling log).

## 3. What counts as a mislabel

For one input (an ordinal, a name, or a live record) and one client output (status name, lifecycle state, lifecycle outcome, or a decided / not-decided predicate):

- **OK**: same concrete status / state / outcome as the ground truth (after `canon()`; `-` vs `_` in outcome spellings is a naming difference, not a mislabel).
- **MISLABEL**: the client names a *different* concrete status, state or outcome, or its decided predicate gives the opposite answer.
- **UNMAPPED**: the client throws, returns `undefined`/`None`/`NaN`, or returns no name.
- **UNDER-REPORT**: the client omits an optional field (e.g. a finalized outcome) that the ground truth has.

Classes: **A** = inside an SDK's own read path on a record studionet actually returned; **B** = an SDK's *exported* table applied to an ordinal studionet actually returned (`statusCode`, `storedStatusCode`); **L** = latent (offline only; the input does not occur on studionet, e.g. chain ordinals). The hypothesis "at least one widely used client mislabels a real studionet or Clarke status" is **supported** if at least one class A or B MISLABEL is observed live. Clarke results cannot count here (arm untested; see section 7).

## 4. Predictions (P = must hold for the stated reason; numbers are counts)

Offline, exhaustive (ordinals 0–20 and every name string from every vocabulary, through each SDK's exported functions):

- **O1** JS1's table differs from the protocol table at exactly ordinals 11, 12, 13 (3/14); JSM's at 11–14 (adds 14 = `LEADER_REVEALING`). The npm 1.2.0 dist has 14 names, not 15.
- **O2** JS1 `isDecidedState`: ordinal "11" (protocol `ValidatorsTimeout`, decided) → `false`; "13" (protocol `LeaderRevealing`, processing) → `true`. All other 0–13 agree with the protocol's decided set.
- **O3** JS2, PY19, PY20 agree with each other on 0–13 (14/14) and none maps 14–20.
- **O4** Lifecycle projection is total over the 14 protocol statuses in JS2 and PY19/PY20 and the two agree on state and outcome for 14/14 (outcomes spelled `validators-timeout` vs `validators_timeout`). Every other string (`ACTIVATED` outside the Studio path, `READY_TO_FINALIZE`, `FAILED`) raises in both.
- **O5** GLSim's `FAILED`: JS2 lifecycle throws, PY19/PY20 raise, JS1 yields `status = NaN` (UNMAPPED ×3 SDK lines).
- **O6** Finalized outcome from result: JS2 with numeric 3 → `validators-timeout`; PY with `"TIMEOUT"` → none. Studio writes result 3 / `"TIMEOUT"` for both leader and validators timeouts (`transactions_processor.py:410–416, 1112–1116`).
- **O7** `ACTIVATED`: Studio code 2 (= `Proposing`), both SDKs `PENDING` (1). Reported as a vocabulary conflict (which is right is a question for Labs), not as a mislabel.

Live on studionet (section 5 transactions):

- **L1** `eth_getTransactionByHash.status` is a name string for every status reached; never a number. `gen_getTransactionStatus` positional form returns the same name; object form returns `{status, statusCode}` with `statusCode` = `TRANSACTION_STATUS_CODES[status]`; `gen_getTransactionLifecycle` returns protocol names and codes consistent with that table.
- **L2** JS1, JS2, PY19, PY20 read every live record without MISLABEL of the *stored status* or lifecycle *state* (JS1 names round-trip through its own table).
- **L3 (class A)** For the transaction that ends in a leader timeout, once `FINALIZED`: JS2 `lifecycle = {state: "finalized", outcome: "validators-timeout"}` → MISLABEL; PY19/PY20 `{state: "finalized"}` → UNDER-REPORT.
- **L4 (class B)** JS1's exported `transactionsStatusNumberToName` applied to the live `statusCode` 11 (validators timeout) gives `READY_TO_FINALIZE`, and to 12 (leader timeout) gives `VALIDATORS_TIMEOUT` → 2 MISLABELs; JS1 `isDecidedState` on live code "11" → `false` → MISLABEL.
- **L5 (explorer)** For every live transaction that sat in `ACCEPTED`, `UNDETERMINED`, `LEADER_TIMEOUT` or `VALIDATORS_TIMEOUT`, the explorer's own stop rule (`isTerminalStatus`) would have stopped polling while studionet later changed the status (to `FINALIZED`, or back into processing during an appeal): stale-view count = number of such transactions. A transaction decided `UNDETERMINED` or `LEADER_TIMEOUT` moves from the Failed tab to the Completed tab once `FINALIZED`: reported as a classification defect (not counted toward the hypothesis).

Optional local GLSim arm (only if GLSim starts offline here): **G1** a call that raises is stored as `FAILED` and returned as a name by both `eth_getTransactionByHash` and `gen_getTransactionStatus`; **G2** PY19 `get_transaction` raises, JS2 `getTransaction` throws, JS1 returns `status: NaN`.

## 5. Studionet plan (budget: at most 12 transactions; at most 400 JSON-RPC requests)

Sender: a new test key, role `txstatus-runner` in the kit key file. Fees from `client.estimate_transaction_fees()` with leader 100 / validator 200 time units, rotations `[0]`, appeal rounds 0 (1 for T6).

| step | transaction | aim |
|:--|:--|:--|
| D1, D2 | deploy `contracts/status_lab.py` twice (labs A and B) | two independent queues so the two 10-minute stalls overlap |
| T1 | A.`agree()` | control: `ACCEPTED` → `FINALIZED` |
| T2 | A.`vote(0)` | `UNDETERMINED` → `FINALIZED` |
| T3 | A.`stall("leader")` | `LEADER_TIMEOUT` → `FINALIZED` |
| T4 | A.`agree()` sent right after T3, so it waits in A's queue; then `sim_cancelTransaction` with the sender's signature | `CANCELED` |
| T6 | B.`agree()` with one appeal round funded; one appeal inside the window | `ACCEPTED` → processing again during the appeal → `ACCEPTED` → `FINALIZED` |
| A1 | the appeal of T6 (`appeal_transaction`) | (counts as a transaction) |
| T5 | B.`stall("validators")`, after T6 | `VALIDATORS_TIMEOUT` → `FINALIZED` |

Up to 2 retries in total. Each transaction is polled with `gen_getTransactionStatus` (positional, about 0.3 s) every 3–6 s, every 30 s while a stall is running. On every status change the runner records `eth_getTransactionByHash`, both `gen_getTransactionStatus` forms and `gen_getTransactionLifecycle`. At each decided status and at `FINALIZED`, all four SDKs read the transaction live (`getTransaction` / `get_transaction`). Every recorded raw record is also replayed offline through all four SDKs from a local replay server (same SDK code paths, studionet chain object, local endpoint). On `-32029` the runner backs off; it never retries a send blindly (it first looks the transaction up).

## 6. Negative controls

- **NC1** Ordinals 0–10 are identical in JS1, JSM, JS2, PY19, PY20 and Studio's lifecycle names: 11/11.
- **NC2** A planted swap of two entries (5 ↔ 6) in a copy of JS2's table is detected by the crosswalk comparison as exactly 2 differing ordinals; an unmodified copy shows 0.
- **NC3** T1 (`agree()`, never appealed): every SDK reads it without any MISLABEL, UNMAPPED or UNDER-REPORT, and both JS2 and PY give finalized outcome `accepted`.
- **NC4** Replay equals live: for every live SDK read, replaying the raw record captured in the same poll gives the identical normalised SDK output.
- **NC5** `verify.py` must fail when (a) one byte of a vendored source changes (git blob hash) and (b) one recorded label in a log is flipped.

## 7. Clarke arm (prepared, untested here)

`clarke/clarke_readings.mjs` is for Blair's validator host (the Clarke RPC is not reachable from the build machine). For the 20 most recent Clarke transactions it records the stored ordinal (`getTransactionLifecycle` through genlayer-js 2.2.0) and applies every client's table to it. Its results are not part of any count here.

## 8. Shared-enum proposal (deliverable, not a prediction)

One JSON file (`proposal/status_enum.json`, validated by `proposal/genlayer_status.schema.json`) lists the 14 protocol statuses with ordinal, protocol name, SCREAMING_SNAKE name, lifecycle state/outcome, decided flag, appealable flag, Studio aliases (`ACTIVATED`) and retired names (`READY_TO_FINALIZE`, ordinal 11 in genlayer-js ≤ 1.2.0). A stdlib generator writes Python and TypeScript constants; tests check the generated files against the JSON, against every protocol table in `data/crosswalk.json`, and that the planted swap of NC2 is rejected.

## Amendment 1 (5 Dec 2026, after the offline decoder runs, before any studionet transaction)

Procedure only; no prediction, rule or control changes.

- **Budget.** A request-by-request count of the section 5 plan came to about 420 JSON-RPC requests, so the cap is raised from 400 to **450**. A local counting forwarder enforces it and logs every request (`data/live/rpc_log.jsonl`). The transaction cap (12) is unchanged.
- **Polling form.** Transactions are polled with the object form `gen_getTransactionStatus({txId})`, which returns the name and the code in one request. The positional form is recorded at the first poll of each transaction and at every decided, `FINALIZED` and `CANCELED` status. Studionet's finality window was read once before the run: `sim_getFinalityWindowTime` = 30 s. Poll cadence: 8 s for the first minute of a status, then 20 s; 6 s while decided; 2 s for T6 until its appeal is sent.
- **Live SDK reads** are taken at 8 points (T1 `ACCEPTED` and `FINALIZED`, T2 `UNDETERMINED`, T3 `LEADER_TIMEOUT` and `FINALIZED`, T4 `CANCELED`, T5 `VALIDATORS_TIMEOUT` and `FINALIZED`) instead of at every decided and final status. Every recorded record, including all the others, is still read by all four SDKs through the replay server, and NC4 (replay = live) is checked at these 8 points.
