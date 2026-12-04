#!/usr/bin/env bash
# Reproduce everything from saved data (no network): about 4 minutes.
#   ./run_all.sh           analysis, charts, tests
#   ./run_all.sh --quick   smaller Monte Carlo (about 2 minutes), for a fast check
# To add round-level data, run collector/index.html in a browser and save its JSON file
# into data/collected/ first; the analysis picks it up automatically.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -m jury.run ${1:-}
$PY -m jury.charts
$PY -m pytest
