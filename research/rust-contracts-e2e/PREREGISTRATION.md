# Pre-registration: Rust contracts, end to end

Frozen on 5 December 2026, before any build of the contracts below and before any request to studionet. The SHA-256 of this file and of every frozen input is in `prereg.sha256`, committed together with this file. Anything changed later is recorded as a dated amendment at the end of `RESULTS.md`, never by editing this file.

## 1. Question

GenLayer's docs gained a page, "Write Your First Rust Contract" (`genlayer-docs` `a171ba9`, `pages/developers/intelligent-contracts/first-rust-contract.mdx`, sha256 `ea9ca677…31b5ba`, copied to `docs_patch/first-rust-contract.a171ba9.mdx`). It builds `hello-genlayer.wasm` and stops. Its warning says: "Check that your target network and deployment tools accept Rust Wasm artifacts before trying to deploy it." This study does that check. It takes the guide's artifact through every documented deploy route to studionet, calls it, runs the three examples shipped in the `genlayer_sdk` crate, and records where each route stops.

## 2. Pinned sources (read before freezing)

| Source | Pin | What was read |
|:--|:--|:--|
| genlayer-docs | `a171ba9` | the guide; `tests/rust-contract.e2e.spec.ts` (checks only that the sidebar link and two code blocks render) |
| `genlayer_sdk` crate | 0.0.2, `.crate` sha256 `ccacd4d3…bd945a7` | `.cargo_vcs_info.json` → genvm `3175d82`, `executor/crates/sdk-rs` (that commit is not fetchable from the public genvm repo); `src/abi/entry.rs` (`MainCalldata::parse` reads only the key `"method"`, lines 228-243); `src/abi/wasi.rs` (5 imports from module `genlayer_sdk`); `examples/` (3 files) |
| genvm | `abb71bf` (newest public commit) and `387e1a6` (= tag `v0.2.16`) | `executor/src/runners/parse.rs`: a core Wasm without a `genvm.version` custom section gets a default version (`host_fns::CURRENT_MAJOR_STR` at `abb71bf`, `"v0.1.0"` at `v0.2.16`) and a `log_warn`, nothing else. `executor/src/rt/supervisor/mod.rs` + `compilation.rs`: `v0.2.16` disables reference types and saturating float-to-int; `abb71bf` validates with reference types and saturating float-to-int allowed. Deterministic engine: `wasm_floats_enabled(false)`, which GenVM's wasmtime patch turns into a `DeterministicMode` trap at each float instruction |
| genlayer-studio | `v0.123.6` `41c7366` | `backend/protocol_rpc/transactions_parser.py:876` (`contract_code` is RLP `binary`); `backend/node/genvm/executor_selection.py` (only a text header `# v0.2.x` or a legacy runner in a `Depends` selects the retained v0.2 line; anything else goes to the newest line); `backend/node/genvm/origin/public_abi.py:144-145` (`wasm_trap nondet_instruction`) |
| genlayer-py | PyPI `0.20.0rc1` (= `38dc2be` for the cited lines) | `deploy_contract(code: str \| bytes, …)`; `make_calldata_object` puts the method under the key `""` |
| genlayer-js | npm `2.2.0` (`87ddb68`) | `deployContract({code: string \| Uint8Array, …})`; `makeCalldataObject` puts the method under `""` |
| genlayer CLI | npm `0.40.3` (`3396474`) | `src/commands/contracts/deploy.ts:27-31` and `dist/index.js:62843-62847`: `fs.readFileSync(contractPath, "utf-8")`; the CLI is fee-aware (estimate sent when no fee flags) |
| genlayer-test | PyPI `0.30.2` (`aa8f27f`) | `gltest/direct/loader.py`: contracts are loaded with `importlib.util.spec_from_file_location` |
| GenVM Python runner (studionet's v0.2 line) | `py-genlayer:1jb45aa8…09h6` (the hash the kit's known-good contract pins) | `gl/genvm_contracts.py:43-51` at `v0.2.16`: contract-to-contract calls send the method under `"method"` |

