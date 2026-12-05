# One transaction, five readings: how GenLayer's clients name a transaction's status

**In plain English:** every GenLayer transaction has a status: pending, accepted, undetermined, timed out, finalized, and so on. The SDKs (genlayer-js, genlayer-py), Studio, Studio's explorer and the local simulator GLSim each keep their own list of these names, and some also give them numbers. I took the same real transactions on studionet and read them through every one of those lists. Most readings agree. Four do not:

1. **genlayer-js 2.2.0 reports a finalized *leader* timeout as a *validators* timeout.** Studio stores result code 3 ("TIMEOUT") for both kinds of timeout, and genlayer-js 2.2.0 turns 3 into `validators-timeout`. Seen live on tx `0x63486e4c…137f` and reproduced offline from the recorded answer. genlayer-py 0.19.2 and 0.20 say nothing rather than something wrong.
2. **genlayer-js 1.2.0 (the version the official project boilerplate installs) numbers three statuses differently from everything else.** Its number 11 means `READY_TO_FINALIZE`, a status that no longer exists; 12 means validators timeout (everyone else: leader timeout); 13 means leader timeout (everyone else: leader revealing). Studionet itself hands out these numbers (`statusCode` 11 and 12 were returned live). Read through 1.2.0's table, a validators timeout becomes `READY_TO_FINALIZE` and counts as *not* decided, so a wait on it never ends. On studionet the SDK's own read path is not affected, because studionet sends names, not numbers. On Clarke, which sends numbers, it would be (Clarke arm prepared, not run here).
3. **Studio's explorer stops refreshing a transaction too early.** It treats `ACCEPTED`, `UNDETERMINED`, `LEADER_TIMEOUT` and `VALIDATORS_TIMEOUT` as final and stops polling, but on studionet every one of them later became `FINALIZED`, and an appeal can still run while the status reads `ACCEPTED` (seen live on tx `0x606a6433…3195`). Its tabs also move an undetermined or timed-out transaction from "Failed" to "Completed" once it is finalized.
4. **GLSim's `FAILED` status cannot be read by any SDK.** genlayer-js 2.2.0 and genlayer-py throw; genlayer-js 1.2.0 returns status `NaN` and its wait never returns.

The fix proposed here is one shared status file (JSON plus generated Python and TypeScript constants) that every client could import, so the numbers and names can no longer drift apart.

Independently verified: the clients, the extraction rule, the transactions to send and what would count as a mislabel were written down and committed before any decoder ran or any transaction was sent (`PREREG.md`, commit `dadd4e6`; amendment 1 before the live run, `95bc4dc`). `python3 -I verify.py` re-extracts every table from the vendored sources (each file checked against its upstream git blob) and re-derives every verdict from the recorded logs, offline, with the standard library only: **39/39 checks pass**.

## The five vocabularies (one-page table)

The full crosswalk, with file, line and commit for every entry, is [`data/crosswalk.json`](data/crosswalk.json); the generated one-page view is [`data/crosswalk.md`](data/crosswalk.md). Summary (number = ordinal; ✓ = name only; blank = absent):

| status | genlayer-js 1.2.0 (npm) | genlayer-js `main` 1b7f50a | genlayer-js 2.2.0 | genlayer-py 0.19.2 / 0.20 | Studio DB | Studio `statusCode` | Studio lifecycle | explorer "terminal" | GLSim |
|:--|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| UNINITIALIZED | 0 | 0 | 0 | 0 | | 0 | 0 | | |
| PENDING | 1 | 1 | 1 | 1 | ✓ | 1 | 1 | | ✓ |
| ACTIVATED | | | | | ✓ | **2** | | | |
| PROPOSING | 2 | 2 | 2 | 2 | ✓ | 2 | 2 | | |
| COMMITTING / REVEALING | 3 / 4 | 3 / 4 | 3 / 4 | 3 / 4 | ✓ | 3 / 4 | 3 / 4 | | |
| ACCEPTED | 5 | 5 | 5 | 5 | ✓ | 5 | 5 | **✓** | ✓ |
| UNDETERMINED | 6 | 6 | 6 | 6 | ✓ | 6 | 6 | **✓** | ✓ |
| FINALIZED | 7 | 7 | 7 | 7 | ✓ | 7 | 7 | ✓ | ✓ |
| CANCELED | 8 | 8 | 8 | 8 | ✓ | 8 | 8 | ✓ | |
| APPEAL_REVEALING / APPEAL_COMMITTING | 9 / 10 | 9 / 10 | 9 / 10 | 9 / 10 | | 9 / 10 | 9 / 10 | | |
| READY_TO_FINALIZE | **11** | **11** | | | | | | | |
| VALIDATORS_TIMEOUT | **12** | **12** | 11 | 11 | ✓ | 11 | 11 | **✓** | |
| LEADER_TIMEOUT | **13** | **13** | 12 | 12 | ✓ | 12 | 12 | **✓** | |
| LEADER_REVEALING | | **14** | 13 | 13 | | 13 | 13 | | |
| FAILED | | | | | | | | | **✓** |

