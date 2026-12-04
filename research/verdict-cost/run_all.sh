#!/usr/bin/env bash
# Reproduce everything from saved data (no network, no transactions): about 20 seconds.
#   ./run_all.sh            tables, charts, tests
#   ./run_all.sh --recount  first re-count tokens with o200k_base (needs node and: npm install gpt-tokenizer@2)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [[ "${1:-}" == "--recount" ]]; then
  $PY -m verdictcost.measure /tmp/verdict_cost_texts.json
  node scripts/count_tokens.js /tmp/verdict_cost_texts.json data/token_counts.json
fi
$PY -m verdictcost.report > /dev/null
$PY -m verdictcost.charts
$PY -m pytest
