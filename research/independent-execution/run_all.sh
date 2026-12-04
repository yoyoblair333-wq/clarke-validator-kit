#!/usr/bin/env bash
# Same as reproduce.py: rebuild every number from saved raw data (no network), test, verify.
set -euo pipefail
cd "$(dirname "$0")"
python reproduce.py
