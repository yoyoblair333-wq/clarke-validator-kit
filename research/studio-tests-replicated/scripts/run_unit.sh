#!/usr/bin/env bash
# CI command (unit-tests-pr.yml:64-65): pytest tests/unit --cov=backend --cov-report=xml --cov-branch -n auto
# Added only: --junitxml (and -p no:cacheprovider so runs do not share a cache). Usage: run_unit.sh LABEL [extra pytest args]
set -uo pipefail
source "$(dirname "$0")/env.sh"
L="$1"; shift
mkdir -p "$DATA/unit"
cd "$STUDIO"
"$VUNIT/bin/pytest" tests/unit --cov=backend --cov-report=xml:/tmp/w71/cov-unit-$L.xml --cov-branch -n auto \
  -p no:cacheprovider --junitxml="$DATA/unit/$L.xml" "$@" > "$DATA/unit/$L.log" 2>&1
echo "exit $?" >> "$DATA/unit/$L.log"; tail -3 "$DATA/unit/$L.log"
