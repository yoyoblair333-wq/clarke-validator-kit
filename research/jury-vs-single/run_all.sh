#!/usr/bin/env bash
# Reproduce jury-vs-single. Checks + analysis from the shipped data need only Python 3.11+,
# matplotlib, genlayer-test 0.29.2 and genvm-linter 0.11.0. The live run needs genlayer-py 0.19.2.
#
#   ./run_all.sh              lint, tests, re-analyse the shipped receipts, redraw charts
#   LIVE=1 ./run_all.sh       also send the transactions to studionet first (resumable;
#                             throw-away keys in ${GLKIT_KEYS:-~/.config/glkit/keys.json})
#   CORPUS=1 LB=/path/to/legalbench ./run_all.sh   rebuild data/items.jsonl from a LegalBench clone
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}          # analysis + tests (needs genlayer-test for the contract tests)
GLPY=${GLPY:-python3}      # needs genlayer-py 0.19.2 (live run, collect)
if [ "${CORPUS:-0}" = "1" ]; then
  $PY -I scripts/build_corpus.py "${LB:?set LB to a LegalBench clone at commit b46bf4ff}"
fi
genvm-lint check contracts/jury_judge.py
if [ "${LIVE:-0}" = "1" ]; then
  $GLPY scripts/run_jury.py --lanes 6
  $GLPY scripts/collect.py --wait
fi
$PY -m jury.analyze
$PY -m jury.charts
$PY -m jury.evidence
$PY -m pytest
