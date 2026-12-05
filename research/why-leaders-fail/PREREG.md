# Pre-registration: why leader executions fail on Studionet

Backlog item 37. Written and committed **before any sampled transaction was read**. Reads made before this commit:
`eth_chainId` (to record the rate-limit headers), `/api/explorer/stats/counts`, one known kit transaction
(`0x2bc7896a…150b`, a direct-mode-fidelity control, to learn the record shape) and one frame-size read whose
transaction was not looked at. They are the first four lines of `data/requests.jsonl`.

Pinned sources: genlayer-studio `v0.123.6` (`41c7366`), genvm `abb71bf` (`runners/genlayer-py-std/src`),
genlayer-docs `264e880`. Line numbers below refer to those commits.

## 1. Question and unit

`research/studio-validators` found that 26% of consensus rounds (1,380 of 5,345) on Studio had the leader's execution
end in `ERROR`, and left the cause open (its recommendation 6). This study asks what those errors are, and how many a
builder could have prevented.

- **Unit:** one transaction. Its **leader receipt** is the receipt with `mode == "leader"` in
  `consensus_data.leader_receipt` (the deciding round). A leader error is `execution_result == "ERROR"` there.
- Secondary unit (descriptive only): the leader receipt of every round in `consensus_history.consensus_results`.
- Transactions with no leader receipt (never executed, for example still pending or cancelled before execution) are
  counted and reported as `NOT_EXECUTED`, and excluded from the error-rate denominator.

## 2. Sampling frame and draw

- **Frame:** every Studionet transaction with `created_at` in **[2026-11-21T00:00:00Z, 2026-12-04T23:59:59.999999Z]**
  (two full UTC weeks inside the current validator set, which was installed on 2026-11-17), in the order Studio's own
  explorer API returns them: `GET https://studio.genlayer.com/api/explorer/transactions?page=i&limit=1&from_date=…&to_date=…`,
  ordered by `created_at` descending (`backend/protocol_rpc/explorer/queries.py:394-407`). Frame unit *i* is page *i*.
  The window is closed, so the frame does not move while new transactions arrive.
- **Frame size:** N = 47,638 at the pre-registration probe. N is read once more immediately before sampling
  (`data/frame.json`); that value is the one used. Every sampled read also records the frame total it saw, so drift
  would be visible.
- **Draw:** `random.Random(SEED).sample(range(1, N+1), 650)`, SEED = SHA-256 of
  `why-leaders-fail/item-37/2026-12-05` mod 2^63 = `6116557347331857591`. Simple random sampling without replacement;
  this replaces the backlog's "stratified" wording, because a self-weighting sample gives unbiased shares directly.
  Shares by transaction type are reported post hoc.
- **Why the explorer route:** Studio's RPC has no listing method, and its "blocks" are Unix seconds
  (`endpoints.py:3537-3540`, `transactions_processor.py:2082-2090`), so a block-based draw would mostly hit empty
  seconds. The explorer route is served by the same Studio backend from the same database (`explorer/router.py:35-48`)
  and returns the full `consensus_data` and `consensus_history`.
- **Stored per transaction** (`scripts/sample.py`, `reduce_tx`): hash, time, type, status, sender, recipient,
  leader-only flag, rotation count, the first 160 characters and SHA-256 of deploy code, and for the leader receipt:
  `execution_result`, the result bytes (base64; Studio stores `bytes([ResultCode]) + message`,
  `backend/node/genvm/base.py:131-135`), `genvm_result.error_code`, `raw_error`, `error_description`, the last 6,000
  characters of `stderr` (and its full length), the first 512 characters of calldata, model and node. **Classifiers
  read only these fields.**

## 3. Classification rules (frozen)

The primary classifier is `classify/primary.py`; the second, automatic classifier is `classify/secondary.py`. Their
SHA-256 are in `prereg.sha256`. Rules apply in this order; the first match decides.

