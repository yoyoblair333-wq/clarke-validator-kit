#!/usr/bin/env bash
# Reproduce everything from saved data (no network): under a minute.
#   ./run_all.sh           analysis, charts, tests
#   ./run_all.sh --quick   fewer Monte Carlo draws for the round-level tests
# To add round-level Bradbury data, run collector/index.html in a browser and save its JSON file
# into data/collected/ first; the analysis picks it up automatically.
# To refresh the studionet control: python3 scripts/fetch_studionet.py data/studionet_hashes.txt data/studionet_rounds.jsonl.gz
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -m reveal.run ${1:-}
$PY -m reveal.charts
$PY -m pytest
