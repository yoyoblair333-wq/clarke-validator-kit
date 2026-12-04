#!/usr/bin/env bash
# Rebuild everything from saved files (no network, no keys), verify independently, then run the tests.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
$PY -m sunsetkit.build          # exposure, calendar (CSV + ICS), example checks, summary
$PY -m sunsetkit.build --manifest
$PY verify.py                   # independent re-derivation -> out/verify.txt
$PY -m sunsetkit.build --manifest   # record verify.txt's hash too
$PY -m pytest
