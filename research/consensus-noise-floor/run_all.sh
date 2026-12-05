#!/usr/bin/env bash
# Rebuild every number from the saved raw data (no network), lint, verify, leak-scan, test.
#   ./run_all.sh
# The live run itself (not repeated here; resumable, at most 80 studionet transactions, throw-away key
# role "noisefloor" in ${GLKIT_KEYS:-~/.config/glkit/keys.json}, needs genlayer-py 0.19.x):
#   python -m nf.prereg && python -m nf.live deploy && python -m nf.live precheck && \
#   python -m nf.precheck --decide && python -m nf.live deploy2 && python -m nf.live run 3
set -euo pipefail
cd "$(dirname "$0")"
python3 reproduce.py
