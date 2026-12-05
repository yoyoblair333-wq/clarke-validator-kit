#!/usr/bin/env bash
# Offline builds (PREREGISTRATION.md section 5). Usage: scripts/build.sh <workdir>
# Builds every Rust artifact with the guide's command and writes wasm/ + data/builds.json.
# Toolchain: Ubuntu rustc-1.97 / cargo-1.97 with libstd-rust-1.97-dev-wasm32 (see data/toolchain.json).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${1:?workdir}"
export RUSTC=/usr/bin/rustc-1.97 CARGO=/usr/bin/cargo-1.97
export CARGO_HOME="$WORK/cargo-home"
export SOURCE_DATE_EPOCH=0
EXTRA_RUSTFLAGS="${EXTRA_RUSTFLAGS:-}"
mkdir -p "$WORK/b" "$HERE/wasm"
log="$WORK/build.log"; : > "$log"

build_dir() {  # <name> <src-dir> <tag>
  local name="$1" src="$2" tag="$3"; local d="$WORK/b/$tag"
  rm -rf "$d"; mkdir -p "$d"; cp -r "$src"/. "$d"/
  ( cd "$d" && RUSTFLAGS="$EXTRA_RUSTFLAGS" $CARGO build --release --target wasm32-wasip1 ) >>"$log" 2>&1
  echo "$d/target/wasm32-wasip1/release/$name.wasm"
}

# G twice, from clean directories (O1)
g1=$(build_dir hello-genlayer "$HERE/contracts/hello-genlayer" G1)
g2=$(build_dir hello-genlayer "$HERE/contracts/hello-genlayer" G2)
cp "$g1" "$HERE/wasm/G.wasm"; cp "$g2" "$WORK/G_second.wasm"
cp "$(build_dir hello-renamed "$HERE/contracts/hello-renamed" R)" "$HERE/wasm/R.wasm"
cp "$(build_dir hello-keytolerant "$HERE/contracts/hello-keytolerant" K)" "$HERE/wasm/K.wasm"
cp "$(build_dir float-probe "$HERE/contracts/float-probe" F)" "$HERE/wasm/F.wasm"

# crate examples, built inside the unpacked crate (README command, --release)
crate="$WORK/crate/genlayer_sdk-0.0.2"
for ex in storage_dyn_array storage_root fetch_webpage; do
  ( cd "$crate" && RUSTFLAGS="$EXTRA_RUSTFLAGS" $CARGO build --release --example "$ex" --target wasm32-wasip1 ) >>"$log" 2>&1
done
cp "$crate/target/wasm32-wasip1/release/examples/storage_dyn_array.wasm" "$HERE/wasm/E1.wasm"
cp "$crate/target/wasm32-wasip1/release/examples/storage_root.wasm" "$HERE/wasm/E2.wasm"
cp "$crate/target/wasm32-wasip1/release/examples/fetch_webpage.wasm" "$HERE/wasm/E3.wasm"

# derived artifacts (T, V1, V2): same code as verify.py re-derives
python3 -I "$HERE/scripts/derive.py" "$HERE/wasm"
sha256sum "$g1" "$g2" | tee -a "$log"