| # | Condition (leader receipt) | Fine class | Source |
|--:|:--|:--|:--|
| R1 | no leader receipt | NOT_EXECUTED | — |
| R2 | `execution_result == SUCCESS` | NO_ERROR | `node/base.py:1208-1212` |
| R3 | `error_code` is one of the 33 `FeeValidationError` classes or `ExecutionBudgetExceeded`, or `raw_error.ctx.source == "studio_fee_accounting"` | FEE_REFUSED | `node/base.py:1164-1172`, `protocol_rpc/fees.py:146-290, 6337-6339` |
| R4 | result kind 1 (USER_ERROR) and message starts `vm error: ` | as R5 on the rest of the message, marked "in nondet block" | genvm `genlayer/vm/__init__.py:130-148` |
| R4b | result kind 1, any other message | DELIBERATE_REVERT | `host_fns.py:24`; genvm `_genlayer_bootloader.py:64-69` |
| R5 | result kind 2 (VM_ERROR): `exit_code N` | the last traceback's exception, rules E1-E14 below; no traceback → UNCLASSIFIABLE | `public_abi.py:364-367` |
| R5a | `timeout` | TIMEOUT | `public_abi.py:380-381`; `genvm/base.py:930-951` |
| R5b | `forbidden` | NONDET_RULE | `public_abi.py:388-389` |
| R5c | `invalid_contract …` | INVALID_PACKAGE | `public_abi.py:319-353` |
| R5d | `malformed_entry` | CALLDATA_UNDECODABLE | `public_abi.py:384-385` |
| R5e | `out_of message_fee …`, `fee …` | FEE_REFUSED | `public_abi.py:191-301` |
| R5f | other `out_of …`, `OOM`, `wasm_trap out_of_fuel` | RESOURCE_LIMIT | `public_abi.py:136-251` |
| R5g | other `wasm_trap …` | VM_TRAP | `public_abi.py:86-149` |
| R5h | `leader_fault …` | INTERNAL | `public_abi.py:50-82` |
| R5i | `evm reverted` | EVM_REVERT | `public_abi.py:313-315` |
| R5j | otherwise, a Studio code in `error_code` | by the Studio-code table (section 4) | `error_codes.py:69-87` |
| R6 | result kind 3 or 4 | INTERNAL | `host_fns.py:26-27` |
| R7 | anything else | UNCLASSIFIABLE (never guessed) | — |

**Exception rules (R5, exit_code):** the exception line is the first unindented line after the last
`Traceback (most recent call last):` that is not an `Exception ignored in` block; lines after it are notes.

| # | Exception line / notes | Fine class | Source of the message |
|--:|:--|:--|:--|
| E1 | `NondetException` with `WEBPAGE_LOAD_FAILED` / `TLD_FORBIDDEN` / `EMPTY_PROMPT` / `NO_PROVIDER_FOR_PROMPT` or `STATUS_NOT_OK` | WEB_FETCH_FAILED / WEB_TLD_FORBIDDEN / EMPTY_PROMPT / LLM_PROVIDER_FAILED (else UNCLASSIFIABLE) | genvm `genlayer/nondet/__init__.py:29-50`; Studio `error_codes.py:91-97` |
| E2 | `SystemError: 6: forbidden` | NONDET_RULE | GenVM host refusal |
| E2b | other `SystemError` | HOST_REFUSED | |
| E3 | `JSONDecodeError` | MODEL_OUTPUT_PARSE | |
| E4 | `SyntaxError`, `IndentationError`, `TabError` | CONTRACT_SYNTAX | |
| E5 | `DecodingError`, or `invalid calldata …` | CALLDATA_UNDECODABLE | genvm `calldata/__init__.py:214-300`, `_genlayer_bootloader.py:155-158` |
| E6 | `call to private method`, `called non-payable method`, `method is abstract`, `calls to methods that start with __`, `unknown special method` | CALL_NOT_ALLOWED | `_genlayer_bootloader.py:88-138` |
| E7 | `__init__ must be private`, `improper contract`, `no contract defined`, `only one contract is allowed`, `__init__ is absent/not a function`, `public method names should not start with` | CONTRACT_SHAPE | `_genlayer_bootloader.py:98-103,152`; `_internal/get_schema.py:177-201` |
| E8 | `TypeError` matching Python's argument-count/keyword messages | CALL_ARGS_MISMATCH | CPython |
| E9 | `Prompt cannot be empty` | EMPTY_PROMPT | `genlayer/nondet/__init__.py:117` |
| E10 | a note `key 'Return'` (the return value could not be encoded) | RETURN_NOT_ENCODABLE | `calldata/__init__.py:159,208` |
| E11 | a note `during processing type …` / `during generating field …` | STORAGE_TYPE | genvm storage generator |
| E12 | `ModuleNotFoundError`, `ImportError`, `FileNotFoundError`, `PermissionError`, `OSError`, `BlockingIOError`, `ConnectionError`, `NotImplementedError`, or `RuntimeError: can't start new thread` | UNSUPPORTED_ENV | sandbox |
| E13 | any other exception | UNCAUGHT_EXCEPTION (exception type kept as detail) | |

