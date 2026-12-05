# Pre-registration: Solidity to GenLayer, 30 patterns side by side

Written and committed before any pattern test ran, on Direct Mode, on studionet or in forge.
Before this commit the only things executed were: `py_compile` on the contract files, `solc`
and `forge build` on the Solidity files (syntax only), and a one-method smoke contract
(not part of the suite) to check that genlayer-test 0.29.2 loads the pinned runner.

## What is being tested

The guide maps 30 Solidity idioms to GenLayer Intelligent Contracts. For each pattern it shows a
Solidity snippet, the GenLayer Python equivalent, and what surprises a Solidity developer. Every
"surprise" is a claim, and every claim is decided by executed tests, never by assertion.

The 30 claims, with the exact checks that decide each one, are frozen in `prereg.json`
(written by `tests/claims.py`; sha256 in `prereg.sha256`). One line each:

| # | Pattern | Predicted surprise |
|---|---|---|
| 01 | State variables | `int` field refused; zero defaults; no auto getter (outside call to a field refused) |
| 02 | Mapping read | missing key raises `KeyError`, not 0 |
| 03 | Mapping delete / length / iteration | iterable, in key order; `del` of a missing key raises |
| 04 | Nested mapping | `m[a][b] = v` fails until the inner map exists |
| 05 | Dynamic arrays | negative indexes work; `pop()` returns nothing, raises when empty |
| 06 | Structs | stored dataclass read = storage reference; append copies; `replace` copies |
| 07 | Returning several values | a tuple arrives as a list |
| 08 | Constants and immutables | assigning an undeclared attribute is silently lost after the transaction |
| 09 | Constructor | `__init__` cannot be called after deployment |
| 10 | Events | emit succeeds, nothing in the receipt; indexed fields bind in A-Z order |
| 11 | `msg.sender` | an `Address`, never equal to a hex string |
| 12 | `tx.origin` | through a message: sender = calling contract, origin = signer |
| 13 | Modifiers | a decorator without `functools.wraps` makes the method private |
| 14 | `require` / `revert` messages | `UserError` text is the result; `assert` gives `exit_code 1` |
| 15 | Revert | every write discarded (Direct Mode keeps them) |
| 16 | `try` / `catch` | catching keeps the writes made before the raise |
| 17 | `view` vs write | a writing view runs, returns the new value, saves nothing |
| 18 | `internal` / `private` | undecorated methods refused from outside |
| 19 | `payable` / `msg.value` | value to a non-payable method refused |
| 20 | Sending native tokens | `emit_transfer` is queued; balance drops after finalization |
| 21 | Integer overflow | unchecked in memory, checked on store, arguments unchecked |
| 22 | Integer division | `//` and `%` floor; `/` gives an unreturnable float |
| 23 | `keccak256` | `Keccak256` matches; `hashlib.sha3_256` does not |
| 24 | `block.timestamp` / `block.number` | transaction datetime; no block number |
| 25 | Randomness | `random` repeats; seed it from transaction data |
| 26 | Cross-contract view | synchronous, returns a value |
| 27 | Cross-contract write | `emit()` is queued; callee failure does not revert the caller |
| 28 | Upgrades | in place, same address and storage; outsider refused |
| 29 | Oracles and web data | fetched by the contract, re-fetched by every validator |
| 30 | LLM calls | validators run their own model and must agree |

## Where each check runs

* **Direct Mode** (genlayer-test 0.29.2, runner `py-genlayer:1jb45aa8…`, the runner studionet
  accepts): only where it runs the same std code as GenVM, following
  `kit/research/direct-mode-fidelity` (storage types, arithmetic and overflow on store, hashing,
  `UserError` text, argument decoding, `datetime.now()` under `warp`). Tests named `test_dm_*`
  record what Direct Mode shows for a pattern whose real behaviour needs GenVM; the guide then
  gives the studionet result beside it.
* **Studionet**: everything else, via `tests/run_studionet.py`: 9 deployments and 16 write
  transactions (**25 transactions**, the whole budget), plus free reads. Accounts are the roles
  `s2g-runner` and `s2g-outsider` in `~/.config/glkit/keys.json` (created under the file lock;
  never printed). Requests are spaced 1.2 s apart because the 500-per-hour quota is shared, and
  every request is logged to `data/requests.log`. A logged transaction is never re-sent.
* **Solidity**: every `solidity/*.sol` must compile with solc 0.8.28; `forge test` executes the
  Solidity behaviour each pattern contrasts with (`solidity/test/Expectations.t.sol`).

## Negative controls

1. `test_ctl_p02_missing_key_read_as_zero`: a TreeMap read written as if a missing key returned
   0. Must fail (strict xfail).
2. `test_ctl_p03_delete_missing_is_noop`: Solidity's no-op `delete` of a missing key. Must fail.
3. `test_ctl_p22_floor_division_as_solidity`: `-7 // 2 == -3`. Must fail.
4. `test_ctl_p23_sha3_as_keccak`: `hashlib.sha3_256` as keccak256. Must fail.
5. `solidity/negative/ViewWrites.sol`: a Solidity view that writes. Must not compile.
6. On studionet, `register` called with value is a refusal control for pattern 19, and the
   outsider's upgrade a refusal control for pattern 28.

## Judging

`tests/judge.py` evaluates every check in `prereg.json` and writes `results/claims.json`;
`verify.py` re-implements the same rules separately. A claim enters the guide as stated only if
all its criteria hold. Otherwise the guide states what was observed and the claim is marked
"prediction failed". Secondary checks are judged and reported but do not gate a claim.

**H1:** at least 5 of the 30 claims are confirmed, contradict a Solidity developer's expectation,
and are not stated in genlayer-docs `a171ba9`. Docs check: for each claim, search
`pages/` for the frozen `docs_terms`, read each hit, and record whether it states the behaviour
(with file:line) in `data/docs_check.json`.

## Citations

Every statement about GenLayer behaviour in the guide cites a file and line in genvm
`387e1a66` (tag v0.2.16, whose std files are byte-identical to the runner studionet loads),
genlayer-docs `a171ba9`, genlayer-studio `41c7366` (v0.123.6) or genlayer-testing-suite, or is
shown by a run. `data/citations.json` stores each cited line's text so it can be re-checked.
