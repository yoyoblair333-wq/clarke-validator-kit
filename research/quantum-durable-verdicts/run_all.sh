#!/usr/bin/env bash
# Rebuild every derived file from saved data, re-hash, verify, test (offline, about 10 s).
#   ./run_all.sh            [pyhsslms cross-check] -> inventory + CBOM -> bundles + summary -> MANIFEST -> verify.py -> pytest
#   ./run_all.sh --bench    also re-run the benchmarks (needs dilithium-py and slh-dsa; see scripts/bench.py)
#   ./run_all.sh --live     first run / resume the studionet transactions and fetch results
#                           (needs /tmp/glv/bin/python with genlayer-py 0.19.x; sends at most 45 tx)
# The pyhsslms cross-check runs when pyhsslms is importable (pip install --target DIR pyhsslms==2.0.1,
# then PYTHONPATH=DIR); otherwise its saved result in data/pyhsslms_crosscheck.json is used.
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
if $PY -c "import pyhsslms" 2>/dev/null; then
  $PY scripts/crosscheck_pyhsslms.py
fi
$PY -I scripts/build_inventory.py
$PY scripts/analyze.py > /dev/null
$PY scripts/make_manifest.py
$PY verify.py
$PY -m pytest
