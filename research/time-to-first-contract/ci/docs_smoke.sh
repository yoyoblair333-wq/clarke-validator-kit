#!/usr/bin/env bash
# Smoke test for the docs' "Development Setup" path: the reader's contract, direct test and
# integration test, copied from tooling-setup.mdx, must lint, pass in direct mode and pass on a
# fee-charging network. Intended as a scheduled CI job in genlayer-docs.
#   DOCS=path/to/genlayer-docs NETWORK=studionet bash docs_smoke.sh
set -euo pipefail
DOCS=${DOCS:?path to a genlayer-docs checkout}
NETWORK=${NETWORK:-studionet}
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
cd "$WORK"
git clone --depth 1 https://github.com/genlayerlabs/genlayer-project-boilerplate.git
cd genlayer-project-boilerplate
python3 -m venv .venv && . .venv/bin/activate
pip install -q -r requirements.txt
python3 "$HERE/extract_blocks.py" "$DOCS/pages/developers/intelligent-contracts/tooling-setup.mdx" .
genvm-lint check contracts/my_contract.py
# Direct mode with the py-genlayer:1jb45aa8... runner needs genlayer-test 0.29.x (0.30.x cannot load it),
# while sending fees needs 0.30.2 or later: run the direct test first, then upgrade.
pytest tests/direct/test_my_contract.py -v
pip install -q -U "genlayer-test>=0.30.2"
gltest tests/integration/test_my_contract.py -v -s --network "$NETWORK"