Sources (all vendored in [`pinned/`](pinned/), hashes in [`SOURCES.json`](SOURCES.json)): genlayer-js 1.2.0 `dist/chunk-EY35NPSE.js:47–60` (npm tarball sha256 `d6c57bc9…6e26`); genlayer-js `main` `1b7f50a` `src/types/transactions.ts:45–59`; genlayer-js `v2.2.0` `87ddb68` `src/types/transactions.ts:65–78, 127–140, 161–166`; genlayer-py `v0.19.2` `0a87db3` `genlayer_py/types/transactions.py:153–166`; genlayer-py `v0.20-dev` `38dc2be` same file `:150–163`; genlayer-studio `v0.123.6` `41c7366` `backend/database_handler/models.py:51–61`, `transactions_processor.py:68–82`, `protocol_rpc/endpoints.py:2054–2067`, `explorer/src/lib/constants.ts:6–13`; genlayer-testing-suite `aa8f27f` `glsim/state.py:19–24`.

Corrections to the brief: the published genlayer-js **1.2.0 has 14 names, not 15**; the 15th (`LEADER_REVEALING` = 14) is only in the `main` source. genlayer-py has no 0.20 release on PyPI; "0.20" here is `v0.20-dev` = `main` `38dc2be`. Studio has a sixth vocabulary the brief did not list: the numeric `statusCode` that `gen_getTransactionStatus({txId})` returns.

## What studionet actually returns (live, 5 Dec 2026)

