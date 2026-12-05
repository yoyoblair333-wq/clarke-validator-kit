# Results: Rust contracts, end to end

Run on 5 December 2026. Pre-registration: `PREREGISTRATION.md`, commit `fa3ae105` (18:40:50 UTC), pushed before the first build. First studionet request 19:04:50 UTC, last 19:38:14 UTC. Every number below is re-derived by `python3 -I verify.py` from the raw request log and raw transactions.

## Route × step

The guide's contract G (`wasm/G.wasm`, sha256 `2b580f09…c8f2`, 276,618 bytes) through each documented route. "Output" is what the call returned; the expected output is `"Hello, Ada!"`.

| Route | Built | Deployed | Called | Output | Matches |
|:--|:--|:--|:--|:--|:--|
| genlayer-py 0.20.0rc1, `deploy_contract(bytes)` | yes | yes, `0x9871e1d9…b10e`, ACCEPTED, `FINISHED_WITH_RETURN` | `read_contract("greet", ["Ada"])` | user error `unknown method: ` (SDK shows only `gen_call failed (code=-32000): execution failed`) | no |
| genlayer-js 2.2.0, `deployContract({code: Uint8Array})` | yes | yes, `0x81efd513…5159`, ACCEPTED, `FINISHED_WITH_RETURN` | `readContract({functionName: "greet", args: ["Ada"]})` | user error `unknown method: ` | no |
| `genlayer deploy --contract` (CLI 0.40.3) | yes | **no**: `0x2320ec21…41f5` FINALIZED, `FINISHED_WITH_ERROR`, `invalid_contract wasm validating` | `genlayer call … greet --args Ada` | `Contract 0x90D8…f0A5 not found` | no |
| Direct Mode (genlayer-test 0.30.2) | yes | **no**: `UnicodeDecodeError` in `sdk_loader.parse_contract_header` (reads the file as text) | — | — | no |
| *K: G plus the 12-line `parse_call`*, genlayer-py | yes | yes, `0x6073865e…0973` | py and js SDK reads | `Hello, Ada!` (both) | yes |

## Hypotheses (judged exactly as pre-registered)

