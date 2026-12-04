#!/usr/bin/env bash
# Rebuild everything that does not need the network, then check it. ~1 minute.
#   ./run_all.sh            offline: lint, extract, results, verify, lineage, tests, leak scan
#   LIVE=1 ./run_all.sh     also (re)submit the claims to studionet first (needs genlayer-py >= 0.19;
#                           resumable: finished steps in data/live_run.json are skipped)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
STUDIES="../vote-independence ../bradbury-consensus ../slash-enforcement ../determinism-replay ../verdict-cost ../idleness-bans ../studio-validators ../three-strikes ../reveal-timing"
genvm-lint check contracts/claim_checker.py > data/genvm_lint.txt 2>&1 || { cat data/genvm_lint.txt; exit 1; }
$PY cvr.py extract $STUDIES > /dev/null
# data/manifests/ are the roots anchored on chain; they are rebuilt only for a new live run
if [ "${LIVE:-0}" = 1 ]; then
  $PY cvr.py manifest $STUDIES
  ${LIVE_PY:-/tmp/glv/bin/python} cvr.py submit
  ${LIVE_PY:-/tmp/glv/bin/python} cvr.py history
fi
$PY cvr.py results > /dev/null
$PY verify.py
$PY cvr.py lineage
$PY -m pytest
$PY cvr.py leaks
