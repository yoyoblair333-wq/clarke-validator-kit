#!/usr/bin/env bash
# Live run: x402 payments into an escrow on a fresh local anvil chain, RefundCourt verdicts on
# GenLayer studionet, Verdict Relay to the escrow. Needs foundry, node >= 22.18 (verdict-relay's
# relayer, `npm ci` in ../verdict-relay/relayer), a Python venv with x402==2.30.0 (PY), and
# genlayer-py 0.19.x (GL_PYTHON, default /tmp/glv/bin/python).
# EVM side: anvil's public dev accounts only. GenLayer: a throw-away key (role "x402court").
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${ANVIL_PORT:-8548}"
PY="${PY:-/tmp/x402court-venv/bin/python}"
GL_PYTHON="${GL_PYTHON:-/tmp/glv/bin/python}"
(cd "$HERE/evm" && forge build >/dev/null)
(cd "$HERE" && "$PY" build.py --check)
if [ -z "${GL_CONTRACT:-}" ]; then
  GL_CONTRACT=$("$GL_PYTHON" "$HERE/scripts/glside.py" deploy | tail -1 | "$PY" -c 'import json,sys;print(json.load(sys.stdin)["contract"])')
fi
anvil --port "$PORT" --silent &
ANVIL_PID=$!
trap 'kill $ANVIL_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 50); do cast block-number --rpc-url "http://127.0.0.1:$PORT" >/dev/null 2>&1 && break; sleep 0.2; done
ANVIL_RPC="http://127.0.0.1:$PORT" GL_CONTRACT="$GL_CONTRACT" GL_PYTHON="$GL_PYTHON" "$PY" "$HERE/scripts/live_run.py"
