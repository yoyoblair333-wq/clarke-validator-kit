# Rust contracts, end to end: from the "first Rust contract" guide to a deployed, called contract on studionet

**In plain English:** GenLayer's new guide shows how to build a Rust contract and stops at the `.wasm` file. I took that file through every documented way to deploy it to studionet and called it. **The guide's contract deploys through genlayer-py and genlayer-js, but it never says "Hello, Ada!"**: the SDKs send the method name under the key `""`, the Rust SDK (`genlayer_sdk` 0.0.2) reads only `"method"`, and studionet's GenVM refuses calls that use `"method"`. Every call therefore gets the contract's own `unknown method: ` error. A 12-line helper that also reads `""` fixes it, and then both SDKs return `Hello, Ada!`. Two documented routes fail before that point: `genlayer deploy` reads the file as text and corrupts it (23,338 bytes replaced, deploy rejected with `invalid_contract wasm validating`; a one-line fix is included), and Direct Mode cannot load a `.wasm` at all. Floating point traps as the guide implies (`wasm_trap nondet_instruction`). There is no working version pin: a `genvm.version` section saying `v99.0.0` deploys and runs exactly like none, and no field shows which GenVM ran the contract. The continuation page "Deploy and call your Rust contract", a CI job, the CLI patch and a version-pinning note are in this folder. Nothing was filed upstream.

Independently verified: hypotheses, predictions, controls and the budget were committed before any build or request (`PREREGISTRATION.md`, commit `fa3ae105`, hashes in `prereg.sha256`). `python3 -I verify.py` re-derives every number from the raw request log and the raw signed transactions, offline, with the standard library only: **33/33 checks**, including 4 negative controls.

## Results

| Route (guide's contract, unchanged) | Built | Deployed | `greet("Ada")` |
|:--|:--|:--|:--|
| genlayer-py 0.20.0rc1, `deploy_contract(bytes)` | yes | yes (`0x9871e1d9…b10e`) | `unknown method: ` |
| genlayer-js 2.2.0, `deployContract({code: Uint8Array})` | yes | yes (`0x81efd513…5159`) | `unknown method: ` |
| CLI 0.40.3, `genlayer deploy --contract` | yes | no: corrupted bytes, `invalid_contract wasm validating` (`0x2320ec21…41f5`) | contract not found |
| Direct Mode, genlayer-test 0.30.2 | yes | no: `UnicodeDecodeError` while reading the file as text | — |
| Guide + 12-line `parse_call` helper, both SDKs | yes | yes (`0x6073865e…0973`) | **`Hello, Ada!`** |

| Hypothesis | Verdict |
|:--|:--|
| H1: the guide's contract deploys and returns `"Hello, Ada!"` through at least one SDK | **not supported** (method-key mismatch; fixed by the helper) |
| H2: `genlayer deploy` fails or deploys corrupted code (UTF-8 read) | **supported** |
| H3: a float in deterministic code traps with `nondet_instruction` | **supported** |
| H4: a Wasm without `genvm.version` runs, with no version pin visible | **supported**; the section is not honoured either |

- **Crate examples:** `storage_dyn_array` and `storage_root` run on deploy and print what their source says. `fetch_webpage` ends UNDETERMINED: its response decoding fails with `invalid UTF-8` on leader and validators, so the crate does not match studionet's GenVM for web requests.
- **Cross-language:** a Python contract on the pinned v0.2 runner calling the Rust `greet` gets `invalid_contract absent_runner_comment`.
- **Side findings:** genlayer-py shows only `execution failed` for all of these read errors (the reason is in the receipt); genlayer-test's pytest plugin deletes a folder named `artifacts/` at session start.
- **Controls:** known-good Python contract 1/1 on the same key; truncated `.wasm` refused; the "renamed method" control could not discriminate as registered (GenVM rejects its `"method"` call first) and is replaced, post hoc and labelled, by the G-vs-helper comparison; 4/4 offline negative controls caught.
- **Predictions:** 10 of 15 right (5/5 offline, 5/10 on studionet). Details, transactions and deviations: [`RESULTS.md`](RESULTS.md).
- **Studionet use:** 142 logged requests (budget 150), 15 transactions (budget 20), one key (role `rce2e-runner`), no rate limiting.

## Deliverables

| File | What |
|:--|:--|
| [`docs_patch/deploy-rust-contract.mdx`](docs_patch/deploy-rust-contract.mdx) | "Deploy and Call Your Rust Contract": the helper, genlayer-py and genlayer-js deploy and call, an error table, current limits |
| [`docs_patch/genlayer-docs-a171ba9.patch`](docs_patch/genlayer-docs-a171ba9.patch) | the page, its sidebar entry and a "Next" link plus the trap name in the guide; `git apply --check` passes on `a171ba9` |
| [`ci/`](ci/) | GitHub Actions job + scripts: build the guide's own code blocks for `wasm32-wasip1`, `wasm-tools validate` with GenVM's feature set, imports checked against GenVM's 5 host functions and WASI ([`data/ci_local_run.txt`](data/ci_local_run.txt): passes) |
| [`patches/genlayer-cli-3396474-wasm-read.patch`](patches/genlayer-cli-3396474-wasm-read.patch) | CLI fix (re-read as bytes when the file starts with `\0asm`) and a test; 40/40 CLI deploy tests pass, the new test fails without the fix ([`data/cli_patch_tests.txt`](data/cli_patch_tests.txt)) |
| [`reproducers/cli-utf8-read/`](reproducers/cli-utf8-read/) | reproducer of the CLI's text read |
| [`docs_patch/VERSION-PINNING-NOTE.md`](docs_patch/VERSION-PINNING-NOTE.md) | short note on version pinning for Rust contracts |

## Reproduce

```bash
python3 -I verify.py                                  # offline, standard library, 33/33
scripts/build.sh /tmp/work                            # rebuild the .wasm files (Rust 1.97 with wasm32-wasip1)
python3 -I scripts/inspect_wasm.py wasm-tools wasm/   # wasm-tools 1.243.0
python3 -I scripts/rpcproxy.py --log data/requests.jsonl --rawtx /tmp/rawtx &   # recording proxy
/path/to/venv/bin/python scripts/run_studionet.py     # genlayer-py 0.20.0rc1; NODE_DIR with genlayer-js 2.2.0 and genlayer 0.40.3
python3 -I scripts/analyze.py                         # data/results.json
```

Pinned sources: genlayer-docs `a171ba9`, `genlayer_sdk` 0.0.2 (`.crate` sha256 `ccacd4d3…bd945a7`, from genvm `3175d82`), genvm `abb71bf` and `v0.2.16`, genlayer-studio `v0.123.6` (`41c7366`), genlayer-cli `3396474` (npm 0.40.3), genlayer-js `87ddb68` (2.2.0), genlayer-py `38dc2be` (0.20.0rc1), genlayer-test 0.30.2. Toolchain: Ubuntu `rustc-1.97` 1.97.1 with its own `wasm32-wasip1` standard library, because `static.rust-lang.org` was not reachable for `rustup` ([`data/toolchain.json`](data/toolchain.json)).

Folder map: `contracts/` (sources, frozen), `wasm/` (built modules; the truncated and version-section probes are re-derived by `scripts/derive.py` and `verify.py`), `data/requests.jsonl` (every studionet request), `data/rawtx/` (every signed transaction, gzip), `data/state.json` and `data/steps.jsonl` (run log), `data/results.json` (first-method results), `data/inspect.json` (wasm-tools output).
