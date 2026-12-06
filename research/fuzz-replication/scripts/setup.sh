#!/usr/bin/env bash
# Prepare a clean, pinned checkout for scripts/run_fuzz.py: clone genvm-manager at the
# pinned commit, check out the v0.4.x executor submodule, materialise the vendored
# third-party trees (wasmtime + wasm-tools, each with the patches the project ships),
# and install the two cargo-afl versions that match the runtimes the sources pin.
#
#   WORK=/some/scratch bash scripts/setup.sh
#
# Needs: git, cargo/rustc, network access to github.com + crates.io. Everything after
# this runs offline. Prints the MANAGER_ROOT to hand to run_fuzz.py.
set -euo pipefail

WORK="${WORK:-$(pwd)/w79-src}"
MGR_COMMIT=81ffbf0
EXEC_SUBMODULE=executors/v0.4.x
mkdir -p "$WORK"; cd "$WORK"

echo "== clone genvm-manager @ $MGR_COMMIT =="
[ -d genvm-manager/.git ] || git clone https://github.com/genlayerlabs/genvm-manager.git
cd genvm-manager
git checkout "$MGR_COMMIT"
echo "== check out executor submodule (v0.4.x -> 15d0f1c) =="
git submodule update --init "$EXEC_SUBMODULE"

echo "== materialise vendored third-party (wasmtime, wasm-tools) =="
# Reads the commits and ordered patch list from the executor's own
# .git-third-party/manifest.json and applies them exactly as the shipped tool does.
python3 - "$EXEC_SUBMODULE" <<'PY'
import json, os, subprocess, sys, pathlib
sub = sys.argv[1]
root = pathlib.Path(sub)
man = json.load(open(root / ".git-third-party/manifest.json"))
pbase = root / ".git-third-party/patches"
env = dict(os.environ, GIT_AUTHOR_NAME="build", GIT_AUTHOR_EMAIL="build@local",
           GIT_COMMITTER_NAME="build", GIT_COMMITTER_EMAIL="build@local")
for rel, info in man["repos"].items():
    dest = root / rel
    print("  ", rel, info["commit"][:10])
    if dest.exists():
        import shutil; shutil.rmtree(dest)
    dest.mkdir(parents=True)
    g = lambda *a: subprocess.run(["git", "-C", str(dest), *a], check=True, env=env)
    g("init", "-q")
    g("fetch", "-q", "--depth", "1", info["url"], info["commit"])
    g("checkout", "-q", "FETCH_HEAD")
    for p in info.get("patches", []):
        g("am", "-q", str((pbase / rel / p).resolve()))
PY

echo "== install matching cargo-afl versions =="
# executor + SDK pin afl runtime 0.15.18 ; manager pins 0.18.0
cargo install cargo-afl --version '=0.15.24' --root "$WORK/afl015"
cargo install cargo-afl --version '>=0.18.0, <0.19.0' --root "$WORK/afl018"
# Build 0.18's AFL++ runtime in its own data dir: the default shared dir
# (~/.local/share/afl.rs/AFLplusplus) is reused across cargo-afl versions and a
# leftover source file from another version breaks its make step.
mkdir -p "$WORK/xdg018"
XDG_DATA_HOME="$WORK/xdg018" "$WORK/afl018/bin/cargo-afl" afl config --build

echo
echo "DONE. Now run, from a clean shell:"
echo "  MANAGER_ROOT=$WORK/genvm-manager \\"
echo "  AFL_EXEC=$WORK/afl015/bin/cargo-afl AFL_MGR=$WORK/afl018/bin/cargo-afl \\"
echo "  MGR_XDG=$WORK/xdg018 \\"
echo "  python3 scripts/run_fuzz.py"
