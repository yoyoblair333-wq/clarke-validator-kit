# The GenLayer SDKs as a typed API: what your editor and type checker actually see

**In plain English:** most builders meet genlayer-py and genlayer-js through autocomplete and a type checker, so I measured both SDKs as a type checker sees them.

- **genlayer-py 0.19.2**, the latest stable release on PyPI, scores **0%** to type checkers because its wheel has no `py.typed` file. With it, `mypy --strict` checks nothing in it: 66% of the expressions in a normal 40-line client are typed `Any`, and **0 of 12** planted bugs are caught.
- **0.20.0rc1** and `main` ship `py.typed`. They score **83.4%**, catch **10 of 12** planted bugs, and leave nothing typed `Any`.
- **A ready 20-line annotation patch takes `main` to 99.7%,** with every unit test unchanged. A second patch makes the 0.19.x and gltest wheels typed.
- **Adding `py.typed` alone to 0.19.2 would add 8 new strict errors to correct client code.** The patch fixes that too.
- **genlayer-js** catches 11 of 12 planted bugs. But:
  - its own `deployContract` → `waitForTransactionReceipt` chain does not compile under `strict`;
  - its published `.d.ts` has two broken references;
  - `attw` finds 5 CommonJS/node10 resolution problems, which a 12-line `package.json` patch takes to 0.
- **Python ↔ JS parity:** 64 client operations exist in only one SDK. Most are vesting reads that only genlayer-js has on its client.
- **Error messages:** none of 36 messages links to documentation. Python 0.19.2 raises a bare builtin exception (`AttributeError`, `KeyError`, …) in 6 of 12 common failures.

Independently verified:
- The subjects, tool versions, client corpora, error scenarios, rubric and hypotheses were committed before any measurement ([PREREG.md](PREREG.md), commit `fc28cea`).
- Every raw tool output is in `data/raw/`.
- `python3 -I verify.py` re-derives every number below from those files, with the standard library only, offline: **44/44 checks pass**.
- It also re-runs the parity extraction on vendored upstream files, which are checked against their git blob ids, and re-checks all 197 cited source lines.
- The run made 0 Studionet transactions; the codegen arm made 25 read-only schema calls.

## Scorecard (package × metric)

| Package | `py.typed` in the published artifact | pyright `--verifytypes` completeness | exported symbols known / ambiguous / unknown | classes / functions without docstring | mypy `--strict` on the correct client (errors; % of expressions `Any`) | planted misuses caught (mypy / pyright*) |
|:--|:-:|--:|:--|:--|:--|:--|
| genlayer-py **0.19.2** (PyPI latest) | **no** | **0%** (latent 76.81%) | n/a (refused) | n/a | 5 `import-untyped`; **65.8%** | **0/12** / 11/12 |
| genlayer-py **0.20.0rc1** | yes | **83.43%** | 967 / 25 / 167 | 58 / 135 | 0; 0.0% | 10/12 / 10/12 |
| genlayer-py `main` 38dc2be | yes | **83.36%** | 967 / 26 / 167 | 58 / 135 | 0; 0.0% | 10/12 / 10/12 |
| `main` **+ patch 0003** | yes | **99.66%** | 1156 / 4 / **0** | 58 / 134 | 0; 0.0% | 10/12 / 10/12 |
| 0.19.2 + `py.typed` only | (added) | 76.81% | 838 / 7 / 246 | 39 / 134 | **8 `attr-defined`**; 9.0% | 10/12 / 11/12 |
| 0.19.2 **+ patch 0001** (rebuilt wheel) | **yes** | 76.66% | 864 / 8 / 255 | 53 / 142 | **0**; 9.3% | 10/12 / 11/12 |
| genlayer-test (gltest) **0.30.2** | **no** | **0%** (latent 90.27%) | n/a | n/a | — | — |
| gltest 0.30.2 **+ patch 0002** (rebuilt wheel) | **yes** | **90.27%** | 436 / 3 / 44 | 7 / 38 | — | — |
| attrs 25.4.0 (negative control) | yes | 100% | 92 / 0 / 0 | 15 / 35 | — | — |

