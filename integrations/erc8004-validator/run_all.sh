#!/usr/bin/env bash
# Rebuild and check everything from the saved studionet records (no network), run all tests and
# the independent verifier. The live run itself is scripts/live_run.py (see README, Reproduce).
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python3}
export PATH="$HOME/.foundry/bin:$PATH"
$PY build.py --check
$PY scripts/make_cases.py --check
(cd evm && forge test)
$PY scripts/relay_all.py          # relayer over the FINALIZED records, then the anvil simulation (deterministic)
$PY scripts/evaluate.py > /dev/null
$PY verify.py | tail -1
$PY -m pytest
$PY tools/manifest.py --check && echo "manifest: current"
$PY tools/leak_scan.py
