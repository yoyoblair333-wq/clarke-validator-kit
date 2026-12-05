#!/usr/bin/env bash
# M4 for genlayer-js 1.2.0 and 2.2.0. Usage: scripts/measure_ts.sh <scratch dir>
# Expects <scratch>/js1.2.0 and js2.2.0 (each: npm i genlayer-js tarball + typescript@7.0.2),
# <scratch>/tools (typescript@5.9.3, @arethetypeswrong/cli@0.18.5), <scratch>/npm/*.tgz.
set -u
S=$(cd "$1" && pwd); HERE=$(cd "$(dirname "$0")/.." && pwd); R=$HERE/data/raw/ts; mkdir -p "$R"
{ node --version; "$S/js2.2.0/node_modules/.bin/tsc" --version; "$S/tools/node_modules/.bin/tsc" --version; (cd "$S/tools" && npx attw --version); } > "$R/tool_versions.txt" 2>&1
for v in 1.2.0 2.2.0; do
  W="$S/js$v/consumer"; rm -rf "$W"; mkdir -p "$W"; cp "$HERE"/corpus/ts/* "$W/"; echo '{"type":"module"}' > "$W/package.json"
  for tsc in ts7:"$S/js$v/node_modules/.bin/tsc" ts59:"$S/tools/node_modules/.bin/tsc"; do
    IFS=: read tag bin <<< "$tsc"
    ( cd "$W" && "$bin" -p tsconfig.json --pretty false > "$R/tsc-$tag-$v.txt" 2>&1; echo "exit=$?" >> "$R/tsc-$tag-$v.txt" )
    sed 's/"skipLibCheck": true/"skipLibCheck": false/' "$W/tsconfig.json" > "$W/tsconfig.libcheck.json"
    ( cd "$W" && "$bin" -p tsconfig.libcheck.json --pretty false > "$R/tsc-libcheck-$tag-$v.txt" 2>&1; echo "exit=$?" >> "$R/tsc-libcheck-$tag-$v.txt" )
  done
  ( cd "$S/tools" && npx attw "$S/npm/genlayer-js-$v.tgz" --format json > "$R/attw-$v.json" 2>"$R/attw-$v.stderr"; echo "exit=$?" >> "$R/attw-$v.stderr" )
  node "$HERE/scripts/anycount.mjs" "$S/tools/node_modules/typescript" "$S/js$v/node_modules/genlayer-js/dist" > "$R/anycount-$v.json"
done
