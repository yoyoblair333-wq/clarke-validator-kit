#!/usr/bin/env bash
# Replicate genlayer-js's own test suites at a pinned commit, then exercise it against hosted studionet.
# usage: ./run_all.sh [workdir]        (needs git, node >= 22, npm, python3 with pytest)
# Studionet steps use the throw-away role "rjs" in ~/.config/glkit/keys.json (created under keys.json.lock if
# missing; never printed). Requests are throttled to <= 28.6/min and transactions capped (RJS_TX_BUDGET).
# The studionet harness is resumable: sent transaction hashes in data/studionet/state.json are looked up, not re-sent.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-/tmp/replicate-genlayer-js}"
PIN=87ddb682946f09e8824774d293e1c12796012ce7   # tag v2.2.0 = head of v2 and v2-dev on 2026-12-04
export NO_COLOR=1 FORCE_COLOR=0 CI=true
mkdir -p "$WORK" "$HERE/data/logs" "$HERE/data/results"
cd "$WORK"
[ -d genlayer-js ] || git clone -q https://github.com/genlayerlabs/genlayer-js.git
SDK="$WORK/genlayer-js"; PAT="$WORK/patched"
git -C "$SDK" checkout -q "$PIN"
(cd "$SDK" && npm ci --no-audit --no-fund > "$WORK/npm-ci.log" 2>&1) || { echo "npm ci failed, see $WORK/npm-ci.log"; exit 1; }
if [ ! -d "$PAT" ]; then
  git -C "$SDK" worktree add -q "$PAT" "$PIN"
  ln -s "$SDK/node_modules" "$PAT/node_modules"
  for p in "$HERE"/patches/0*.patch; do git -C "$PAT" apply "$p" || { echo "patch failed: $p"; exit 1; }; done
  (cd "$PAT" && npm run build > "$WORK/patched-build.log" 2>&1)
fi
python3 -I "$HERE/scripts/keys_rjs.py"

run() {  # run <log> <dir> <cmd...>
  local log="$HERE/data/logs/$1.log" dir="$2"; shift 2
  local s; s=$(date +%s)
  (cd "$dir" && "$@") > "$log" 2>&1
  echo "exit=$? wall=$(( $(date +%s) - s ))s" >> "$log"
  grep -E "^\s+Tests\s" "$log" | tail -1
}
R="$HERE/data/results"
# 1-3: the repo's own suites, as CI and the docs run them
run 01-unit  "$SDK" npm test -- --reporter=verbose --reporter=json --outputFile.json="$R/01-unit.vitest.json"
run 02-lint  "$SDK" npx eslint . --ext .ts          # CI uses --fix; omitted so the checkout is not modified
run 03-smoke "$SDK" npm run test:smoke -- --reporter=verbose --reporter=json --outputFile.json="$R/03-smoke.vitest.json"
# 4: studionet harness (README-documented flows; mine, not Labs')
node "$HERE/scripts/studionet_e2e.mjs" "$SDK" "$HERE/data/studionet" | tee -a "$HERE/data/logs/04-studionet-rerun.log"
# 5-6: patched suites (patch 01 smoke honesty; patch 03 fundAccount on Studio chains)
run 05-smoke-patched "$PAT" npm run test:smoke -- --reporter=verbose --reporter=json --outputFile.json="$R/05-smoke-patched.vitest.json"
run 06-unit-patched  "$PAT" npm test -- --reporter=verbose --reporter=json --outputFile.json="$R/06-unit-patched.vitest.json"
# 7-9: README examples typechecked against the SDK's own types; offline runtime probe
python3 -I "$HERE/scripts/readme_typecheck.py" "$SDK" "$R/07-readme-typecheck.json" "$HERE/data/inputs/README.87ddb68.md" > "$HERE/data/logs/07-readme-typecheck.log"
python3 -I "$HERE/scripts/readme_typecheck.py" "$SDK" "$R/07b-readme-typecheck-comma-fixed.json" "$HERE/data/inputs/README.comma-fixed.md" > "$HERE/data/logs/07b-readme-typecheck-comma-fixed.log"
node "$HERE/scripts/readme_runtime_probe.mjs" "$SDK" > "$R/08-readme-runtime-probe.json"
python3 -I "$HERE/scripts/readme_typecheck.py" "$PAT" "$R/09-readme-typecheck-patched.json" > "$HERE/data/logs/09-readme-typecheck-patched.log"
# 10: the repo's smoke suite pointed at studionet (patches 01+02), throttled through a setup file
cp "$HERE/scripts/vitest.studionet.config.ts" "$PAT/vitest.rjs-studionet.config.ts"
rm -f "$HERE/data/logs/10-smoke-studionet-requests.jsonl"
RJS_THROTTLE_MODULE="$HERE/scripts/throttle_fetch.mjs" RJS_THROTTLE_LOG="$HERE/data/logs/10-smoke-studionet-requests.jsonl" \
  SMOKE_CHAINS=Studionet run 10-smoke-studionet "$PAT" npx vitest run --config vitest.rjs-studionet.config.ts \
  --reporter=verbose --reporter=json --outputFile.json="$R/10-smoke-studionet.vitest.json"
# 11: patch 03 against studionet: does the SDK's own fundAccount now work there? (1 transaction)
node "$HERE/scripts/studionet_e2e.mjs" "$PAT" "$HERE/data/studionet-patched" --only S02
# derive, record, check
python3 -I "$HERE/scripts/build_results.py" "$HERE" > /dev/null
python3 -I "$HERE/scripts/make_manifest.py" "$HERE"
python3 -I "$HERE/verify.py"
python3 -I "$HERE/scripts/leak_scan.py" "$HERE"
(cd "$HERE" && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q)