\* pyright column uses the stricter count: a diagnostic on the tagged line that is not a `reportUnknown*` "I don't know this type" finding (see Deviations D2). pyright still catches 11/12 on 0.19.2 because it infers types from the installed source even without `py.typed`; mypy refuses to, which is the behaviour `py.typed` exists to control.

| Package | `tsc --strict` on the correct consumer (TS 7.0.2 and 5.9.3 agree) | planted misuses caught | errors inside the published `.d.ts` (`skipLibCheck: false`) | `attw` problems | `any` in published `.d.ts` | client members whose signature has `any` |
|:--|:--|:-:|:--|:--|--:|:--|
| genlayer-js **1.2.0** (boilerplate) | 1 error (`TransactionHash` brand) | 11/12 | 2 | 5 (3 CJSResolvesToESM, 2 NoResolution) | 10 in 3,132 lines | 4 of 44 |
| genlayer-js **2.2.0** | 1 error (same) | 11/12 | 2 | 5 (same) | 10 in 6,271 lines | 2 of 139 (`writeContract`, `appealTransaction` → `Promise<any>`) |
| 2.2.0 **+ patch 0005** (repacked) | — | — | — | **0** | — | — |

## Hypotheses (pre-registered, judged as stated)

| | Stated | Result |
|:--|:--|:--|
| H1 | latest PyPI release (0.19.2) scores 0% to checkers | **Holds**: 0% (no `py.typed`; pyright refuses, mypy skips with `import-untyped`) |
| H2 | 0.20.0rc1 stays below 90% | **Holds**: 83.43% |
| H3 | ≥ 10 client operations exist in one SDK only | **Holds**: 64 after pass 2 (73 after pass 1) |
| S-a | mypy strict catches ≥ 8/12 with `py.typed` vs ≤ 2/12 on 0.19.2 | **Holds**: 10, 10 vs 0 |
| S-b | genlayer-js 2.2.0 `tsc --strict` catches ≥ 10/12 | **Holds**: 11 |

## Findings

**F1. The latest genlayer-py and gltest releases are untyped to checkers.**
- Neither wheel contains `py.typed` (`data/raw/pytyped/wheels.txt`).
- `pyright --verifytypes` refuses both. `mypy --strict` reports `import-untyped` and treats every SDK value as `Any`: 73 of 111 expressions in the client corpus.
- genlayer-py fixed this on `main` in `aa6d926` (first in `v0.20.0-rc.1`). gltest has not fixed it at `v0.30.2`, and gltest 0.30.2 pins `genlayer-py<0.20.0`.

**F2. Adding `py.typed` to 0.19.x needs explicit re-exports.**
- 0.19.2's `__init__.py` files re-export names without `__all__` or `import X as X`.
- With `py.typed` alone, `mypy --strict` reports 8 `attr-defined` errors on the correct client, and pyright reports 8 `reportPrivateImportUsage` errors (`data/raw/patched/mypy-latent-v19-client_ok.txt`).
- Patch 0001 adds `__all__` to 6 `__init__.py` files. With it the corpus has 0 errors, and the 0.19.2 unit tests give identical per-test outcomes (285 pass; 18 network smoke tests fail before and after).

**F3. `main` is at 83.4% because of two bare `dict` annotations.**
- `Chain.rpc_urls: dict` and `Chain.block_explorers: dict` (`genlayer_py/types/chain.py:16,18` at `38dc2be`) make `GenLayerChain`, and therefore `GenLayerClient` and the `self` of every action function, "partially unknown". That accounts for 131 of the 167 unknown symbols.
- Patch 0003 changes them to `dict[str, Any]` and annotates 6 more attributes (`GenLayerClient.provider`/`.w3`, `Raw.data`, `transaction_config`, `logger`, `FEE_MANAGER_CALCULATE_ROUND_FEES_ABI`) plus 2 signatures. Result: **99.66%, 0 unknown**.
- All 432 unit tests have identical outcomes before and after (420 pass; the same 12 network smoke tests fail without chain access).
- The 4 remaining ambiguous symbols are module-level loop variables (`path`, `f`) leaking from `staking/abi` and `vesting/abi`. They are left alone because renaming them removes public names.

