#!/usr/bin/env bash
# Build the Rust guide's own code and check the module against GenVM, so the docs test checks a build.
#   ci/check_rust_guide.sh <path to first-rust-contract.mdx>
# Needs: cargo with the wasm32-wasip1 target, wasm-tools, python3.
set -euo pipefail
MDX="${1:?path to first-rust-contract.mdx}"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
python3 "$HERE/extract_guide_code.py" "$MDX" "$WORK/hello-genlayer"
( cd "$WORK/hello-genlayer" && cargo build --release --target wasm32-wasip1 )
WASM="$WORK/hello-genlayer/target/wasm32-wasip1/release/hello-genlayer.wasm"
sha256sum "$WASM"
# Feature set of GenVM's current executor (executor/src/rt/supervisor/{mod,compilation}.rs at abb71bf).
# Floats validate; GenVM traps on them at run time in deterministic code.
FEATURES="mvp,mutable-global,sign-extension,multi-value,bulk-memory,tail-call,floats,reference-types,saturating-float-to-int,simd"
wasm-tools validate --features="$FEATURES" "$WASM"
echo "OK: valid for GenVM's feature set"
wasm-tools print --skeleton "$WASM" | python3 "$HERE/check_imports.py"
