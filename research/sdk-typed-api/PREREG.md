# Pre-registration: the GenLayer SDKs as a typed API

Written and committed on 5 Dec 2026, **before any type checker, `attw`, error harness or codegen run** on the packages below. Anything changed after this commit is listed under "Deviations" in the README, with the reason.

Backlog item 45. Offline: **0 Studionet transactions**. The codegen arm makes read-only `gen_getContractSchemaForCode` calls (cap 30; no transaction, no key needed).

## 1. Subjects (pinned)

| Subject | Source | Pin |
|:--|:--|:--|
| genlayer-py 0.19.2 (latest stable on PyPI) | PyPI wheel | sha256 `f614fe2396ae43f7ed6cbb67e7a5d98ff319a8d71db09f7bdd274593e6ac26d6`; tag `v0.19.2` = `0a87db36f6e2e95535eb15b328991917d358715e` |
| genlayer-py 0.20.0rc1 | PyPI wheel | sha256 `81d41c1b6446addf2da1fd6cf207b0346f58152c7ef4adca4b3ed851263e735c`; tag `v0.20.0-rc.1` = `187878a6b50c02bb377505fb1ce63d795769d2de` |
| genlayer-py `main` | git | `38dc2bec7d739f546f25a9b9d31959dc5c61b435` |
| genlayer-test (gltest) 0.30.2 | PyPI wheel | sha256 `3cd0408af5fd752b9483c8dc6322d1c5b74f4e2c5a075cd8ff529fd0b35ce226`; tag `v0.30.2` = `78f2028efeef45a05bfe1460f6df7e54f8cb2da1` |
| genlayer-js 1.2.0 (what the project boilerplate installs) | npm tarball | sha256 `d6c57bc96304bc64cb51306f67379d58cfdd04bc3a6a303303bbd51c776e6e26` |
| genlayer-js 2.2.0 | npm tarball | sha256 `ad59601694d2d333f34b404f218a3c3becbee7dc7ed99ffcfc1f980ae7a64d58`; tag `v2.2.0` = `v2-dev` = `87ddb682946f09e8824774d293e1c12796012ce7` |
| attrs 25.4.0 (negative control) | PyPI wheel | sha256 `adcf7e2a1fb3b36ac48d97835bb6d8ade15b8dcce26aba8bf1d14847b57a3373` |

The genlayer-py wheel hashes are the same as in `docs/genlayer-py-0.20-migration/PREREG.md` (lines 9–10). Each Python subject is installed in its own venv (Python 3.13) with `web3==8.0.0`, matching that folder.

## 2. Tools (pinned)

- pyright **1.1.414** (the version genlayer-py pins in `pyproject.toml:36` at `38dc2be`).
- mypy **2.3.1**.
- TypeScript **7.0.2** (what `npm i typescript` installs on 5 Dec 2026) as primary; **5.9.3** as a robustness re-run.
- `@arethetypeswrong/cli` **0.18.5**.
- Node 22.23.5, Python 3.13.

## 3. Metrics

### M1. Type completeness (Python)
`pyright --verifytypes <pkg> --ignoreexternal --outputjson`, run with the subject's venv as `--pythonpath`. Record `completenessScore`, `exportedSymbolCounts` (known / ambiguous / unknown), `missingFunctionDocStringCount`, `missingClassDocStringCount`, `pyTypedPath`.

- Rule: if pyright reports that no `py.typed` exists, the **as-shipped** score is **0%** (type checkers treat the package as untyped). The **latent** score is then measured on a copy with an empty `py.typed` added. Both are reported.
- Packages: `genlayer_py` (three versions), `gltest` (0.30.2).

### M2. `py.typed` presence
`unzip -l` of each wheel, and `git ls-tree` at each commit.

### M3. Client corpus (Python): `corpus/py/client_ok.py` (40 lines, correct usage) and `corpus/py/client_bugs.py` (12 planted misuses, lines tagged `BUG-01`…`BUG-12`)
- `mypy --strict` and `pyright` (strict mode), each per subject venv.
- On `client_ok.py`: the error count by rule/code, and mypy's `--any-exprs-report` (share of expressions typed `Any`).
- On `client_bugs.py`: a bug is **caught** when the checker reports an error on its tagged line. Errors on other lines are reported separately.