Chain 61999, finality window 30 s (`sim_getFinalityWindowTime`). Sender `0x35aB2D5aAbeA0cc5207E2CE0423a60a8df349698` (a test key). Contract [`contracts/status_lab.py`](contracts/status_lab.py) (three methods copied from the kit's FeeLab) deployed twice: A `0xc04a9808F35014448a3a2Ac9FECD11C57d7B1D50` (D1 `0x0a12e4cf…652b`), B `0xc58787B5f64c8Df05E5033e09c6c6e954E9Fb208` (D2 `0xfc3eb84e…c2e9`).

| tx | call | statuses observed (name, `statusCode`) | hash |
|:--|:--|:--|:--|
| T1 | A.`agree()` (control) | PENDING 1 → ACCEPTED 5 → FINALIZED 7 | `0x97e453205b5efd8cb72795c2bab9ec9c89a7e25f0efebf5f50e32de9f34a99fa` |
| T2 | A.`vote(0)` | PENDING 1 → UNDETERMINED 6 → FINALIZED 7 | `0x485c131e006f0eb552392d149771ae2d9961db74dc866b656de1298b268f6d19` |
| T3 | A.`stall("leader")` | PENDING 1 → PROPOSING 2 → LEADER_TIMEOUT **12** → FINALIZED 7 | `0x63486e4cb6140cdbf0a155475b5990bd0993fd7409c882477c9749731080137f` |
| T4 | A.`agree()`, cancelled while queued (`sim_cancelTransaction`, sender signature) | PENDING 1 → CANCELED 8 | `0xf1594c24962b3aca9ab97abddb7743f2d5e1f2cae11ca552f9a58e6c70e80fc5` |
| T5 | B.`stall("validators")` | PROPOSING 2 → COMMITTING 3 → VALIDATORS_TIMEOUT **11** → FINALIZED 7 | `0x90ee23abe60d1f9222456782f5e0dcd824d5b96442175657c7322d1f23a2cf45` |
| T6 | B.`agree()`, appeal attempted | ACCEPTED 5 → FINALIZED 7; appeal missed the window (`CanNotAppeal`, reverted EVM tx `0xc8c8c4eb…696a`) | `0xa108136ad85ce2bf5858f4827078bc6e944c104cf2e85ff1bd0d93c8e67f1625` |
| T7 | B.`agree()`, appealed 0.8 s after the decision | PENDING 1 → PROPOSING 2 → ACCEPTED 5 (`appealed: true`, appeal running) → FINALIZED 7; history `Accepted`, `Validator Appeal Failed` | `0x606a6433e0765270e9f4f1121937cc0b0305121bc5db537aaf0538dc1e3a3195` |

- **Names, not numbers, in the transaction record.** All 28 recorded `eth_getTransactionByHash` answers carry `status` as a Studio name; none is a number. `gen_getTransactionStatus` answers a name (positional form) or `{status, statusCode}` (object form); every `statusCode` equals Studio's `TRANSACTION_STATUS_CODES` entry. `gen_getTransactionLifecycle` answers protocol names (`"LeaderTimeout"`) with the same codes.
- **The numbers studionet does hand out use the new table**, in which 11 = validators timeout and 12 = leader timeout. These are the numbers genlayer-js 1.2.0 reads differently.
- **Statuses not reached:** REVEALING was not caught by polling; ACTIVATED, APPEAL_REVEALING, APPEAL_COMMITTING and LEADER_REVEALING never appear because Studio's database enum has no such states (ACTIVATED exists in the enum but was not seen). During T7's appeal the status stayed `ACCEPTED`.
- Budget: 11 transactions (cap 12), 417 JSON-RPC requests (cap 450), every one logged in [`data/live/rpc_log.jsonl`](data/live/rpc_log.jsonl).

## Results against the pre-registration

| id | prediction | result |
|:--|:--|:--|
| O1 | 1.2.0 differs from the protocol table at 11–13 (`main`: 11–14) | **holds** (and 1.2.0 has 14 names, not 15) |
| O2 | 1.2.0 `isDecidedState`: "11" false, "13" true | **holds**; no other ordinal 0–13 differs |
| O3 | 2.2.0, py 0.19.2, py 0.20 agree on 0–13; none maps 14–20 | **holds** |
| O4 | lifecycle projection total; JS2 and PY agree on 14/14 | **holds**. Not predicted: JS2's `transactionLifecycleFromStoredStatus` throws on the protocol-cased names (`"LeaderTimeout"`) that JS2's own `advanced.getTransactionLifecycle` returns; PY accepts both spellings (14 names) |
| O5 | GLSim `FAILED`: JS2 throws, PY raises, JS1 `NaN` | **holds** offline and against a running GLSim (G1, G2) |
| O6 | result 3 → JS2 `validators-timeout`, PY none | **holds**; Studio source writes 3 for both timeouts |
| O7 | `ACTIVATED`: Studio code 2 vs SDKs `PENDING` 1 | **holds** (reported as an open question, not a mislabel) |
| L1 | studionet returns names; codes follow `TRANSACTION_STATUS_CODES` | **holds** (28/28 records; 24 positional reads, 2 a second later had moved on one status) |
| L2 | no other mislabel of stored status or lifecycle state on live records | **holds** (all four SDKs, 28 records, live and replay) |
| L3 | JS2 finalized leader timeout → `validators-timeout`; PY omits | **holds** live and on replay. PY also omits the outcome for the finalized validators timeout (T5), where JS2 is right by coincidence |
| L4 | 1.2.0's table on live codes: 11 → `READY_TO_FINALIZE`, 12 → `VALIDATORS_TIMEOUT`; `isDecidedState("11")` false | **holds** (3 class-B mislabels); 2.2.0 and PY tables label every live code correctly |
| L5 | explorer stops polling at a status that later changes | **holds** for 6/6 transactions that passed a decided status; T2, T3, T5 move from Failed to Completed |
| NC1–NC5 | controls | **all caught** (11/11 ordinals agree; planted swap = exactly 2 ordinals; T1 read cleanly by all four SDKs; replay = live at 32/32 read points; a flipped byte and a flipped label are both detected) |

**Hypothesis** ("at least one widely used client mislabels a real studionet or Clarke status"): **supported** on studionet: 1 class-A mislabel (genlayer-js 2.2.0, its own read path) and 3 class-B mislabels (genlayer-js 1.2.0's exported table and decided rule on numbers studionet returned). Full tables: [`data/results.md`](data/results.md).

Other observations, not counted:

- The same live record gets `status` 13 from genlayer-js 1.2.0 and 12 from 2.2.0 (leader timeout), and 12 vs 11 (validators timeout). An app that stores the numeric `status` changes meaning when it upgrades.
- A cancelled transaction (T4) is reported with `result` 5 / `NO_MAJORITY`, although it never ran (Studio computes the result from an empty vote list, `backend/consensus/utils.py` `determine_consensus_from_votes`).
- genlayer-js 2.2.0's `isDecidedState` only accepts numeric strings; given a name it returns `false`.

## Failing tests, one per mislabel

| test | what it asserts | today |
|:--|:--|:--|
| [`tests/mislabels/test_M1_js2_finalized_leader_timeout.mjs`](tests/mislabels/test_M1_js2_finalized_leader_timeout.mjs) | replaying T3's real finalized record, genlayer-js 2.2.0 must not say `validators-timeout` | fails |
| [`tests/mislabels/test_M2_js1_table_on_live_codes.mjs`](tests/mislabels/test_M2_js1_table_on_live_codes.mjs) | 1.2.0: code 11 = `VALIDATORS_TIMEOUT`, 12 = `LEADER_TIMEOUT`, 11 decided, 13 not decided | 4 fail (all pass against 2.2.0, the control) |
| [`tests/mislabels/test_M4_M5_vocabularies.py`](tests/mislabels/test_M4_M5_vocabularies.py) | GLSim uses only protocol names; no explorer "terminal" status changes later on studionet | 2 fail |

Runs are recorded in [`data/tests_run.txt`](data/tests_run.txt).

## The shared-enum proposal

[`proposal/status_enum.json`](proposal/status_enum.json) (validated by [`proposal/genlayer_status.schema.json`](proposal/genlayer_status.schema.json)) lists the 14 protocol statuses: code, protocol name, SCREAMING_SNAKE name, lifecycle state with phase or outcome, and `may_change` (false only for `FINALIZED` and `CANCELED`). It also records `ACTIVATED` as a Studio alias (code 2, following Studio's own table, flagged as an open question), `READY_TO_FINALIZE` as retired, `FAILED` as non-protocol, genlayer-js 1.2.0's table as a named legacy decoder, and which result codes may be turned into a finalized outcome (3 may not). [`proposal/gen_constants.py`](proposal/gen_constants.py) (standard library) generates [`generated/genlayer_status.py`](proposal/generated/genlayer_status.py) and [`generated/genlayer_status.ts`](proposal/generated/genlayer_status.ts) (`as const` objects, no TS enums, so it also runs under Node's type stripping). Tests: `python3 -I -m unittest discover -s proposal/tests` (6 pass) and `node --test proposal/tests/*.mjs` (3 pass); they check the generated files against the JSON and against every protocol table in the crosswalk, and that a planted swap is rejected.

## How GenLayer could adopt it

1. **One file, owned by the consensus repo.** Generate `status_enum.json` from the contracts' `TransactionStatus` enum in CI (it is not in the published ABI, so the ABI alone cannot do it). Publish it with the contracts and the networks book.
2. **SDKs import the generated constants** instead of hand-written tables. genlayer-js and genlayer-py then cannot drift from each other or from the chain; a CI job that runs `gen_constants.py --check` against the published file catches it if they do.
3. **genlayer-js 2.x:** stop deriving a finalized outcome from result 3 (use the decision record, or leave the outcome empty as genlayer-py does), and let `transactionLifecycleFromStoredStatus` accept the protocol names its own lifecycle API returns.
4. **genlayer-js 1.x users** (the project boilerplate pins `^1.1.8`, which resolves to 1.2.0): move to 2.x before reading Clarke. Until then, decode 1.x-era numbers only with the named legacy decoder.
5. **Studio explorer:** keep polling until `FINALIZED` or `CANCELED` (that is, `may_change`), show "appeal in progress" when `appealed` is true, and label tabs by outcome rather than by the last status.
6. **Studio:** decide what `ACTIVATED` is (its own code says Proposing, both SDKs say Pending), and consider not reporting a consensus result for a transaction that was cancelled before it ran.
7. **GLSim:** report a failed call or deploy as `FINALIZED` with an error execution result (or `UNDETERMINED`), not `FAILED`.

## Deviations from the pre-registration

- **D1 (before the live run, amendment 1, `95bc4dc`).** Request cap 400 → 450; polling with the object form of `gen_getTransactionStatus`; live SDK reads at 8 points instead of at every decided and final status. Every record was still read by all four SDKs offline.
- **D2 (during the live run, harness).** The runner was restarted three times; no transaction was re-sent and every hash was kept. (a) A name clash killed the polling thread at the first start, so D1 and D2 were first seen already `FINALIZED`. (b) The fee options for one appeal round need two rotation entries; the runner stopped after T4 was cancelled and resumed about 100 s later, so T1–T3's early statuses were not all seen. (c) Polling of long-decided transactions was slowed to stay within the cap: T1 and T2 waited about 8 minutes for finalization behind T3's stall on the same contract.
- **D3 (appeal arm).** T6's appeal missed the 30 s window because the polling loop was busy with live SDK reads; the appeal transaction reverted (`CanNotAppeal`) and is counted. It was retried as T7 with [`scripts/appeal_retry.py`](scripts/appeal_retry.py) and admitted. 11 of 12 transactions were used.
- **D4 (analysis).** A snapshot's reads are sequential, about a second apart. Two positional reads and two lifecycle reads had moved on by one status; L1 accepts a later status, and lists them.
- **D5 (ground truth).** D1 and D2 were never seen in a decided status, so their finalized outcome comes from the last consensus round in the record (`Accepted`).
- **D6 (GLSim arm).** In this sandbox GLSim could not load the deploy (`Failed to load contract: unexpected end of memory`), and that deploy is the `FAILED` transaction the SDKs read. The successful-call control and the raising call did not run.

## Limitations

- **Studionet is Studio, not Clarke.** Studio sends names, so genlayer-js 1.2.0's numbering bites studionet users only if they decode `statusCode` or lifecycle codes themselves. Whether Clarke nodes expose the same numbers, and how many Clarke transactions sit at 11–13, is what the Clarke arm ([`clarke/`](clarke/), **untested here**; the Clarke RPC is not reachable from the build machine) would show.
- **The protocol table is inferred, not read from the contracts.** Studio's lifecycle endpoint, genlayer-js 2.2.0 and genlayer-py agree on it; the consensus contracts' enum is not in the published ABI.
- **One run, nine transactions that reached a decision.** Statuses were polled every 2–20 s, so very short states (REVEALING) were not caught. ACTIVATED and the APPEAL_* statuses were not observed.
- **The explorer was not run.** Its stop rule and tabs were applied to the observed status sequences exactly as written in its source; no browser session was recorded.
- **"Mislabel" for class B depends on use.** genlayer-js 1.2.0's own studionet path never decodes numbers; class B is about its exported table and `isDecidedState` applied to numbers studionet returned.
- **Pinned sources are a snapshot** (5 Dec 2026). Newer releases may already differ.

## Reproduce

Offline (no network, standard library only):

```bash
cd research/tx-status-readings
python3 -I verify.py                 # 39/39: pins, crosswalk, offline verdicts, live verdicts, controls, proposal, manifest
python3 -I scripts/extract.py        # rewrites data/crosswalk.json and .md (identical)
python3 -I proposal/gen_constants.py --check
python3 -I -m unittest discover -s proposal/tests
```

With the SDKs installed (`npm i genlayer-js@1.2.0` and `@2.2.0` in two folders; genlayer-py 0.19.2 in a venv; a genlayer-py checkout at `38dc2be`):

```bash
node scripts/offline_js.mjs <js1 dir> js1.2.0 data/offline/js1.2.0.json
node scripts/offline_js.mjs <js2 dir> js2.2.0 data/offline/js2.2.0.json
venv/bin/python -I scripts/offline_py.py py0.19.2 data/offline/py0.19.2.json
PYTHONPATH=<genlayer-py@38dc2be> venv/bin/python scripts/offline_py.py py0.20 data/offline/py0.20.json
venv/bin/python -I scripts/replay_all.py                 # every recorded record through all four SDKs
JS1_ROOT=<js1 dir> JS2_ROOT=<js2 dir> node --test tests/mislabels/*.mjs
bash scripts/fetch_pins.sh _pins && python3 -I verify.py --src _pins   # compare pinned/ with fresh clones
```

Live (sends transactions; needs a funded studionet test key): `scripts/live_studionet.py`, then `scripts/appeal_retry.py`. GLSim arm: `scripts/glsim_arm.py` in a venv with genlayer-testing-suite `aa8f27f` and its `sim` extras.

## Files

- `PREREG.md`: pre-registration and amendment 1. `SOURCES.json`, `pinned/`: the pinned upstream files (MIT; licences included) with hashes.
- `scripts/`: `extract.py` (crosswalk), `offline_js.mjs` / `offline_py.py` (exhaustive decoder runs), `live_studionet.py` / `appeal_retry.py` (live arm), `read_js.mjs` / `read_py.py` (SDK readers), `replay_server.py` / `replay_all.py` (offline replay), `glsim_arm.py`, `fetch_pins.sh`.
- `data/`: `crosswalk.json|md`, `offline/`, `live/` (run, events, every request, raw records, live SDK reads), `replay/`, `glsim/`, `verdicts.json`, `results.md`, `tests_run.txt`.
- `tests/mislabels/`: failing tests. `proposal/`: the shared enum. `clarke/`: the untested Clarke arm. `contracts/`: StatusLab and the GLSim probe.
- `verify.py`, `MANIFEST.sha256`.
