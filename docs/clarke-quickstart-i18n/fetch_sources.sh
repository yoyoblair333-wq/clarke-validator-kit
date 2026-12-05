#!/bin/bash
# Fetches the pinned sources that verify.py checks against, into ./sources/ (not committed).
# Needs git, and npm for the CLI package.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p sources
fetch() { # dir repo sha
  if [ "$(git -C "sources/$1" rev-parse HEAD 2>/dev/null)" != "$3" ]; then
    rm -rf "sources/$1"; git init -q "sources/$1"
    git -C "sources/$1" fetch -q --depth 1 "https://github.com/$2.git" "$3"
    git -C "sources/$1" checkout -q FETCH_HEAD
  fi
}
fetch genlayer-docs genlayerlabs/genlayer-docs 264e880c4b432e29166db62d8d6d6266b65ebfd5
fetch research genlayerlabs/research 9ffae92cf4d102a8527a074eafbbd830af2ea721
if [ ! -f sources/genlayer-cli/package.json ]; then
  (cd sources && npm pack -q genlayer@0.40.3 >/dev/null && mkdir -p genlayer-cli && tar -xzf genlayer-0.40.3.tgz -C genlayer-cli --strip-components=1)
fi
echo "Sources ready. Run:"
echo "  python3 verify.py --docs sources/genlayer-docs --research sources/research --cli sources/genlayer-cli"
