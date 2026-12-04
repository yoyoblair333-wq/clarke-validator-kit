#!/usr/bin/env bash
# Reproduce judge-bias-replication.
#   ./run_all.sh            lint, re-analyse the shipped receipts, redraw charts, verify, manifest, tests
#   LIVE=1 ./run_all.sh     send the transactions to studionet first (resumable; at most 95 tx;
#                           throw-away keys in ${GLKIT_KEYS:-~/.config/glkit/keys.json}, roles jbr-0, jbr-1)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}          # analysis + tests
GLPY=${GLPY:-python3}      # needs genlayer-py 0.19.x (live run, collect)
genvm-lint check contracts/bias_judge.py
if [ "${LIVE:-0}" = "1" ]; then
  $GLPY scripts/run.py
  $GLPY scripts/collect.py
fi
$PY -m jbr.analyze > /dev/null
$PY -m jbr.charts
$PY -I verify.py
$PY -m jbr.manifest
$PY -m pytest