**Groups** (`GROUPS` in `primary.py`): INTENDED (DELIBERATE_REVERT); CALLER (CALL_ARGS_MISMATCH, CALL_NOT_ALLOWED,
CALLDATA_UNDECODABLE); CONTRACT (CONTRACT_SHAPE, CONTRACT_SYNTAX, INVALID_PACKAGE, STORAGE_TYPE, RETURN_NOT_ENCODABLE,
NONDET_RULE, UNSUPPORTED_ENV, MODEL_OUTPUT_PARSE, EMPTY_PROMPT, WEB_TLD_FORBIDDEN, HOST_REFUSED, EVM_REVERT,
RESOURCE_LIMIT, VM_TRAP, UNCAUGHT_EXCEPTION); SENDER_FEES (FEE_REFUSED); EXTERNAL (WEB_FETCH_FAILED,
LLM_PROVIDER_FAILED, INTERNAL); TIMEOUT; UNCLASSIFIABLE.
**Builder-preventable** = CALLER + CONTRACT + SENDER_FEES. **Infrastructure** = EXTERNAL + TIMEOUT. INTENDED (a
contract deliberately refusing its input) is reported on its own, in neither.

Conservative choices, fixed now: a failed web fetch or model call that surfaces as an uncaught `NondetException` is
counted as EXTERNAL, although a contract could catch it; every TIMEOUT counts as infrastructure, although a contract
can cause one; MODEL_OUTPUT_PARSE (a model answer the contract could not parse) counts as CONTRACT, because the
contract chose not to validate it.

**Development set, disclosed.** The rules were written against 75 kit receipts whose failure was designed (section 6,
NC2). Two rules were changed after a first pass on that set and before any sample read (E10 now keys on the
`key 'Return'` note, not the message; E11 no longer matches on a storage file path, which had caught a value-overflow).
NC2 therefore checks the rules, it does not validate them; the 650-transaction sample is the test.

## 4. Studio's 11 `GenVMErrorCode` values (`backend/node/genvm/error_codes.py:69-87`)

Where each value can be produced in `v0.123.6`, and how this study maps it when nothing more specific is known:

| Code | Produced at | Mapped to |
|:--|:--|:--|
| LLM_RATE_LIMITED | `error_codes.py:302,311` (HTTP 429/503/529 in a Lua error's ctx), `:334` (the strings `rate limit` or `429` anywhere in message + stderr), `:371` (timeout path) | LLM_PROVIDER_FAILED |
| LLM_NO_PROVIDER | `:92`, `:346`, `:368,379`; `consensus/base.py:3181,3623` (all leader replacements exhausted) | LLM_PROVIDER_FAILED |
| LLM_PROVIDER_ERROR | `:94,250,320,374,380` | LLM_PROVIDER_FAILED |
| LLM_INVALID_API_KEY | `:337` (the strings `invalid api key` or `authentication`) | LLM_PROVIDER_FAILED |
| LLM_INVALID_PROMPT | `:93` (Lua cause `EMPTY_PROMPT`) | EMPTY_PROMPT |
| LLM_TIMEOUT | `:342` (`timeout` plus `llm`/`provider`/`openai` in message + stderr) | LLM_PROVIDER_FAILED |
| WEB_REQUEST_FAILED | `:95,253` | WEB_FETCH_FAILED |
| WEB_TLD_FORBIDDEN | `:96` | WEB_TLD_FORBIDDEN |
| GENVM_TIMEOUT | `:343` (`timeout` anywhere in message + stderr), `:362,382` | TIMEOUT |
| CONTRACT_ERROR | **never assigned**: the only occurrence in the repository outside tests is the definition (`:86`) | UNCAUGHT_EXCEPTION |
| INTERNAL_ERROR | `:245` (any unknown Lua cause); `consensus/worker.py:1823` | INTERNAL |

The string heuristic at `:328-348` is applied to string VM errors **together with the contract's stderr**
(`genvm/base.py:584`), so an ordinary contract exception whose traceback contains `429`, `timeout` or `authentication`
anywhere is labelled with an LLM or timeout code. This study therefore does not take Studio's code at face value for
`exit_code` results, and reports the cross-table of Studio code against its own class.

## 5. Hypotheses and expected shares (written before sampling)

| # | Statement | Decision rule |
|:--|:--|:--|
| H1 | Most leader errors are builder-preventable | Wilson 95% lower bound of the builder-preventable share > 0.50: supported; upper bound < 0.50: rejected; else inconclusive |
| H1s | The backlog's strong form: builder-preventable + INTENDED ≥ 80% | point estimate ≥ 0.80 **and** lower bound ≥ 0.70 |
| H2 | A few classes cover most errors | the smallest set of fine classes covering ≥ 80% of leader errors has ≤ 4 members |
| H3 | Studio's own code says little about contract failures | `error_code` is null on ≥ 90% of leader-error receipts, and `CONTRACT_ERROR` occurs 0 times |
| H4 | The error rate is in the range `studio-validators` reported | leader-error share of executed transactions in [0.15, 0.40] |
| H5 | No single sender defines the answer | H1's verdict is the same when each sender's errors are weighted equally (sender-weighted share) |

Expected shares of leader errors (point guesses, for the record): DELIBERATE_REVERT 35%, UNCAUGHT_EXCEPTION 20%,
MODEL_OUTPUT_PARSE 8%, NONDET_RULE 5%, CALL_ARGS_MISMATCH + CALL_NOT_ALLOWED + CALLDATA_UNDECODABLE 8%,
STORAGE_TYPE 3%, other CONTRACT classes 9%, EXTERNAL 5%, TIMEOUT 3%, FEE_REFUSED 2%, UNCLASSIFIABLE 2%.
Expected error rate: 26%.

## 6. Statistics, agreement and controls

- **Intervals:** Wilson 95% for every share. Shares are reported per transaction (the headline) and sender-weighted
  (each sender with at least one leader error contributes total weight 1, split over its errors), and the kit's own
  test senders are flagged so their effect can be shown (sensitivity, not exclusion).
- **Second classifier and agreement:** `secondary.py` labels every sampled leader error independently. Cohen's κ on
  the seven groups is the acceptance statistic: the taxonomy is accepted if κ ≥ 0.70, otherwise it is reported as
  provisional. κ on the fine classes both define is reported too. No human second rater was available; this is the
  substitute and is named as such.
- **NC1, known successes (live):** the first 20 distinct `SUCCESS` transactions in
  `research/direct-mode-fidelity/data/studionet.jsonl`, re-read from the explorer, must all classify as NO_ERROR under
  both classifiers (20/20).
- **NC2, known causes (offline):** the 75 designed failures and 374 successes in the direct-mode-fidelity and
  genvm-lint-ground-truth Studionet receipts (`scripts/anchors.py`, inputs pinned by SHA-256) must classify as
  designed: ≥ 95% of failures and 100% of successes (development set, see section 3).
- **NC3, reproducers (live):** after the taxonomy is computed, one reproducer method per fine class with a share of at
  least 3% that can be triggered deterministically (at most 8 classes), each with a fixed twin. Each reproducer must
  produce its class under the primary classifier and its twin must be NO_ERROR. Budget: at most 25 transactions.
- **NC4, synthetic (offline):** an `exit_code 1` receipt with empty stderr must be UNCLASSIFIABLE; a record without a
  leader receipt must be NOT_EXECUTED; a USER_ERROR whose message is `vm error: exit_code 1` with a JSONDecodeError
  traceback must be MODEL_OUTPUT_PARSE.

## 7. Budget and conduct

- Reads: at most 1,000 in total, counted in `data/requests.jsonl` (explorer GETs and RPC reads alike), at least 4 s
  apart, with back-off on HTTP 429/5xx and JSON-RPC `-32029` honouring `Retry-After`. The explorer routes carry no
  `X-RateLimit-*` headers (they are outside Studio's RPC limiter, `rate_limit_middleware.py:80`), but are paced the
  same way because the network is shared.
- Writes: at most 25 transactions, from a new test key role `wlf-repro`, one fee estimate reused.
- Any finding that is a security weakness goes to a private report, not to this folder.

## 8. Deviations

Any change after this commit is listed in the README under "Deviations", with its reason and whether it came before
or after the data it affects.
