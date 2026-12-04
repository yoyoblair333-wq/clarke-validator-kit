#!/usr/bin/env bash
# Runs the live end-to-end demo: studionet verdicts -> relayers -> local anvil chain.
# Needs: foundry (forge, anvil) and node >= 22.18. Uses only anvil's public dev accounts on a
# local chain; the GenLayer throw-away key lives in ~/.config/glkit/keys.json (never printed).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${ANVIL_PORT:-8545}"
(cd "$HERE/evm" && forge build >/dev/null)
(cd "$HERE/relayer" && [ -d node_modules ] || npm ci --no-audit --no-fund)
anvil --port "$PORT" --silent &
ANVIL_PID=$!
trap 'kill $ANVIL_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 50); do cast block-number --rpc-url "http://127.0.0.1:$PORT" >/dev/null 2>&1 && break; sleep 0.2; done
ANVIL_RPC="http://127.0.0.1:$PORT" node "$HERE/relayer/scripts/live-demo.ts"
