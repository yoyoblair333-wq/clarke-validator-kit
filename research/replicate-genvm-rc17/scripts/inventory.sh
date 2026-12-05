#!/usr/bin/env bash
# Inventory for the F1 and F5 re-checks: every test the runner knows with its
# tags, and the release-filter plan with the filter placed after and before the
# subcommand.
#
# usage: inventory.sh <genvm-manager checkout> <out dir> <venv dir>
set -u
GM=$1; OUT=$2; VENV=$3
mkdir -p "$OUT"
cd "$GM" || exit 2
source "$VENV/bin/activate"
FILTER="$(cat tests/presets/release.txt)"
genvm-tool test show test > "$OUT/show_test_all.txt" 2>&1; echo "show_test_all $?" >> "$OUT/inventory.tsv"
genvm-tool test show plan --filter-tag "$FILTER" > "$OUT/plan_filter_after.txt" 2>&1; echo "plan_filter_after $?" >> "$OUT/inventory.tsv"
genvm-tool test --filter-tag "$FILTER" show plan > "$OUT/plan_filter_before.txt" 2>&1; echo "plan_filter_before $?" >> "$OUT/inventory.tsv"
grep -rn -- '--filter-tag\|test run\|presets/' support/ci .github/workflows > "$OUT/ci_preset_refs.txt" 2>&1
