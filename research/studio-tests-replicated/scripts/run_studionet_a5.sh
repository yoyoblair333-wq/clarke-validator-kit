#!/usr/bin/env bash
# Amendment A5: re-run, on studionet, the 6 plan tests that stopped at gltest's contract lookup before sending
# anything (duplicate contract names from frontend/src/assets/examples, which the frontend job's setup copies in and
# CI's integration job never has). The copy is moved aside for the run and put back afterwards.
# Cap: 40 minus the 20 transactions of the first studionet run = 20, enforced by a fresh txproxy instance. No funding.
set -uo pipefail
source "$(dirname "$0")/env.sh"
ASIDE="$W/frontend_examples_aside"
mv "$STUDIO/frontend/src/assets/examples" "$ASIDE"
STUDIONET_OUT=studionet_a5 STUDIONET_TX_CAP=20 STUDIONET_ONLY=11,12,14,16,18,19 STUDIONET_FUND=0 \
  "$VINTEG/bin/python" -I "$HERE/scripts/run_studionet.py"
rc=$?
mv "$ASIDE" "$STUDIO/frontend/src/assets/examples"
exit $rc
