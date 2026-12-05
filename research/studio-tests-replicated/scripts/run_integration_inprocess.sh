#!/usr/bin/env bash
# Rule R3 tests (tests/integration/rpc: in-process FastAPI/TestClient apps, no network).
# Arm a: exactly as CI collects them (conftest autouse fixtures probe http://localhost:4000/api; no stack runs here).
# Arm b: --noconftest, so only the tests' own module fixtures apply.
set -uo pipefail
source "$(dirname "$0")/env.sh"
mkdir -p "$DATA/integration/inprocess"
cd "$STUDIO"
for arm in a b; do
  extra=(); [ $arm = b ] && extra=(--noconftest)
  PYTHONPATH="$STUDIO" "$VINTEG/bin/pytest" tests/integration/rpc -svv -p no:cacheprovider "${extra[@]}" \
    --junitxml="$DATA/integration/inprocess/arm_$arm.xml" > "$DATA/integration/inprocess/arm_$arm.log" 2>&1
  echo "exit $?" >> "$DATA/integration/inprocess/arm_$arm.log"; tail -2 "$DATA/integration/inprocess/arm_$arm.log"
done
