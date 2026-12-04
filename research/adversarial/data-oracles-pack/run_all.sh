#!/usr/bin/env bash
# Rebuild everything offline (no network), in order. Studionet is separate: live/live_run.py.
set -euo pipefail
cd "$(dirname "$0")"
python patches/make_patched.py                         # patched/ and patches/*.diff from targets/
ADVPACK_RECORD=1 python -m pytest attacks/            # 30 attacks x {original, patched} -> results/raw/observations.jsonl
python attacks/collect.py                             # -> results/attacks.json, results/attacks.csv
python attacks/run_original_suites.py                 # the integrations' own suites on original and patched code
python attacks/make_manifest.py                       # MANIFEST.json
python -m pytest tests/                               # integrity tests
python verify.py                                      # independent re-derivation -> results/verify.txt
