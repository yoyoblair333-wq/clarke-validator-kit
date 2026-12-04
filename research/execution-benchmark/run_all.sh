#!/usr/bin/env bash
# Reproduce the execution benchmark. Needs genlayer-py >= 0.19 (live run, collect) and
# genlayer-test 0.29.2 + genvm-linter 0.11.0 + matplotlib (checks, charts).
# Live transactions use throw-away keys kept in ${GLKIT_KEYS:-~/.config/glkit/keys.json}.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}          # genlayer-test, matplotlib
GLPY=${GLPY:-python3}      # genlayer-py >= 0.19
genvm-lint check contracts/exec_bench.py
$PY -m pytest
if [ "${LIVE:-0}" = "1" ]; then
  # Appends to data/runs.jsonl; resumable. Move the shipped data/ aside for a fresh sample.
  $GLPY scripts/run_bench.py
  $GLPY scripts/collect.py --wait   # fetch FINALIZED transactions -> data/transactions.jsonl.gz, data/metrics.jsonl
fi
$PY scripts/analyze.py      # data/summary.json, data/summary.md
$PY scripts/charts.py       # charts/*.png
$PY scripts/evidence.py     # docs/LIVE_EVIDENCE.md, data/tx_hashes.csv
