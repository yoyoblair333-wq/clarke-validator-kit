#!/usr/bin/env bash
# Reproduce preflight's checks and documents from the shipped data. Needs Python 3.10+ with
# requirements-dev.txt installed (genlayer-test runs the example contracts in direct mode).
#
#   ./run_all.sh            tests, genvm-lint, lint demo, benchmark replay, reports, evidence
#   LIVE=1 ./run_all.sh     also re-runs the three example specs on studionet (about 50
#                           transactions; writes fresh folders under preflight-runs/)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
$PY -m pytest
genvm-lint check examples/support_desk.py
$PY preflight.py harness examples/headline_mood.py:mood > /tmp/preflight_harness_check.py
genvm-lint check /tmp/preflight_harness_check.py
$PY preflight.py lint examples/support_desk.py --fail-on never
$PY preflight.py replay-benchmark
for pair in support_desk:support-desk headline_mood:headline-mood \
            headline_mood_canonical:headline-mood-canonical; do
  $PY preflight.py report "examples/${pair%%:*}.spec.json" --out "docs/live/${pair##*:}"
done
$PY preflight.py report examples/support_desk.spec.json --out docs/live/quickstart --runs 1
$PY scripts/live_evidence.py
if [ "${LIVE:-0}" = "1" ]; then
  for spec in support_desk headline_mood headline_mood_canonical; do
    $PY preflight.py run "examples/${spec}.spec.json" --out "preflight-runs/${spec}"
  done
fi
