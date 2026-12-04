#!/usr/bin/env bash
# Rebuild, test and verify the post-quantum key registry study.
#   bash run_all.sh            offline: build, lint, tests, analysis, verify, leak scan, manifest
#   bash run_all.sh --live     also run/resume the studionet demo first (needs /tmp/glv with genlayer-py)
#   bash run_all.sh --vectors  also re-extract the NIST ACVP vectors (needs github.com)
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
GLV=${GLV:-/tmp/glv/bin/python}
if [[ " $* " == *" --vectors "* ]]; then $PY scripts/fetch_vectors.py; fi
$PY build.py
genvm-lint check contracts/pq_key_registry.py
if [[ " $* " == *" --live "* ]]; then
  $GLV scripts/live_demo.py run
  $GLV scripts/live_demo.py refetch
  $GLV scripts/live_demo.py reads
fi
$PY reproduce.py --tests
