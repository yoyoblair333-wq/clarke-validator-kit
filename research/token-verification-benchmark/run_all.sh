#!/usr/bin/env bash
# Reproduce the benchmark.
#   ./run_all.sh          rebuild cases and contract, score the saved live run, charts, evidence page, tests
#   ./run_all.sh --live   first re-run the studionet benchmark (<= 80 transactions, about an hour; resumable)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY scripts/build_cases.py
$PY build.py
genvm-lint check contracts/token_verifier.py
if [[ "${1:-}" == "--live" ]]; then
  ${LIVE_PYTHON:-$PY} scripts/live_run.py
fi
$PY scripts/analyse.py > /dev/null
$PY scripts/charts.py
$PY scripts/evidence.py
$PY -m pytest
