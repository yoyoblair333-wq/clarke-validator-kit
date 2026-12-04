#!/usr/bin/env bash
# Reproduce pq-verify-cost. Offline by default (lint, tests, analysis, independent check).
#   VECTORS=1 ./run_all.sh   also re-download the upstream test vectors (pinned commits,
#                            SHA-256 checked) and run all 870 cases + 24 signer cases
#   LIVE=1 ./run_all.sh      also send the plan to studionet (<= 100 tx, resumable) and collect
# Needs: genlayer-test 0.29.2 + genvm-linter 0.11.0 + pytest (checks); genlayer-py >= 0.19 (live).
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}             # genlayer-test, pytest
GLPY=${GLPY:-python3}         # genlayer-py >= 0.19 (live run only)
export PQCOST_SCRATCH=${PQCOST_SCRATCH:-/tmp/pqcost}
genvm-lint check contracts/pq_verify.py
$PY scripts/vendor.py --check
$PY -m pytest
if [ "${VECTORS:-0}" = "1" ]; then
  $PY scripts/vectors.py fetch
  $PY scripts/vectors.py full      # data/vector_results_full.json
fi
if [ "${LIVE:-0}" = "1" ]; then
  # Appends to data/raw/runs.jsonl; resumable. Move the shipped data/raw/runs.jsonl,
  # data/raw/deployment.json and data/raw/transactions.jsonl.gz aside for a fresh sample.
  $GLPY scripts/run_live.py --caps
  $GLPY scripts/run_live.py
  $GLPY scripts/collect.py --wait
fi
$PY scripts/analyze.py            # data/summary.json, data/summary.md
$PY scripts/manifest.py --check
$PY verify.py
