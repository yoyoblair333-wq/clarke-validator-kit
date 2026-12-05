#!/usr/bin/env bash
# Fetch every input of glnetdiff at the commit pinned in sources.lock.json.
# Usage: ./fetch_sources.sh [DEST]   (default: ./sources)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HERE/sources}"
mkdir -p "$DEST"
python3 -I - "$HERE/sources.lock.json" <<'PY' | while IFS=$'\t' read -r name url commit; do
import json, sys
for n, r in json.load(open(sys.argv[1]))["repos"].items():
    print(n, r["url"], r["commit"], sep="\t")
PY
  dir="$DEST/$name"
  if [ -d "$dir/.git" ] && [ "$(git -C "$dir" rev-parse HEAD)" = "$commit" ]; then
    echo "ok   $name @ ${commit:0:7}"; continue
  fi
  rm -rf "$dir"; mkdir -p "$dir"
  git -C "$dir" init -q
  git -C "$dir" remote add origin "$url"
  git -C "$dir" fetch -q --depth 1 origin "$commit"
  git -C "$dir" checkout -q FETCH_HEAD
  echo "got  $name @ ${commit:0:7}"
done
