#!/usr/bin/env bash
# Rebuild everything offline from the shipped inputs and live receipts, then test and verify.
#   ./run_all.sh            offline (no network, no keys): build + tests + verify + manifest
#   ./run_all.sh --live     first re-run / resume the studionet measurements (<= 100 tx,
#                           needs /tmp/glv/bin/python with genlayer-py 0.19.x), then the above
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
GLPY=${GLPY:-/tmp/glv/bin/python}
if [[ "${1:-}" == "--live" ]]; then
  genvm-lint check contracts/od_probe.py
  "$GLPY" -u scripts/run_live.py --max-tx 95
  "$GLPY" -u scripts/collect.py
fi
"$PY" scripts/build.py > /dev/null
"$PY" -m pytest -q
"$PY" verify.py > /dev/null
"$PY" scripts/manifest.py
"$PY" verify.py
