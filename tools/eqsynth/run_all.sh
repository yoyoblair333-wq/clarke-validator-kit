#!/usr/bin/env bash
# Same as reproduce.py (kept for the kit's run_all.sh convention). No network.
set -euo pipefail
cd "$(dirname "$0")"
exec "${PY:-python3}" reproduce.py "$@"
