#!/usr/bin/env bash
# Rebuild every output from the cached raw transactions (no new transactions are sent).
#   POM_CACHE=/tmp/pom/raw ./run_all.sh          # cache-only rebuild
#   FETCH=1 ./run_all.sh                         # also re-read receipts from studionet (slow)
set -euo pipefail
cd "$(dirname "$0")"
rm -f PRIVATE-validator-map.json                 # pseudonyms: wild receipts first, then probes
if [ "${FETCH:-0}" = "1" ]; then
  python3 scripts/fetch_seats.py
else
  python3 scripts/fetch_seats.py --cache-only
fi
python3 scripts/fetch_seats.py --probes
python3 scripts/analyze.py
python3 -m pytest
