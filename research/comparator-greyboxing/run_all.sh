#!/usr/bin/env bash
# Rebuild everything from saved data (no network), run the tests and the independent verifier.
set -euo pipefail
cd "$(dirname "$0")"
python build.py
python -m cgb.cases
python -m cgb.offline > /dev/null
python -m cgb.analyze
python -m cgb.manifest
python -m pytest
python verify.py
