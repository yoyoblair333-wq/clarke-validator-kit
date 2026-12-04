#!/usr/bin/env bash
# Rebuild everything that does not need the network, then check it. About two minutes.
#   ./run_all.sh            offline: lint, atlas, analysis, verify, leak scan, README, MANIFEST.json, tests
#   LIVE=1 ./run_all.sh     also (re)run the studionet certification first (resumable; finished steps are skipped)
# The atlas reads the kit at the commit pinned in atlas/build.py (ATLAS_REF to override), never the working tree.
# Every number in README.md is rendered from the data files (atlas/report.py), and MANIFEST.json is written last,
# so the README, the data and the hashes cannot drift apart.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
mkdir -p "${ATLAS_SCRATCH:-/tmp/atlas}"
genvm-lint check contracts/atlas_claims.py > data/genvm_lint.txt 2>&1 || { cat data/genvm_lint.txt; exit 1; }
$PY -m atlas.build
$PY -m atlas.analyze > /dev/null
if [ "${LIVE:-0}" = 1 ]; then
  $PY -m atlas.claims > /dev/null          # new slices and claims only for a new live run
  ${LIVE_PY:-/tmp/glv/bin/python} -m atlas.live submit
  ${LIVE_PY:-/tmp/glv/bin/python} -m atlas.live history
  $PY -m atlas.analyze > /dev/null         # fold the on-chain outcome into summary.json
fi
$PY verify.py
$PY -m atlas.lineage leaks                 # writes data/leak_scan.json (its counts appear in the README)
$PY -m atlas.report                        # README.md from atlas/readme_template.md
$PY -m atlas.lineage manifest
$PY -m pytest
$PY -m atlas.report --check
