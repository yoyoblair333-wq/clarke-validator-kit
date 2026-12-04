#!/usr/bin/env bash
# Reproduce the study.
#   ./run_all.sh            from the saved crawl and probe log: scan, observe, analyse, chart, test (~2 min)
#   ./run_all.sh --probe    first run the live studionet probe (<= 57 transactions, about an hour)
# Needs the determinism-replay crawl in $RAW_DIR (default /tmp/determinism-raw); see README "Reproduce".
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY scripts/build_corpus.py
$PY -m webdeps.pipeline
if [[ "${1:-}" == "--probe" ]]; then
  (cd scripts && $PY probe_live.py)
fi
$PY -m webdeps.analysis
$PY -m webdeps.charts
$PY -m pytest
