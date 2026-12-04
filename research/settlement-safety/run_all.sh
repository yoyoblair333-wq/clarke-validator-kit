#!/usr/bin/env bash
# Rebuild everything from saved files (no network): inputs snapshot, results, policy JSON, charts, tests.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m settlement.run --rebuild-inputs
python3 -m pytest
