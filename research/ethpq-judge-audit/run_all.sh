#!/usr/bin/env bash
# Offline: regenerate all derived data from data/raw, verify independently, run tests.
# Add --collect to re-fetch first (read-only; needs network, Node 22+ and genlayer-js).
set -euo pipefail
cd "$(dirname "$0")"
export NODE_USE_ENV_PROXY=${NODE_USE_ENV_PROXY:-1}
python3 reproduce.py "$@"
python3 -m pytest
