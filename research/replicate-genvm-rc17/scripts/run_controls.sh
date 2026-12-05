#!/usr/bin/env bash
# Negative controls and the repeated cross-major runs, on an install that
# run_release.sh has already materialized and post-installed.
#
# usage: run_controls.sh <genvm-manager checkout> <out dir> <venv dir>
set -u
GM=$1; OUT=$2; VENV=$3
mkdir -p "$OUT"
cd "$GM" || exit 2
source "$VENV/bin/activate"
FILTER="$(cat tests/presets/release.txt)"
CASE_DIR=executors/v0.4.x/tests/integration/nasty-determinism/hash_random
CASE_RE='^executors/v0.4.x/tests/integration/nasty-determinism/hash_random/'
: > "$OUT/controls.tsv"
rec() { printf '%s\t%s\n' "$1" "$2" >> "$OUT/controls.tsv"; }

# H3 / NC3: the two cross-major suites, three times, keeping each run's artifacts
for i in 1 2 3; do
	rm -rf build/test-artifacts/cases/tests/system/cross-major build/test-artifacts/cases/tests/system/cross-major-observability
	genvm-tool test run --ci --filter-tag "$FILTER" --filter-name '^tests/system/cross-major' \
		--junit-xml "$OUT/xm_run$i.junit.xml" > "$OUT/xm_run$i.log" 2>&1
	rec "xm_run$i" $?
	mkdir -p "$OUT/xm_run$i"
	( cd build/test-artifacts/cases && find tests/system -path '*cross-major*' \( -name hash -o -name semantics.txt -o -name stdout.txt \) -print0 \
		| xargs -0 -r tar -cf - ) | tar -xf - -C "$OUT/xm_run$i" 2>/dev/null
done

# NC1: an expected-output file edited so the case must fail
printf 'negative-control\n' >> "$CASE_DIR/hash_random.0.stdout"
genvm-tool test run --ci --filter-tag "$FILTER" --filter-name "$CASE_RE" --junit-xml "$OUT/nc1.junit.xml" > "$OUT/nc1.log" 2>&1
rec nc1_exit $?
git -C executors/v0.4.x checkout -- tests/integration/nasty-determinism/hash_random/hash_random.0.stdout
rec nc1_restored "$(git -C executors/v0.4.x status --porcelain | wc -l)"

# NC2: a committed golden hash removed; is the run failed, or is the file written back?
cp "$CASE_DIR/hash_random.0.hash" "$OUT/nc2_original.hash"
rm "$CASE_DIR/hash_random.0.hash"
genvm-tool test run --ci --filter-tag "$FILTER" --filter-name "$CASE_RE" --junit-xml "$OUT/nc2.junit.xml" > "$OUT/nc2.log" 2>&1
rec nc2_exit $?
if [ -f "$CASE_DIR/hash_random.0.hash" ]; then
	cp "$CASE_DIR/hash_random.0.hash" "$OUT/nc2_rewritten.hash"; rec nc2_file_written 1
else rec nc2_file_written 0; fi
git -C executors/v0.4.x checkout -- tests/integration/nasty-determinism/hash_random/hash_random.0.hash
rec nc2_restored "$(git -C executors/v0.4.x status --porcelain | wc -l)"
echo done >> "$OUT/controls.tsv"
