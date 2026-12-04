#!/usr/bin/env bash
# Reproduce everything from the saved data (no network): about 2 minutes.
#   ./run_all.sh            analysis, charts, tests
#   ./run_all.sh --refetch  first re-read the receipts and validator list from studionet
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [[ "${1:-}" == "--refetch" ]]; then
  $PY scripts/find_tx_hashes.py
  curl -sf https://studio.genlayer.com/api -H 'content-type: application/json' \
    -d '{"jsonrpc":"2.0","id":1,"method":"sim_getAllValidators","params":[]}' > data/studionet_validators_raw.json
  $PY scripts/fetch_receipts.py
fi
$PY -m monoculture.experiments
$PY -m monoculture.charts
$PY -m pytest
