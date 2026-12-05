# Version pinning for Rust contracts (short note)

A Python contract pins its runner in its first comment line (`# v0.2.x` or a `Depends` hash), and Studio uses that line to pick the GenVM executor (`backend/node/genvm/executor_selection.py`, Studio `v0.123.6`). A Rust contract is a bare Wasm module with no comment line, so none of that applies.

What GenVM does instead (`executor/src/runners/parse.rs`): it looks for a custom section named `genvm.version`. If there is none, it logs a warning and uses a default (`v0.1.0` at `v0.2.16`; the current major at `abb71bf`).

What studionet did on 5 December 2026:

- The guide's module has no `genvm.version` section, and it deployed and ran.
- The same module with `genvm.version = v99.0.0` also deployed and ran, and so did one with `v0.2.16`. The section changed nothing a builder can see.
- No transaction field, SDK return value or CLI output names the GenVM version that ran the contract.
- Studio's executor selector reads only text headers, so every Wasm goes to the newest executor line. A module that depends on an older line's behaviour has no way to ask for it.

What a builder can do today:

1. Pin the crate exactly (`genlayer_sdk = "=0.0.2"`, as the guide does) and record the toolchain (`rustc -V`) next to the `.wasm`.
2. Keep the module's sha256 and compare it with `gen_getContractCode` after deploying.
3. Re-run a smoke call after Studio upgrades, because the executor can change under a deployed contract without notice.

What would make pinning real: Studio routing Wasm by its `genvm.version` section (or rejecting a version it cannot serve), and the transaction record naming the executor that ran it.
