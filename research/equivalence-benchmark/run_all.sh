#!/usr/bin/env bash
# Reproduce the equivalence-principle benchmark. Needs a venv with genlayer-py >= 0.19
# (for the live run) and genlayer-test 0.29.2 + genvm-linter 0.11.0 (for the checks).
# Live transactions use throw-away keys kept in ${GLKIT_KEYS:-~/.config/glkit/keys.json}.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}          # needs genlayer-test (tests)
GLPY=${GLPY:-python3}      # needs genlayer-py >= 0.19 (live run, collect)
genvm-lint check contracts/eq_bench.py
$PY -m pytest
if [ "${LIVE:-0}" = "1" ]; then
  # Writes to data/runs.jsonl and data/deployments.json; resumable. Move the shipped
  # data/ aside first if you want a fresh sample rather than adding to it.
  $GLPY scripts/run_bench.py --lanes 6 --reps 2
fi
$GLPY scripts/collect.py --wait       # fetch final transactions (data/tx/), write data/metrics.jsonl
$PY scripts/analyze.py              # data/summary.json + tables