### M4. TypeScript consumer (`corpus/ts/`, same design: 41-line correct file, 12 tagged misuses)
- `tsc -p corpus/ts` with `strict`, `module`/`moduleResolution` `nodenext`, `skipLibCheck: true`, against genlayer-js 1.2.0 and 2.2.0.
- A second run with `skipLibCheck: false` counts errors located inside `node_modules/genlayer-js`.
- `attw --pack` on each tarball: problems by kind and by resolution mode.
- `any` count: the number of `any` keyword nodes (`SyntaxKind.AnyKeyword`, TypeScript 5.9.3 parser) in every published `dist/**/*.d.ts`, and the number of exported client methods (members of `GenLayerClient`'s own GenLayer block) whose declared signature contains `any`.

### M5. Python ↔ JS API parity map
- **Python side:** public methods and properties defined in `class GenLayerClient` at `genlayer_py/client/genlayer_client.py` (`main` `38dc2be`), via the AST. Names starting with `_` are excluded. web3 members inherited in 0.19.2 / 0.20.0rc1 are out of scope.
- **JS side:** the property names in the GenLayer object block of `GenLayerClient` in `src/types/clients.ts` at `87ddb68`, plus the members of `StakingActions` (`src/types/staking.ts`) and `VestingActions` (`src/types/vesting.ts`). Nested `advanced.*` members count with their leaf name. viem members (`Omit<…>`) are out of scope.
- **Match rule (frozen):** camelCase → snake_case, then exact string equality. Pairs that match only by meaning are listed in a second table, each with file + line on both sides and a one-line reason. Pass 1 and pass 2 are reported separately.
- **Signature check** for matched pairs: parameter names after the same normalisation (`self`, `account` and `args`-object wrapping are ignored). Each pair is classed *same*, *Python-only params*, *JS-only params*, or *both differ*.
- The status enum is not re-done here. It cites `research/tx-status-readings/data/crosswalk.json`.

### M6. Error-message quality: 12 frozen scenarios × (genlayer-py `main` 38dc2be, genlayer-py 0.19.2, genlayer-js 2.2.0), offline
A stdlib mock JSON-RPC server on 127.0.0.1 answers each scenario. The scenario is encoded in the URL path. Calls the SDK needs to reach the target call (chain id, consensus address) get plausible answers.

| ID | Scenario | Target operation |
|:--|:--|:--|
| S01 | write with no account configured | write_contract / writeContract |
| S02 | malformed contract address `"0x123"` | read_contract |
| S03 | calldata encode of a float `1.5` | calldata.encode |
| S04 | calldata decode of invalid bytes `ff` | calldata.decode |
| S05 | RPC answers a JSON-RPC error `-32601 Method not found` | read_contract |
| S06 | RPC answers HTTP 500 with an HTML body | read_contract |
| S07 | connection refused (closed port) | read_contract |
| S08 | RPC reply with neither `result` nor `error` | get_transaction |
| S09 | wait times out (status stays PENDING; retries 2, interval 10 ms) | wait_for_transaction_receipt |
| S10 | transaction whose status is `"FAILED"` (GLSim's status) | get_transaction |
| S11 | malformed private key `"0x1234"` | create_account |
| S12 | malformed transaction hash `"0xzz"` | get_transaction |

Recorded per run: exception class, message (first 600 chars), or `NO_ERROR` plus the returned value. Rubric (0–4, one point each):
- **C** names the cause;
- **L** locates it (names the offending value, parameter or RPC method);
- **F** names a fix or what is valid;
- **D** links or names documentation.

`NO_ERROR` scores 0. An error raised before the target operation is scored as it is, and flagged.

**Two raters.**
- **Rater A** is mechanical and frozen here (case-insensitive substring/regex on the message):
  - C: any of the scenario's cause words:
    - S01 `account`
    - S02 `address`
    - S03 `float`|`encod`|`type`
    - S04 `decod`|`invalid`|`unexpected`|`unknown`
    - S05 `method not found`|`-32601`
    - S06 `500`|`server error`|`internal`
    - S07 `refused`|`connect`
    - S08 `result`
    - S09 `timeout`|`timed out`|`retries`|`exceeded`
    - S10 `FAILED`|`status`
    - S11 `key`
    - S12 `hash`|`hex`
  - L: any of:
    - S01 `account`
    - S02 `0x123`
    - S03 `1.5`|`float`
    - S04 `ff`|`0xff`|`byte`
    - S05 `gen_call`|`eth_call`
    - S06 `500`
    - S07 `127.0.0.1`|`localhost`
    - S08 `gen_`|`eth_`
    - S09 `0x`
    - S10 `FAILED`
    - S11 `0x1234`|`length`|`32`
    - S12 `0xzz`
  - F: regex `\b(use|pass|provide|set|call|check|try|ensure|make sure|did you mean|expected|must|should|supported)\b`.
  - D: `http` or `docs`.
- **Rater B** is a human read of the same four criteria, recorded in `data/errors_rater_b.json` without looking at rater A's output.
- Report per-criterion agreement and Cohen's κ. Headline = rater B; κ shows how far a mechanical rule agrees.

### M7. Codegen arm (genlayer-py `main` `generate_contract_types`)
Input: the 22 complete docs contracts listed in `docs/docs-contracts-deployed/data/blocks.json` (`kind == "complete"`), block files from that folder. For B16, B29 and B32, which do not deploy as written, the corrected files in its `corrections/` are used if the schema read fails.

- Schema: one `gen_getContractSchemaForCode` read per block on Studionet (≤ 30 reads in total, all logged).
- For each schema: generate the module and type-check it with pyright strict (the expectation is 0 errors). Then two planted calls on the first read-only method:
  - (a) an extra positional argument;
  - (b) if a parameter has a concrete primitive type, a value of the wrong primitive type. A parameter of type `any` makes (b) "not testable".
- **Caught** = a pyright error on the planted line.

## 4. Hypotheses (as stated in the backlog, judged as stated)

- **H1:** the latest PyPI release (0.19.2) scores **0%** type completeness to checkers.
- **H2:** 0.20.0rc1 stays **below 90%**.
- **H3:** at least **10** client operations exist in one SDK only (after pass 2).

Secondary, stated in advance:
- (S-a) with `py.typed` (rc1/main), mypy strict catches ≥ 8/12 planted Python misuses, against ≤ 2/12 on 0.19.2;
- (S-b) genlayer-js 2.2.0 `tsc --strict` catches ≥ 10/12.

## 5. Negative controls

| ID | Control | Pass if |
|:--|:--|:--|
| NC1 | attrs 25.4.0, same pyright command | completeness ≥ 95% |
| NC2 | copy of 0.20.0rc1 with `py.typed` deleted | pyright reports no `py.typed` (→ 0%); mypy reports `import-untyped` on the corpus |
| NC3 | `any` counter on `fixtures/any_fixture.d.ts` (5 real `any`, 3 in comments/strings/identifiers) | returns 5 |
| NC4 | parity matcher on `fixtures/parity_*` (3 matches, 2 Python-only, 1 JS-only) | exact |
| NC5 | rater A on `fixtures/rater_fixture.json` (6 messages with known scores) | exact |
| NC6 | `client_ok` with no SDK installed (empty venv) | every SDK import is reported unresolved (the corpus really depends on the SDK) |

## 6. Patch arm

- `patches/0001-genlayer-py-v0.19-py.typed.patch` (against `v0.19.2`): add `genlayer_py/py.typed` and list it in package-data.
- `patches/0002-gltest-py.typed.patch` (against `v0.30.2`): the same for `gltest`, `glsim` and `gltest_cli`.
- `patches/0003-genlayer-py-main-annotations.patch` (against `38dc2be`): annotations for the unknown-type exported symbols with the largest count, as many as fit in the time box, with no behaviour change.

Before/after numbers come from M1 on the rebuilt package. For 0003, the genlayer-py unit tests (`tests/unit`) must pass before and after. A patch that changes any test outcome is dropped.

## 7. What counts as reproducible

- Every raw tool output is stored under `data/raw/`.
- `verify.py` (stdlib only) re-derives every headline number from those raw files, re-runs NC3–NC5 offline, and checks `MANIFEST.sha256`.
