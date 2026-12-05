#!/usr/bin/env bash
# Same as `python3 reproduce.py`: rebuild and re-check everything offline from raw data.
set -euo pipefail
cd "$(dirname "$0")"
python3 reproduce.py
