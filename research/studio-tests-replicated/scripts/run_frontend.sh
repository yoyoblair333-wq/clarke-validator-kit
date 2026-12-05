#!/usr/bin/env bash
# CI (frontend-unit-tests.yml): cp -r examples frontend/src/assets/examples; npm ci; npm run type-check; npm run coverage
# npm run coverage == vitest run --coverage; added only the junit reporter. Usage: run_frontend.sh LABEL [extra vitest args]
set -uo pipefail
source "$(dirname "$0")/env.sh"
L="$1"; shift
mkdir -p "$DATA/frontend"
cd "$STUDIO/frontend"
export PATH="$NODEBIN:$PATH"
if [ "$L" = run1 ]; then npm run type-check > "$DATA/frontend/type-check.log" 2>&1; echo "exit $?" >> "$DATA/frontend/type-check.log"; fi
npx vitest run --coverage --reporter=default --reporter=junit --outputFile.junit="$DATA/frontend/$L.xml" "$@" > "$DATA/frontend/$L.log" 2>&1
echo "exit $?" >> "$DATA/frontend/$L.log"; tail -3 "$DATA/frontend/$L.log"
