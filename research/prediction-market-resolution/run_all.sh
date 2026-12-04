#!/usr/bin/env bash
# Reproduce the study.
#   ./run_all.sh           offline, from the saved run log and transactions: analyse, chart, evidence, test
#   ./run_all.sh --live    first rebuild the contract and question set and run the studionet pass
#                          (resumable; <= 80 transactions in all), then re-read every transaction
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [[ "${1:-}" == "--live" ]]; then
  $PY build.py
  $PY scripts/build_dataset.py
  $PY scripts/run_live.py --senders 3
  $PY scripts/run_live.py --senders 3 --only d01,d02,d03,d04,d05,d06,d07,d08,d09,d10,c01,c02,c03 --repeat r2
  $PY scripts/refresh.py
fi
$PY -m pmr.analysis
$PY -m pmr.charts
$PY scripts/live_evidence.py
$PY -m pytest
