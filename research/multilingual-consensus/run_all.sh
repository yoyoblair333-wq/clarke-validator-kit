#!/usr/bin/env bash
# Reproduce multilingual-consensus.
#   ./run_all.sh            lint, re-analyse the shipped receipts, redraw charts, verify, manifest, tests
#   LIVE=1 ./run_all.sh     send the transactions to studionet first (resumable; under 140 tx;
#                           throw-away keys in ${GLKIT_KEYS:-~/.config/glkit/keys.json}, roles mlc-0..2)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}          # analysis + tests
GLPY=${GLPY:-python3}      # needs genlayer-py 0.19.2 (live run, collect)
genvm-lint check contracts/mlc_judge.py
if [ "${LIVE:-0}" = "1" ]; then
  $GLPY scripts/run.py --phase main
  $GLPY scripts/run.py --phase repeat,translate
  $GLPY scripts/run.py --phase repeat2
  $GLPY scripts/run.py --phase followup
  $GLPY scripts/collect.py
fi
$PY -m mlc.analyze
$PY -m mlc.charts
$PY -I verify.py
$PY -m mlc.manifest
$PY -m pytest
