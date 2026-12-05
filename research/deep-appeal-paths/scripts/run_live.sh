#!/usr/bin/env bash
# Live arm, end to end: studionet transactions, then every derived file, then verify.
# Run from anywhere:  bash research/deep-appeal-paths/scripts/run_live.sh
# Needs: uv (or a Python with genlayer-py 0.19.x + pycryptodome + requests), git, network access to
# studio.genlayer.com and github.com. Sends at most 70 signed transactions (hard cap in prereg/plan.json).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SIM="${SIM:-$HERE/sim}"
if [ ! -d "$SIM/src/fee_simulator" ]; then
  git clone -q https://github.com/genlayerlabs/genlayer-fee-distribution-simulator "$SIM"
  git -C "$SIM" checkout -q 101c31e
fi
export SIM
cd "$HERE"
uv run -q --no-project --with genlayer-py==0.19.2 --with pycryptodome --with requests python3 scripts/run_deep.py all
python3 scripts/compare_deep.py --write
python3 scripts/summarize.py --write
python3 scripts/vectors.py --write
python3 scripts/manifest.py
python3 -I verify.py
