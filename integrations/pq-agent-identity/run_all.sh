#!/usr/bin/env bash
# Offline: rebuild and re-check everything from the saved studionet records, run all tests and the
# independent verifier (= python3 reproduce.py). The live run is scripts/live_run.py (README, Reproduce).
set -euo pipefail
cd "$(dirname "$0")"
${PY:-python3} reproduce.py
