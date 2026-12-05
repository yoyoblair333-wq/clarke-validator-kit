#!/usr/bin/env bash
# Clean environment: shallow clone at the tag, two python 3.12 venvs, node 24, frontend deps.
set -euo pipefail
source "$(dirname "$0")/env.sh"
mkdir -p "$W"
[ -d "$STUDIO" ] || git clone -q --depth 1 --branch v0.123.6 https://github.com/genlayerlabs/genlayer-studio.git "$STUDIO"
test "$(git -C "$STUDIO" rev-parse HEAD)" = 41c7366b4384e6d2f50133d51b3c242bf50282af
[ -d "$VUNIT" ] || { uv venv -q -p 3.12 "$VUNIT"; VIRTUAL_ENV="$VUNIT" uv pip install -q -r "$STUDIO/backend/requirements.txt" pytest-cov pytest-xdist; }
[ -d "$VINTEG" ] || { uv venv -q -p 3.12 "$VINTEG"; VIRTUAL_ENV="$VINTEG" uv pip install -q -r "$STUDIO/requirements.txt" -r "$STUDIO/requirements.test.txt" -r "$STUDIO/backend/requirements.txt"; }
[ -x "$NODEBIN/node" ] || (mkdir -p "$W/node24" && cd "$W/node24" && npm i --no-audit --no-fund node-linux-x64@24)
[ -d "$STUDIO/frontend/src/assets/examples" ] || cp -r "$STUDIO/examples" "$STUDIO/frontend/src/assets/examples"
[ -d "$STUDIO/frontend/node_modules" ] || (cd "$STUDIO/frontend" && PATH="$NODEBIN:$PATH" npm ci)
mkdir -p "$DATA/env"
"$VUNIT/bin/python" -m pip freeze 2>/dev/null > "$DATA/env/pip-freeze-unit.txt" || VIRTUAL_ENV="$VUNIT" uv pip freeze > "$DATA/env/pip-freeze-unit.txt"
VIRTUAL_ENV="$VINTEG" uv pip freeze > "$DATA/env/pip-freeze-integ.txt"
{ echo "studio $(git -C "$STUDIO" rev-parse HEAD)"; "$VUNIT/bin/python" --version; echo "node $("$NODEBIN/node" --version)";
  echo "npm $(PATH="$NODEBIN:$PATH" npm --version)"; "$PGBIN/postgres" --version; uname -sm; nproc; } > "$DATA/env/versions.txt"
