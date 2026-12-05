#!/usr/bin/env bash
# Replays the amd64-linux test cell of genvm-manager's release job
# (support/ci/pipelines/release.py, _cell_amd64_linux) against the published
# release tarballs, without nix, the way the same file's arm64-macos cell
# installs genvm-tool (a venv + `pip install ./support/tools/genvm-tool`).
#
# usage: run_release.sh <tag> <genvm-manager checkout at that tag, submodules in> <dir with the two tarballs> <out dir> <venv dir>
# Every step's exit code is recorded in <out>/steps.tsv; nothing here stops on a failing step.
set -u
TAG=$1; GM=$2; DL=$3; OUT=$4; VENV=$5
mkdir -p "$OUT"
cd "$GM" || exit 2
step() { # name, then argv
	local name=$1; shift
	local t0=$(date +%s)
	"$@" > "$OUT/$name.log" 2>&1
	local rc=$?
	printf '%s\t%s\t%s\n' "$name" "$rc" "$(( $(date +%s) - t0 ))" >> "$OUT/steps.tsv"
	return 0
}
: > "$OUT/steps.tsv"
printf 'tag\t%s\ncommit\t%s\n' "$TAG" "$(git rev-parse HEAD)" > "$OUT/meta.tsv"
git submodule status >> "$OUT/meta.tsv"
sha256sum "$DL"/*.tar.xz > "$OUT/artifacts.sha256"

# Materialize artifacts (incl_release_build_test_cell_test.yaml): every tarball onto build/out
rm -rf build/out && mkdir -p build/out
for a in "$DL"/*.tar.xz; do tar -xf "$a" -C build/out --no-same-owner || echo "extract failed: $a" >> "$OUT/steps.tsv"; done
du -sb build/out > "$OUT/unpacked_bytes.txt"

# Cell steps, in order
step post_install ./build/out/bin/genvm-post-install --precompile=true
step smoke timeout 5 ./build/out/bin/genvm-modules llm --allow-empty-backends --config ./build/out/config/genvm-module-llm.yaml
source "$VENV/bin/activate"
step configure genvm-tool configure
step stable_tests genvm-tool test run --ci --filter-tag "$(cat tests/presets/release.txt)" --junit-xml "$OUT/junit.xml"
cp -f build/test-artifacts/continue* "$OUT/" 2>/dev/null || true
echo done >> "$OUT/steps.tsv"
