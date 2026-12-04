#!/usr/bin/env bash
# Rebuild every derived file from saved data, re-hash, verify, test (offline, about 10 s).
#   ./run_all.sh            inventory + CBOM -> bundles + summary -> MANIFEST -> verify.py -> pytest
#   ./run_all.sh --bench    also re-run the benchmarks (needs dilithium-py and slh-dsa; see scripts/bench.py)
#   ./run_all.sh --live     first run / resume the studionet transactions and fetch results
#                           (needs /tmp/glv/bin/python with genlayer-py 0.19.x; sends at most 100 tx)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
GLPY=${GLPY:-/tmp/glv/bin/python}
if [[ "${1:-}" == "--live" ]]; then
  $GLPY scripts/run_studionet.py
  $GLPY scripts/fetch_results.py
fi
if [[ "${1:-}" == "--bench" ]]; then
  $PY scripts/bench.py
fi
$PY -I scripts/build_inventory.py
$PY scripts/analyze.py > /dev/null
$PY scripts/make_manifest.py
$PY verify.py
$PY -m pytest
