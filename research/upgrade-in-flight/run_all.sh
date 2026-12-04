#!/usr/bin/env bash
# Clone the three public repos at the pinned commits, re-extract every excerpt,
# rebuild data, chart and table, run the independent verifier and the tests.
set -euo pipefail
cd "$(dirname "$0")"
WORK="${WORK:-$(mktemp -d)}"
for r in genvm genlayer-studio genlayer-docs; do
  [ -d "$WORK/$r" ] || git clone -q --filter=blob:none "https://github.com/genlayerlabs/$r" "$WORK/$r"
done
python3 scripts/fetch_sources.py "$WORK"
python3 scripts/build.py > /dev/null
python3 verify.py --online "$WORK"
python3 -m pytest -q