**F4. Two planted Python misuses pass mypy on every version, for documented reasons.**
- `create_account(account_private_key=12345)` (BUG-05) type-checks because eth-account's `PrivateKeyType` accepts `int`. That is a corpus design error, not an SDK defect.
- `calldata.encode(1.5)` (BUG-06) type-checks on 0.20 because `encode[T](x: Encodable | T, *, default=...)` accepts any `T`, so that dataclasses can be encoded through the default hook. It is caught at runtime (`EncodingError: not calldata encodable 1.5: float`). Tightening it needs an overload, which is an API decision, so it is not patched.

**F5. genlayer-js: the documented deploy-then-wait chain does not compile under `strict`.**
- `deployContract` returns `` Promise<`0x${string}`> `` (`src/types/clients.ts:124`), but `waitForTransactionReceipt` takes `hash: TransactionHash`, where ``TransactionHash = `0x${string}` & {length: 66}`` (`src/types/transactions.ts:5–6`).
- A template-literal string can never prove `length: 66`, so every strict TypeScript user needs a cast. This is the same in 1.2.0 and 2.2.0, and under TS 7.0.2 and 5.9.3.

**F6. genlayer-js `.d.ts` files reference things consumers cannot resolve.**
- With `skipLibCheck: false`, `dist/index.d.ts` fails on:
  - `import … from 'viem/_types/types/authorization'`, a path that is not in viem's `exports`, emitted by the bundler for an inferred type;
  - `EthereumProvider`, which is declared only in `src/global.d.ts`, and that file is not shipped.
- Under the default `skipLibCheck: true` these types silently become `any`.

**F7. genlayer-js `exports` points `require` at an ES module.**
- The package is `"type": "module"`, and every `require` condition points at `./dist/*.js` (ESM), although the build already ships `./dist/*.cjs` and `*.d.cts`.
- `attw` reports `CJSResolvesToESM` on all 3 entry points, and `NoResolution` for `./chains` and `./types` under node10 resolution.
- Patch 0005 adds `types`/`default` conditions pointing at the shipped `.cjs`/`.d.cts` files, plus `typesVersions`. `attw` then reports **0 problems** (`data/raw/ts/attw-2.2.0+0005.json`).

**F8. Parity ([PARITY.md](PARITY.md), every row with file + line at the pinned commits).**
- Python's client has 58 operations, JS's has 139. 47 share a name.
- 9 more are the same operation under another name, for example `staking_epoch` ↔ `getCurrentEpoch` and `active_validators` ↔ `getActiveValidators`.
- 22 JS client methods exist in Python only as free functions taking the client (`genlayer_py/vesting/actions.py`, `staking/actions.py`), so they cannot be found by autocomplete on `client.`.
- **One SDK only: 64.**
  - Python: `fund_account`, `get_appeal_quote`.
  - JS: 62, of which 37 are vesting reads and writes. The rest include `cancelTransaction`, `getTransactionQueuePosition`, `finalizeTransaction`/`finalizeIdlenessTxs`/`resolveTransactions`/`finalizeDecisions`, the NFT reward reads/claims, `getQuarantinedValidators`, `transfer`, and the browser-only `connect`/`metamaskClient`.
- **Signatures of the 47 same-name pairs**, after the two systematic renames (`transaction_hash`→`hash`, `transaction_id`→`tx_id`):
  - 21 are the same;
  - 18 cannot be compared textually (JS takes a named options type);
  - 6 have Python-only parameters (`sim_config` on 4, `expected_decision_id` on `appeal_transaction`/`can_appeal`);
  - 2 differ both ways (`read_contract`: Python `sim_config`, JS `json_safe_return`; `simulate_write_contract`: JS `include_receipt`, `raw_return`).
- Transaction status names and numbers are not redone here: see `research/tx-status-readings/data/crosswalk.md`.

**F9. Error messages (12 offline scenarios; rater B totals out of 48).**

