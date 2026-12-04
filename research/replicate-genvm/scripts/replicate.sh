#!/usr/bin/env bash
# Full replication of the GenVM v0.3.0-rc7 test suites, as run for this study (about 45 minutes
# on 2 CPUs, plus about 15 GB of disk for the Python SDK's CUDA wheels and the Rust targets).
# Everything is cloned and built under $WORK (default /tmp/rgv-work), never inside this kit.
# It needs no API keys and sends no transactions. Logs land in $WORK/logs; copy them to
# data/logs/ (names as in MANIFEST.json) and run ../run_all.sh to rebuild the tables.
#
# Needs: git, curl, python3.12 (+ any newer 3.12.x for step 4), poetry, ruby, wabt (wat2wasm),
# cargo/rustc. Steps that need network access this sandbox did not have are marked NEEDS-NET.
set -u
WORK=${WORK:-/tmp/rgv-work}
HERE=$(cd "$(dirname "$0")" && pwd)
TAG=v0.3.0-rc7
REL=https://github.com/genlayerlabs/genvm/releases/download/$TAG
mkdir -p "$WORK/logs" "$WORK/rel"
G=$WORK/genvm
LOG=$WORK/logs

# 1. Source at the pinned tag (b84d5b83b54a90ae40070636f285b8e0321abfbe).
[ -d "$G" ] || git clone -q https://github.com/genlayerlabs/genvm.git "$G"
git -C "$G" checkout -q "$TAG"
git -C "$G" submodule update --init --recursive --depth 1

# 2. Release artifacts, assembled the way .github/workflows/release.yaml (test-linux-amd64) does.
for a in genvm-linux-amd64.tar.xz genvm-linux-amd64-executor.tar.xz genvm-runners-all.tar.xz; do
	[ -f "$WORK/rel/$a" ] || curl -sSL -o "$WORK/rel/$a" "$REL/$a"
done
(cd "$WORK/rel" && sha256sum genvm-linux-amd64.tar.xz genvm-linux-amd64-executor.tar.xz genvm-runners-all.tar.xz) > "$LOG/release_artifacts.sha256"
rm -rf "$G/build" && mkdir -p "$G/build/out"
for a in genvm-linux-amd64.tar.xz genvm-runners-all.tar.xz genvm-linux-amd64-executor.tar.xz; do
	tar -C "$G/build/out" -xf "$WORK/rel/$a" --no-same-owner
done

# 3. post-install exactly as the release job, then a second time (idempotency check).
cd "$G"
sha256sum build/out/executor/$TAG/bin/genvm > "$LOG/genvm_bin_sha_before_after_run1.txt"
(./build/out/bin/post-install.py --error-on-missing-executor=false --default-download=false; echo "EXIT $?") > "$LOG/post_install_run1.log" 2>&1
sha256sum build/out/executor/$TAG/bin/genvm >> "$LOG/genvm_bin_sha_before_after_run1.txt"
gzip -9f "$LOG/post_install_run1.log"
(./build/out/bin/post-install.py --error-on-missing-executor=false --default-download=false; echo "EXIT $?") > "$LOG/post_install_run2.log" 2>&1

# 4. Module start-up checks: the release job's smoke step, then four more without keys.
(timeout 5 ./build/out/bin/genvm-modules llm --allow-empty-backends --config ./build/out/config/genvm-module-llm.yaml; echo "rc=$?") > "$LOG/smoke_llm_release_step.log" 2>&1
"$HERE/module_selfcheck.sh" "$G/build/out" > "$LOG/module_selfcheck.log" 2>&1

# 5. Python SDK suite (runners/genlayer-py-std) as support/ci/pipelines/src/test-python.sh runs it.
#    NEEDS-NET: huggingface.co for the three embeddings test files.
cd "$G/runners/genlayer-py-std"
export POETRY_VIRTUALENVS_IN_PROJECT=true
poetry env use "${PY3123:-/usr/bin/python3.12}" >/dev/null
poetry install --with dev > "$LOG/py_install.log" 2>&1
(poetry run -- pytest -p no:cacheprovider --junitxml="$LOG/py_std_3.12.3.junit.xml"; echo "EXIT $?") > "$LOG/py_std_3.12.3.log" 2>&1
(poetry run -- pytest -p no:cacheprovider --continue-on-collection-errors --junitxml="$LOG/py_std_3.12.3_continue.junit.xml"; echo "EXIT $?") > "$LOG/py_std_3.12.3_continue.log" 2>&1
#    Same installed packages under a newer 3.12 patch release (wheels are ABI-compatible within 3.12).
P2=${PY312NEW:-$(ls ~/.local/share/uv/python/cpython-3.12*/bin/python3.12 2>/dev/null | head -1)}
SP=$PWD/.venv/lib/python3.12/site-packages
(PYTHONPATH=$SP:$PWD/src:$PWD/src-emb "$P2" -m pytest -p no:cacheprovider --junitxml="$LOG/py_std_3.12.13.junit.xml"; echo "EXIT $?") > "$LOG/py_std_3.12.13.log" 2>&1
(PYTHONPATH=$SP:$PWD/src:$PWD/src-emb "$P2" -m pytest -p no:cacheprovider --continue-on-collection-errors --junitxml="$LOG/py_std_3.12.13_continue.junit.xml"; echo "EXIT $?") > "$LOG/py_std_3.12.13_continue.log" 2>&1
for p in "${PY3123:-/usr/bin/python3.12}" "$P2" python3.13; do "$p" -I "$HERE/pep695_repro.py"; done > "$LOG/pep695_repro.txt" 2>&1

