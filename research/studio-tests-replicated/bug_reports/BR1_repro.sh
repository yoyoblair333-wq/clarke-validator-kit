#!/usr/bin/env bash
# Reproduction for BR1: tests/unit cannot import `backend` when the checkout folder's name is a valid Python identifier.
# Needs: a Studio checkout at $1 (any commit with the root __init__.py, e.g. v0.123.6) and a python with pytest + the
# backend requirements at $2 (path to its pytest). Clones the checkout locally twice, under two folder names.
set -u
SRC="$1"; PYTEST="$2"; T="$(mktemp -d)"
for name in studio genlayer-studio; do
  git -c advice.detachedHead=false clone -q --no-hardlinks "$SRC" "$T/$name"
  (cd "$T/$name" && "$PYTEST" tests/unit/test_types.py -q -p no:cacheprovider 2>&1 | grep -E "ModuleNotFoundError|passed|error in" | head -2 | sed "s|^|$name: |")
done
rm -rf "$T"