| | Result | Evidence |
|:--|:--|:--|
| **H1** the guide's contract deploys and returns `"Hello, Ada!"` through at least one SDK | **Not supported** | It deploys through both SDKs, but `MainCalldata::parse` (`genlayer_sdk` 0.0.2, `entry.rs:228-243`) reads the method from the key `"method"`, and both SDKs send it under `""` (genlayer-py `make_calldata_object`, genlayer-js `makeCalldataObject`). The contract's own error comes back: `\x01unknown method: `. Sending `"method"` instead is not possible either: studionet's GenVM rejects it before the contract runs with `malformed_entry` (P3, NC3, V1, V2). With a 12-line helper that also reads `""` (contract K), both SDKs get `Hello, Ada!`. |
| **H2** `genlayer deploy` fails or deploys corrupted code (UTF-8 read) | **Supported** | `fs.readFileSync(path, "utf-8")` turns 23,338 invalid sequences into U+FFFD: 276,618 bytes become 323,166 (sha256 `0a243f94…32d7`). Decoded from the CLI's own signed transaction: those are the bytes it sent. The deploy ends `FINISHED_WITH_ERROR`, `invalid_contract wasm validating`; no contract is stored. The one-line fix (`patches/`) sends G byte for byte (captured, not sent: 0 transactions) and passes 40/40 CLI tests; the new test fails on the unpatched source. |
| **H3** a float in deterministic code traps with `nondet_instruction` | **Supported** | F's `float_bits("Ada")` → `\x02wasm_trap nondet_instruction`; `int_twin("Ada")` on the same contract → `"4"`. genlayer-py's error text hides the trap name (it shows only `execution failed`); the node's receipt has it. |
| **H4** a Wasm without `genvm.version` runs, with no version pin visible | **Supported** | G has no such section (wasm-tools and the stdlib reader agree), it deploys and its code runs (the guide's own error text comes back), and the deploy record, the SDK and CLI outputs and `gen_getContractCode` contain no GenVM version string (the only `version` key is `data.fee_accounting.version = 2`). Further: the section is not honoured. V2 (`v99.0.0`) and V1 (`v0.2.16`) deploy exactly like G. |

## Predictions

Offline 5/5 right, studionet 5/10 right (10/15).

| # | Prediction | Right? | Observed |
|:--|:--|:--|:--|
| O1 | Two clean builds, same sha256 | yes | `2b580f09…c8f2` both times; a third build by the CI script gave the same |
| O2 | No `genvm.version`; imports only GenVM host functions + WASI | yes | `genlayer_sdk.gl_call` + 5 `wasi_snapshot_preview1` functions |
| O3 | Valid for GenVM `abb71bf`'s features, invalid for `v0.2.16`'s | yes | 135 call_indirect with an over-long table index (reference types) in G; all 7 builds alike. Studionet ran them, so Wasm goes to the newer GenVM line |
| O4 | Direct Mode cannot load a `.wasm` | yes | `UnicodeDecodeError`, `sdk_loader.py:52` |
| O5 | The CLI's read changes the bytes | yes | 23,338 × U+FFFD; first difference at byte 9 |
| P1 | PY deploy succeeds | yes | |
| P2 | PY read returns `unknown method: ` | yes | |
| P3 | RAW (`"method"` key) returns `Hello, Ada!` | **no** | `malformed_entry` |
| P4 | JS same as P1-P3 | **no** | P1, P2 parts right; RAW part `malformed_entry` |
| P5 | CLI: corrupted code, no greeting | yes | |
| P6 | K through both SDKs: `Hello, Ada!` | yes | |
| P7 | E1, E2 and E3 succeed | **no** | E1, E2 yes; E3 UNDETERMINED |
| P8 | F traps / twin returns `"4"` | yes | |
| P9 | V2 refused | **no** | deployed and ran |
| P10 | Python contract calls Rust `greet` | **no** | `invalid_contract absent_runner_comment` |

## Controls

- **NC1** (known-good Python contract, same key, same session): deploy, write `set_name("rce2e")`, read `Hello, rce2e`: 1/1. Studionet was healthy.
- **NC2** (G minus its last 100 bytes): refused, `invalid_contract wasm validating`. Pass.
- **NC3** (renamed contract, RAW `greet` must return `unknown method: greet`): **did not come out as registered**. GenVM answers every `"method"`-keyed call with `malformed_entry` before the contract runs, so this control cannot discriminate. The question it was meant to answer (does the answer come from the guide's code path?) is answered by G vs K instead: the same SDK call gives `unknown method: ` on G and `Hello, Ada!` on K, and the two differ only in `parse_call`. This substitution is post hoc and labelled as such.
- **NC4** (offline, `verify.py`): a flipped byte in a raw transaction, a changed expected output, a planted `genvm.version` section and a wrong manifest hash are each caught: 4/4.

## Crate examples (`genlayer_sdk` 0.0.2, built with the README's command plus `--release`)

| Example | Transaction | Outcome | stdout from the leader receipt |
|:--|:--|:--|:--|
| `storage_dyn_array` (E1) | `0x8aa5c8ba…4d57` | ACCEPTED, `FINISHED_WITH_RETURN` | `len=3 [0]=10 [1]=20 [2]=30 after pop len=2 [0]=10 [1]=20` |
| `storage_root` (E2) | `0xebf3793e…3f86` | ACCEPTED, `FINISHED_WITH_RETURN` | `contains_magic=false counter=42`. `false` is correct for this build: the release optimiser compares the marker as integers, so the string `MAGIC_MARKER_42` is not in `E2.wasm` |
| `fetch_webpage` (E3) | `0x236311e4…c856` | **UNDETERMINED**, `MAJORITY_DISAGREE` | leader: `op_value="FetchWebpage" I am leader!`, then user error `invalid response: invalid UTF-8: invalid utf-8 sequence of 1 bytes from index 0`; validators the same or idle |

E3 is the spec's stated risk: the crate's response decoding (`gl_call_with_response`, `calldata::decode` on the returned file) does not match what studionet's GenVM writes. Reported as "the crate's SDK version does not match studionet", not as a crate bug.

## Other findings

1. **Cross-language call.** A Python contract on the runner the docs pin (`py-genlayer:1jb45aa8…`, studionet's retained v0.2 line) calling G's `greet` through `gl.get_contract_at(...).view()` gets `invalid_contract absent_runner_comment`. The deploy of the Python caller itself is fine (`0xc00eb126…778c`).
2. **The SDK hides GenVM's error text.** genlayer-py raises `gen_call failed (code=-32000): execution failed` for all three read failures above (user error, `malformed_entry`, `nondet_instruction`). The reason is only in `error.data.receipt.result` (base64).
3. **genlayer-test deletes `./artifacts`.** Its pytest plugin clears the configured artifacts folder at session start, default `artifacts/` (`gltest_cli/config/plugin.py:168-173`, 0.30.2). Running the Direct Mode test from this folder deleted the built `.wasm` files twice (they were rebuilt or restored from the build directories; sha256 unchanged). The folder is now `wasm/`.
4. **CI.** `ci/check_rust_guide.sh` on the guide passes: builds (same sha256), validates for GenVM's feature set, 6 imports all provided by GenVM, no version section. It cannot see the calldata-key problem, which needs a call on a running GenVM.

## Studionet use

- 142 logged requests (budget 150): py 79, poll 15, cli 14, cli-patched-capture 13, js 8, raw 6, cli-debug-capture 4, code 2, probe 1. No rate-limit answers.
- 15 transactions (budget 20), all listed above or in `data/results.json`, from one key (role `rce2e-runner`, sender `0x7c18e8EacabdBFAEddbcfCBa43590D958D476a0D`). One more deploy was signed by the patched CLI and captured by the proxy, never sent.

## Deviations and harness notes

- **D1 Toolchain** (declared in the pre-registration): Ubuntu's `rustc-1.97` with its own `wasm32-wasip1` standard library instead of `rustup target add`, which the network refused.
- **D2 Build script stopped**: `scripts/build.sh` hit its 1,100 s wall-clock limit while compiling F. F and the three examples were built with the same commands (`data/build_part2.log.txt`). Nothing changed in sources or flags.
- **D3 CLI under a pseudo-terminal**: the first CLI attempt hung after the password prompt. Cause: the harness's pseudo-terminal reported 0 columns and the CLI's spinner looped clearing lines (seen with `strace`). No transaction was sent (no `eth_sendRawTransaction` from that run; kept as `CLI_deploy_G_attempt1` in `data/state.json`). The harness now sets a 200×50 window; the second attempt is the one reported. The 4 `cli-debug-capture` requests were the diagnosis, run in capture mode.
- **D4 Patched-CLI capture** (`CLIP`, `-capture` proxy tag): added after the pre-registration to check the fix without spending a transaction. It is an extra, not a replacement for any registered step.
- **D6 Request log redaction**: Studio returns each validator's node configuration (model routing settings) inside receipts. Those `node_config` objects are replaced by `"<node configuration omitted>"` in `data/requests.jsonl` (25 lines, marked `"redacted"`); `resp_sha256` is the hash of the original response. Nothing used by any check is inside them.
- **D5 Docs page snippets**: the deploy, fee and read calls on the continuation page are the ones run here. The `wait_for_transaction_receipt` / `waitForTransactionReceipt` lines were not run (the study polled `eth_getTransactionByHash` itself).