## 3. Toolchain (declared deviation from the guide)

The guide says to install the target with `rustup target add wasm32-wasip1`. In this sandbox `static.rust-lang.org` is refused by the network proxy (tried; the error is kept in `data/toolchain.json`). The builds use Ubuntu 24.04's matched packages instead: `rustc-1.97`, `cargo-1.97`, `libstd-rust-1.97-dev-wasm32` (1.97.1, noble-updates). That is a stable Rust toolchain with the `wasm32-wasip1` standard library from the same compiler build, which is what the guide asks for; only the installer differs. Crates come from crates.io (`static.crates.io` is reachable). Every other command is the guide's, verbatim.

## 4. Artifacts (all in `contracts/`, frozen now)

| ID | Source | Built with |
|:--|:--|:--|
| G | `hello-genlayer/` — the guide's `Cargo.toml` and `src/main.rs`, extracted byte-for-byte from the code blocks | `cargo build --release --target wasm32-wasip1` |
| R | `hello-renamed/` — G with `"greet"` → `"salute"` in the method check (one line) | same |
| K | `hello-keytolerant/` — G plus a 12-line `parse_call` that also reads the method from the key `""` | same |
| F | `float-probe/` — K's parsing; methods `float_bits` (one `u64 → f64` conversion, one `f64` multiply, `to_bits`) and `int_twin` (the same arithmetic in integers) | same |
| E1-E3 | `genlayer_sdk` 0.0.2 examples `storage_dyn_array`, `storage_root`, `fetch_webpage`, built inside the unpacked crate | `cargo build --release --example <name> --target wasm32-wasip1` (the crate README's command with `--release`) |
| T | G with its last 100 bytes cut | derived by script |
| V1, V2 | G with one custom section `genvm.version` appended, content `v0.2.16` (V1) and `v99.0.0` (V2) | derived by script |
| PK | `py/known_good.py` — the kit's known-good Python contract (`time-to-first-contract/routes/blocks/NC1_hello.py`, unchanged) | — |
| PC | `py/caller.py` — Python view `greet_via(target, name)` that returns `gl.get_contract_at(Address(target)).view().greet(name)` | — |

Fallback rule, fixed now: if G is rejected by studionet at load time for a Wasm-feature reason (validation error), one extra build M of the same source is made with `RUSTFLAGS="-C target-cpu=mvp -C target-feature=+bulk-memory,+mutable-globals,+sign-ext,+multivalue"`, deployed once through route PY, and, if it loads, M's flags are used for every later Rust artifact. G's own result stays in the table as the guide's result.

## 5. Offline steps (before any studionet request)

1. Build G twice from clean `target/` directories; record both sha256 (reproducibility).
2. Build R, K, F, E1-E3; derive T, V1, V2.
3. For each artifact: `wasm-tools validate` with default features, with GenVM `v0.2.16`'s feature set (no reference types, no saturating float-to-int, no SIMD) and with `abb71bf`'s; list imports, exports and custom sections with `wasm-tools print`/`objdump` and, independently, with the stdlib Wasm reader in `verify.py`; check that every `genlayer_sdk` import is one of GenVM's 5 host functions (`storage_read`, `storage_write`, `get_balance`, `get_self_balance`, `gl_call`) and every other import is from `wasi_snapshot_preview1`.
4. Route DM (Direct Mode): `gltest.direct` `deploy_contract` on `hello-genlayer.wasm` (genlayer-test 0.30.2, its own venv), then the documented call. No network.
5. CLI byte check (offline half of H2): what `readFileSync(path, "utf-8")` followed by the CLI's encoding does to G's bytes.

## 6. Routes on studionet

Every request from every tool goes through one local recording proxy (`scripts/rpcproxy.py`) that forwards to `https://studio.genlayer.com/api` and appends one line per request to `data/requests.jsonl`. One test key, role `rce2e-runner` in `~/.config/glkit/keys.json`, created under the lock like the kit's other roles, never printed. Fees: `estimate_transaction_fees()` (py), `estimateTransactionFees()` (js), the CLI's own default estimate. Transactions are polled by `eth_getTransactionByHash` 30 s after sending and then every 30 s.

| Route | Deploy | Call |
|:--|:--|:--|
| PY | genlayer-py 0.20.0rc1 `client.deploy_contract(code=<bytes of G>, args=[], fees=…)` | `client.read_contract(address, "greet", ["Ada"])` |
| JS | genlayer-js 2.2.0 `client.deployContract({code: new Uint8Array(<bytes of G>), args: [], fees})` | `client.readContract({address, functionName: "greet", args: ["Ada"]})` |
| CLI | `genlayer deploy --contract hello-genlayer.wasm --rpc <proxy>` (account imported with `genlayer account import`, isolated HOME) | `genlayer call <address> greet --args Ada --rpc <proxy>` |
| DM | offline (section 5) | offline |
| RAW (diagnostic, not a documented route) | — | `gen_call` with calldata `{"method": "greet", "args": ["Ada"]}`, built with genlayer-py's own encoder, on each Rust contract that deployed |

Deployed code is read back with `gen_getContractCode` for the PY and CLI contracts and compared byte-for-byte with the file. The raw signed transactions of the PY and CLI deploys are kept (`data/rawtx/`, gzip) so the code bytes can be decoded from them offline as a second method.

Further transactions, all through route PY: K (then K's `greet` through PY and JS SDK reads), E1-E3 (each example does its work in `handle_main`, so its deploy is its call; its stdout and result are read from the transaction record), F (`float_bits("Ada")`, `int_twin("Ada")` by SDK read), V1, V2 (deploy, then RAW `greet`), the controls (section 8), and PC (deploy, then `greet_via(<PY contract>, "Ada")` by SDK read).

## 7. Predictions and hypotheses

Predictions (each is scored right or wrong in `RESULTS.md`):

| # | Prediction |
|:--|:--|
| O1 | G builds; two clean builds have the same sha256 |
| O2 | G has no `genvm.version` section; its imports are 5 or fewer `genlayer_sdk` functions, all in GenVM's list, plus `wasi_snapshot_preview1` |
| O3 | G validates with `abb71bf`'s features and fails with `v0.2.16`'s (reference types or saturating float-to-int in Rust 1.97's default `wasm32-wasip1` output) |
| O4 | Direct Mode cannot load a `.wasm` (error before any contract code runs) |
| O5 | The CLI's UTF-8 read changes G's bytes (invalid UTF-8 sequences become U+FFFD) |
| P1 | PY: G deploys and the deploy transaction is decided with a successful execution |
| P2 | PY: `read_contract("greet", ["Ada"])` does **not** return `"Hello, Ada!"`; it returns the guide's error `unknown method: ` with an empty name, because the SDK sends the method under `""` and the crate reads `"method"` |
| P3 | RAW on the PY contract returns `"Hello, Ada!"` |
| P4 | JS: same as P1-P3 |
| P5 | CLI: the deployed code differs from G (or the deploy fails); no `"Hello, Ada!"` from the CLI route |
| P6 | K through PY and JS SDK reads returns `"Hello, Ada!"` |
| P7 | E1 and E2 deploy with a successful execution; E3 (web fetch under leader/validator consensus) also succeeds |
| P8 | F: `float_bits` fails with an error containing `nondet_instruction`; `int_twin("Ada")` returns `"4"` |
| P9 | V2 (`v99.0.0`) is refused (deploy not successful). V1: no directional prediction |
| P10 | PC: `greet_via(<G address>, "Ada")` returns `"Hello, Ada!"` (the Python runner sends `"method"`) |

Hypotheses, judged exactly as stated:

- **H1** — The guide's contract deploys and returns `"Hello, Ada!"` on studionet through at least one SDK. *Supported* if on route PY or JS, G (or M under the fallback rule, which is then reported) is deployed with a successful execution and the SDK's own read of `greet("Ada")` returns exactly `"Hello, Ada!"`. *Not supported* otherwise. RAW and K results are reported next to it but do not count, because they are not the guide's contract called the documented way.
- **H2** — `genlayer deploy` fails or deploys corrupted code, because it reads the file as UTF-8. *Supported* if the CLI deploy is not decided with a successful execution, or the code studionet stores (`gen_getContractCode`, and independently the code decoded from the raw transaction) differs from G's bytes. *Refuted* if the stored code equals G byte for byte.
- **H3** — A Rust contract with a floating-point operation in deterministic code traps with `nondet_instruction`. *Supported* if `float_bits` fails with a message containing `nondet_instruction` while `int_twin` on the same contract returns `"4"`. *Refuted* if `float_bits` returns a value. Any other failure is *inconclusive* and reported as found.
- **H4** — A Wasm built without a `genvm.version` section runs, with no version pin recorded anywhere a builder can see. *Supported* if (a) G has no such section, (b) G runs on studionet (P1 and P3, or P1 and P2's guide error, which also proves the code ran), and (c) none of these places contain a GenVM version string (regex `v\d+\.\d+\.\d+`) or a key containing `version` or `executor` that names one: the deploy transaction record from `eth_getTransactionByHash`, the SDK and CLI outputs of the deploy, and the `gen_getContractCode` answer. *Not supported* if any of (a)-(c) fails.

## 8. Controls

- **NC1** (positive): PK deploys with args `["world"]`, `set_name("rce2e")` is written, `run()` returns `"Hello, rce2e"`: 1/1 required, on the same key and session. If it fails, studionet is unhealthy and the session is void.
- **NC2** (negative): T (truncated G) must be refused at deploy: not decided with a successful execution.
- **NC3** (negative): R deployed; RAW `greet("Ada")` must return the guide's own error `unknown method: greet`. With P3 this shows the `"Hello, Ada!"` comes from the guide's code path, not from something else answering.
- **NC4** (offline, `verify.py`): the cross-checks must fail on corrupted copies (a flipped byte in a raw transaction, a changed expected output, a planted `genvm.version` section, a changed hash).

## 9. Budget and stopping rules

- At most 150 logged requests for everything in this study (the 500/hour limit is shared), at most 20 transactions. The proxy refuses to forward request 151.
- If the projection runs short, items are dropped in this order: V1, V2, E3, JS-route reads of K, E1/E2. The H1-H4 cells and the controls are never dropped.
- A transaction that has a hash is never re-sent; it is only polled (up to 10 minutes).
- Rate-limit answers (HTTP 429 or `-32029`) wait 60 s and do not count as attempts.

## 10. Second method

Each headline number is computed twice: once by the run scripts and once by `verify.py`, which uses only the standard library and shares no code with them. `verify.py` re-reads `data/requests.jsonl` and the raw transactions, decodes RLP, the `addTransaction` ABI call and GenLayer calldata with its own code, re-parses every `.wasm` with its own section reader, and recomputes every table cell.

## 11. Deliverables

1. A continuation page, "Deploy and call your Rust contract", as a patch against `genlayer-docs` `a171ba9` (written from the results; not opened upstream).
2. A CI job (`ci/`) that builds the guide's code for `wasm32-wasip1`, runs `wasm-tools validate` and lists the module's imports against GenVM's host functions.
3. A one-line CLI fix (read as a `Buffer` when the file starts with `\0asm`) with a test, as a patch against `genlayer-cli` `3396474`, and a reproducer of the current behaviour.
4. A short note on version pinning for Rust contracts.

Nothing is filed upstream: no issues, no pull requests.