# 6. ya-test-runner: inventory, plans (filter placement), release preset.
cd "$G"
python3.12 -m venv "$WORK/yavenv" && "$WORK/yavenv/bin/pip" -q install ./tools/ya-test-runner
YA="$WORK/yavenv/bin/ya-test-runner"
"$YA" show test > "$LOG/inventory_show_test.txt" 2>&1
"$YA" --filter-tag "$(cat tests/presets/release.txt)" show plan > "$LOG/plan_filter_before_run.txt" 2>&1
"$YA" show plan --filter-tag "$(cat tests/presets/release.txt)" > "$LOG/plan_filter_after_run.txt" 2>&1
"$YA" show plan > "$LOG/plan_no_filter.txt" 2>&1
export YA_BIN="$YA"
"$HERE/run_release_preset.sh" "$LOG/release_preset.log" --filter-tag "$(cat tests/presets/release.txt)"
gzip -9f "$LOG/release_preset.log.manager.log" && mv "$LOG/release_preset.log.manager.log.gz" "$LOG/release_preset_manager.log.gz"
#    The one release failure that is not a missing download: the oom exploit test.
for i in 1 2 3; do "$HERE/run_release_preset.sh" "$LOG/oom_parallel_rerun_$i.log" --filter-tag "$(cat tests/presets/release.txt)" --filter-name 'exploits/oom'; done
for s in 0s 0v; do "$HERE/run_release_preset.sh" "$LOG/oom_serial_$s.log" --filter-tag "$(cat tests/presets/release.txt)" --filter-name "exploits/oom.jsonnet/$s\$"; done
#    Every tier (no filter). Tiers that need LLM keys or the webdriver image fail here by design.
"$HERE/run_release_preset.sh" "$LOG/full_suite_unfiltered.log"
gzip -9f "$LOG/full_suite_unfiltered.log"

# 7. The permits test (in no CI preset): unmodified, then the signature check.
"$HERE/run_release_preset.sh" "$LOG/permits_isolated.log" --filter-name 'stable/permits$'
YA_PRE="--log-level debug" "$HERE/run_release_preset.sh" "$LOG/permits_isolated_debug.log" --filter-name 'stable/permits$'
PYTHONPATH=tests/runner:runners/genlayer-py-std/src "$WORK/yavenv/bin/python" "$HERE/permits_signature_check.py" "$G" > "$LOG/permits_signature_check.txt"

# 8. GenVM modules Rust tests. The nix shell normally sets LSQLITE3_SRC; NEEDS-NET (cache.nixos.org).
#    Instead link the liblsqlite3_bundle.a that the release tarball ships (LSQLITE3_PREBUILT path in build.rs).
mkdir -p "$WORK/lsq" && cp build/out/lib/liblsqlite3_bundle.a "$WORK/lsq/"
cd modules/implementation
(env LSQLITE3_PREBUILT=1 RUSTFLAGS="-L native=$WORK/lsq" CARGO_TARGET_DIR="$WORK/target" cargo test --features vendored-lua --no-fail-fast --lib --tests; echo "EXIT $?") > "$LOG/modules_cargo_test.log" 2>&1
env LSQLITE3_PREBUILT=1 RUSTFLAGS="-L native=$WORK/lsq" CARGO_TARGET_DIR="$WORK/target" cargo test --features vendored-lua --test providers -- --nocapture > "$LOG/modules_providers_nocapture.log" 2>&1
cd "$G"

# 9. Probe-only: apply data/permits_probe_fix.diff to the throwaway clone, run the permits test, revert.
git apply "$HERE/../data/permits_probe_fix.diff"
"$HERE/run_release_preset.sh" "$LOG/permits_probe_step2_all_fields.log" --filter-name 'stable/permits$'
git checkout -q tests/runner/ya_test_runner_plugins/permits.py

# 10. The documented configure step (README "Debug build" step 5), then what the runs changed in the clone.
ruby ./configure.rb > "$LOG/configure.log" 2>&1
git status --short > "$LOG/git_status_after_runs.txt"
git diff executor/crates/sdk-rs/src/abi/consts.rs > "$LOG/configure_codegen_drift.diff"
echo "done: logs in $LOG"