| | genlayer-py 0.19.2 | genlayer-py `main` | genlayer-js 2.2.0 |
|:--|:-:|:-:|:-:|
| Total (C+L+F+D) | 17 | **21** | 14 |
| names the cause (C) | 8/12 | 10/12 | 7/12 |
| locates it (L) | 7/12 | 8/12 | 6/12 |
| names a fix (F) | 2/12 | 3/12 | 1/12 |
| links docs (D) | 0/12 | 0/12 | 0/12 |
| bare builtin exception (`AttributeError`, `KeyError`, `TypeError`, `ValueError`) | 6/12 | 4/12 | — |

- **What `main` improved over 0.19.2:**
  - S01, a write with no account, went from `'NoneType' object has no attribute 'address'` to "No account set. Configure the client with an account or pass an account to this function."
  - S08 went from `KeyError: 'result'` to `GenLayerError: RPC response has no result`.
- **Still weak in Python:**
  - no SDK validates a contract address or transaction hash before sending it (S02, S12: Python then fails with `TypeError` on the reply);
  - an unknown status (`FAILED`, GLSim's) is a `ValueError`, not a `GenLayerError`.
- **Weak in JS:**
  - a malformed hash and a reply with no `result` are both reported as "Transaction … could not be found" (S12, S08);
  - a refused connection is "An unknown RPC error occurred. Details: fetch failed" (S07);
  - a write with no account fails on the fee-config call before any account check (S01, flagged pre-target).
- **Agreement between the frozen mechanical rater (A) and the human read (B):**
  - κ = 0.74 (C), 0.89 (L), 0.77 (F);
  - for D, κ is 0.00 at 94% raw agreement: rater A counted the endpoint URL `http://127.0.0.1:…` in two connection errors as a docs link.

**F10. Typed readers from genlayer-py's new codegen work on all 22 docs contracts.**
- Schemas were read with `gen_getContractSchemaForCode`: 25 read-only calls, 0 transactions. B16, B29 and B32 were read from their corrected blocks in `docs/docs-contracts-deployed/corrections/`.
- All 22 generate. Under pyright standard mode they have 0 errors, and every planted misuse is caught: 18/18 extra positional arguments, 5/5 wrong primitive types.
- 17 contracts have no read-only parameter of a concrete primitive type, so the wrong-type plant does not apply to them. 4 contracts have no read-only method at all.
- **Under pyright strict, 22/22 generated modules fail** on `reportUnusedImport` (the generator always imports `_CalldataAddress`, `_typing`, …). Patch 0004 (one line) adds a `# pyright: reportUnusedImport=false` header: **0/22 then fail**, and unit-test outcomes are unchanged.
- genlayer-js has no codegen (`src/` at `87ddb68`).

## Patches (drafted, not opened upstream)

| Patch | Against | Change | Before → after | Tests |
|:--|:--|:--|:--|:--|
| [0001](patches/0001-genlayer-py-v0.19-py.typed.patch) | genlayer-py `v0.19.2` `0a87db3` | add `py.typed` + package-data; `__all__` in 6 `__init__.py` | 0% → 76.66%; mypy-strict corpus: 0/12 caught, 65.8% `Any` → 10/12, 9.3%, 0 errors | 303 test outcomes identical |
| [0002](patches/0002-gltest-py.typed.patch) | genlayer-testing-suite `v0.30.2` `78f2028` | `py.typed` for `gltest`, `glsim`, `gltest_cli` + package-data | gltest 0% → 90.27% | — (packaging only; rebuilt wheel contains all 3 markers) |
| [0003](patches/0003-genlayer-py-main-annotations.patch) | genlayer-py `main` `38dc2be` | 11 annotation lines in 7 files | 83.36% → **99.66%**; unknown 167 → 0 | 432 test outcomes identical |
| [0004](patches/0004-genlayer-py-codegen-strict-clean.patch) | genlayer-py `main` `38dc2be` | generated header line | generated modules failing pyright strict 22/22 → 0/22 | 432 test outcomes identical |
| [0005](patches/0005-genlayer-js-exports-types.patch) | genlayer-js `v2.2.0` `87ddb68` | `exports` with `types`/`require` → shipped `.cjs`/`.d.cts`; `typesVersions` | attw problems 5 → 0 | (package.json only) |

`git apply --check` passes for every patch on a clean checkout of its pinned commit, and 0003 + 0004 apply together (`data/raw/patch_apply.txt`). F5 and F6 are described but not patched: the right fix for the `TransactionHash` brand (widen the parameter, or return the branded type) is a maintainer decision.

## Adoption: a CI type-check gate

- [ci/verifytypes_gate.py](ci/verifytypes_gate.py) (stdlib) fails a build when `py.typed` is missing, completeness falls below a floor, or any exported symbol has an unknown type. On the recorded outputs:
  - 0.19.2 fails (no `py.typed`);
  - `main` fails (83.36%, 167 unknown);
  - `main` + 0003 passes ([data/raw/ci_gate_demo.txt](data/raw/ci_gate_demo.txt)).
- [ci/typecheck-gate.yml](ci/typecheck-gate.yml) is a drop-in GitHub Actions job for genlayer-py (copy `corpus/py/client_ok.py` to `ci/`). It builds the wheel, checks `py.typed` is inside, runs the completeness floor, and runs `mypy --strict` on the correct client corpus.
- [ci/typecheck-gate-js.yml](ci/typecheck-gate-js.yml) runs `attw` on the packed tarball and `tsc --strict` with `skipLibCheck: false` on a consumer file. That combination would have caught F6 and F7.
- For SDK users today:
  - pin `genlayer-py>=0.20.0rc1` if you type-check;
  - on 0.19.2, run pyright (it infers from source) rather than mypy;
  - in strict TypeScript, cast the `deployContract` result to `TransactionHash` until F5 is fixed.

## Negative controls

| | Control | Result |
|:--|:--|:--|
| NC1 | attrs 25.4.0 under the same pyright command | 100% (≥ 95% required) |
| NC2 | 0.20.0rc1 with `py.typed` deleted | 0%, "No py.typed file found"; mypy `import-untyped` ×5 |
| NC3 | `any` counter on a fixture with 5 real `any` and 3 decoys | 5 |
| NC4 | parity matcher on fixtures (3 matches, 2 Python-only, 1 JS-only) | exact |
| NC5 | rater A on 6 fixture messages with known scores | exact |
| NC6 | corpus with no SDK installed | 5 `import-not-found`; pyright strict flags 9 "bug" lines with `reportUnknown*` only, which is why D2 exists |

## Deviations from the pre-registration

- **D1.** On the first run pyright ignored `--pythonpath` and analysed a different genlayer-py (0.16.3) found in the system site-packages. Every pyright call now runs with the subject venv activated. `verify.py` checks that each report's package root is inside the subject venv. The invalid first-run outputs are kept in `data/raw-first-run-invalid/` and are not used.
- **D2.** The pre-registered pyright "caught" rule (any error on the tagged line) also counts `reportUnknown*` diagnostics, which fire on any line using an unresolved package (NC6: 9 "catches" with no SDK installed). Both counts are in `data/results.json`; the scorecard uses the stricter one. mypy is unaffected.
- **D3.** The parity signature check could not see inside JS members that take a named options type. These are classed *opaque*. The two systematic renames were applied after seeing the pre-registered result. Both classifications are reported.
- **D4.** Patch 0001 was extended with `__all__` re-exports after measuring that `py.typed` alone adds 8 strict errors to correct code. Both states are measured and kept.
- **D5.** Patches 0004 and 0005 were not in the pre-registration. They were added because F10 and F7 have one-line and package.json-only fixes that can be measured before and after with the same tools.
- **D6.** M6 used 12 scenarios × 3 SDK builds (36 messages), not the backlog's "20 most common"; this was fixed in PREREG.md before any run. Docstrings for the 58 undocumented classes were not written (see Limitations).

## Limitations

- **Rater B** is one human reader. Rater A is a frozen keyword rule, not a second person. κ measures how well a mechanical rule tracks the reading, not inter-human agreement.
- **The error scenarios run against a mock.** Where the SDK sends a malformed value to the server (S02, S12) or needs fee configuration first (JS S01), the message shown depends on what the mock answers (`null`). A real Studio node would answer differently. These cases are flagged in `data/errors_rater_b.json`.
- **Completeness is pyright's definition** (`--ignoreexternal`: web3/viem types are trusted). Docstring counts are pyright's too. The 58 classes without docstrings are reported, not fixed.
- **The planted-bug corpora are small** (12 per language), and one Python plant (BUG-05) turned out not to be a type error. The corpora measure "does the checker see the SDK at all" well, but are not a census of real bugs.
- **The JS `any` count is syntactic** (`any` keyword nodes in published `.d.ts`). Types that become `any` through unresolved imports (F6) are not counted.
- **The parity map covers client-object operations only**, not module-level helpers such as calldata, chains or fee helpers. It is extracted textually from the type declarations at one commit per SDK.
- **Patch 0005 was measured with `attw` only.** Runtime `require()` of the repacked package was not exercised; Node 22 can `require` ESM either way. Patch 0001's star-import surface narrows to the listed names.
- **The codegen arm reads schemas from Studionet as of 5 Dec 2026.** A different GenVM may produce different schemas.

## Reproduce

```bash
S=/path/to/scratch   # wheels/, npm/*.tgz, venvs and installs as listed in PREREG.md §1–2
scripts/measure_py.sh $S          # M1–M3 (+ NC1, NC2, NC6, latent scores)
scripts/measure_ts.sh $S          # M4 (tsc 7.0.2 and 5.9.3, attw, any-count)
python3 -I scripts/parity.py <genlayer_client.py> <clients.ts> <staking.ts> <vesting.ts> data/raw/parity/parity_raw.json
python3 -I scripts/parity_pass2.py data/raw/parity/parity_raw.json <genlayer-py checkout> data/parity_pass2.json
$S/v19/bin/python -I scripts/errors_py.py 0.19.2 data/raw/errors/py-0.19.2.json      # M6, offline mock
$S/vmain/bin/python -I scripts/errors_py.py main-38dc2be data/raw/errors/py-main-38dc2be.json
node scripts/errors_js.mjs 2.2.0 data/raw/errors/js-2.2.0.json $S/js2.2.0/node_modules/genlayer-js
python3 -I scripts/schema_reads.py <kit root> data/raw/schema_reads.jsonl            # M7, 25 read-only calls
$S/vmain/bin/python -I scripts/codegen_arm.py data/raw/schema_reads.jsonl data/raw/codegen
scripts/measure_patches.sh $S && scripts/measure_js_patch.sh $S                       # patch arm
python3 -I verify.py                                                                   # 44/44
```

## Files

| Path | What it is |
|:--|:--|
| [PREREG.md](PREREG.md) | Pre-registration (commit `fc28cea`, before any measurement) |
| [PARITY.md](PARITY.md) | Parity table, every row with file + line at the pinned commits |
| `corpus/py`, `corpus/ts` | Fixed client corpora: correct usage + 12 tagged misuses each |
| `patches/` | 0001–0005, `git diff` format |
| `ci/` | CI gate script and two drop-in workflows |
| `scripts/` | Measurement, mock RPC, parity, codegen and any-count scripts |
| `data/raw/` | Every raw tool output (pyright JSON, mypy text and any-exprs reports, tsc, attw, error runs, schema reads, unit-test outcomes). Absolute local paths were replaced by `<scratch>`, `<this-folder>`, `<home>` after the runs; no number depends on them |
| `data/results.json` | All headline numbers, rewritten only by `verify.py --emit` |
| `data/errors_rater_b.json` | The human error-message scores and notes |
| `pinned/`, `SOURCES.json` | Vendored upstream files with their git blob ids |
| `fixtures/` | Negative-control fixtures NC3–NC5 |
| `verify.py` | Stdlib re-derivation of every number (44 checks) |
| `MANIFEST.sha256` | Hashes of every file in this folder |

Reused, not duplicated:
- `docs/genlayer-py-0.20-migration` (wheel pins, the API-change list between versions);
- `research/tx-status-readings` (status crosswalk; the recorded PENDING transaction and consensus-contract answers used by the error mock, `data/mock/`);
- `docs/docs-contracts-deployed` (the 22 complete docs contracts and their corrections).
