#!/bin/bash
# Applies 0001-glv-chaos-point-webdriver-faults-at-one-of-two-sidecars.patch to a scratch copy of the
# kit's tools/chaos (and tools/llm-chain, which glv-chaos imports) and runs the whole glv-chaos suite.
# Nothing in the kit itself is changed. Needs git, python3, pytest and PyYAML.
#   bash chaos/run_tests.sh [path to the kit checkout]     (default: three levels up)
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
KIT=${1:-$(cd "$HERE/../../.." && pwd)}
[ $# -gt 0 ] && shift
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/tools"
cp -r "$KIT/tools/chaos" "$KIT/tools/llm-chain" "$W/tools/"
find "$W" -name __pycache__ -prune -exec rm -rf {} +
(cd "$W" && git init -q && git apply "$HERE/0001-glv-chaos-point-webdriver-faults-at-one-of-two-sidecars.patch")
cd "$W/tools/chaos"
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -o addopts="" -q -p no:cacheprovider 2>&1 | tail -n 1
