#!/usr/bin/env bash
# Rebuild every table from the saved logs, re-hash, verify and test (offline, a few seconds).
#   ./run_all.sh            tables -> MANIFEST.json -> verify.py -> pytest
#   ./run_all.sh --rerun    first redo the whole replication (scripts/replicate.sh, ~45 min, no keys)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [[ "${1:-}" == "--rerun" ]]; then
  bash scripts/replicate.sh
  echo "copy \$WORK/logs/* into data/logs/ (same names) before continuing"; exit 0
fi
$PY scripts/parse_logs.py
$PY scripts/make_manifest.py
$PY verify.py
$PY -m pytest
