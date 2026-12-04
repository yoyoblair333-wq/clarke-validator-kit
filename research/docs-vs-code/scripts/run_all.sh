#!/usr/bin/env bash
# Rebuild every data file in ../data from pinned sources. Needs git, node/npm, python3, curl.
# Work happens in $WORK (default /tmp/dvc); nothing is written outside it except ../data.
# Downloaded archives are extracted into their own empty directories and never executed,
# except the CLI and SDK packages, which are run only for --help and offline introspection.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; DATA="$HERE/../data"; WORK="${WORK:-/tmp/dvc}"
mkdir -p "$WORK" "$DATA"; cd "$WORK"

clone() { [[ -d $2 ]] || git clone -q "https://github.com/genlayerlabs/$1" "$2"; git -C "$2" fetch -q --tags; git -C "$2" checkout -q "$3"; }
clone genlayer-docs docs 264e880c4b432e29166db62d8d6d6266b65ebfd5
clone genvm genvm b84d5b83b54a90ae40070636f285b8e0321abfbe          # tag v0.3.0-rc7
clone genlayer-js genlayer-js 87ddb682946f09e8824774d293e1c12796012ce7   # tag v2.2.0
clone genlayer-py genlayer-py 0a87db36f6e2e95535eb15b328991917d358715e   # tag v0.19.2
clone genlayer-cli genlayer-cli ed27b718dd8053eb2c4a89545e3d6d84fb5ff705 # tag v0.40.3

# GenVM release artifact (the GCS node tarball was not reachable from the study machine)
if [[ ! -d genvm-rc7 ]]; then
  curl -sSL -o genvm-linux-amd64.tar.xz https://github.com/genlayerlabs/genvm/releases/download/v0.3.0-rc7/genvm-linux-amd64.tar.xz
  echo "029df682175378b4e0fe311bcfd773a3267ce8a0a926879e73ce9c9474684cb5  genvm-linux-amd64.tar.xz" | sha256sum -c -
  mkdir genvm-rc7 && tar -xJf genvm-linux-amd64.tar.xz -C genvm-rc7
fi
"$HERE/genvm_checks.sh" "$WORK/genvm" "$WORK/genvm-rc7" > "$DATA/genvm_evidence.txt"

# CLI 0.40.3: help tree, reference-page comparison, commands used in prose
[[ -d cli ]] || { mkdir cli && (cd cli && npm init -y >/dev/null && npm i -s genlayer@0.40.3); }
python3 "$HERE/cli_help_dump.py" "$WORK/cli/node_modules/.bin/genlayer" > "$DATA/cli_help_0.40.3.json"
python3 "$HERE/cli_docs_compare.py" "$WORK/docs" "$DATA/cli_help_0.40.3.json" > "$DATA/cli_compare.json"
python3 "$HERE/cli_usage_in_docs.py" "$WORK/docs" "$DATA/cli_help_0.40.3.json" > "$DATA/cli_usage_check.json"

# genlayer-js 2.2.0 and genlayer-py 0.19.2 surfaces (no network calls)
[[ -d gjs ]] || { mkdir gjs && (cd gjs && npm init -y >/dev/null && npm i -s genlayer-js@2.2.0); }
cp "$HERE/js_surface.mjs" gjs/ && (cd gjs && node js_surface.mjs) > "$DATA/genlayer_js_2.2.0_surface.json"
[[ -d gpy ]] || { python3 -m venv gpy && gpy/bin/pip install -q genlayer-py==0.19.2; }
gpy/bin/python -I "$HERE/py_surface.py" > "$DATA/genlayer_py_0.19.2_surface.json"
python3 "$HERE/js_docs_compare.py" "$WORK/docs" "$DATA/genlayer_js_2.2.0_surface.json" > "$DATA/js_compare.json"

# Contract API names used in docs vs the public GenVM std library (context only, see README Limits)
python3 "$HERE/contract_api_check.py" "$WORK/docs" "$WORK/genvm" v0.3.0-rc7 > "$DATA/contract_api_v0.3.0-rc7.json"

# Every patch must apply cleanly, alone and together, to the pinned docs commit
for p in "$HERE"/../patches/*.patch; do git -C docs apply --check "$p"; done
git -C docs apply "$HERE"/../patches/*.patch && git -C docs diff --stat | tail -1 && git -C docs checkout -q -- . && git -C docs clean -fdq
echo "done: $DATA"
