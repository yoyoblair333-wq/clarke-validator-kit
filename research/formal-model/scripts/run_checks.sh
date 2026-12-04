#!/bin/bash
# Run TLC on the given configurations (default: all spec/MC_*.cfg), one at a time.
# Logs go to results/tlc_<config>.log; summarize.py turns them into results/model_checking.json.
# Needs Java 11+ and tla2tools.jar (set TLA2TOOLS, default ~/tla/tla2tools.jar).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$HERE")"
JAR="${TLA2TOOLS:-$HOME/tla/tla2tools.jar}"
WORKERS="${WORKERS:-auto}"
cd "$ROOT/spec"
cfgs=("$@"); [ ${#cfgs[@]} -eq 0 ] && cfgs=(MC_*.cfg)
for c in "${cfgs[@]}"; do
  n="${c%.cfg}"; n="${n#MC_}"
  echo "== $c"
  java -XX:+UseParallelGC -Xmx${HEAP:-5g} -cp "$JAR" tlc2.TLC -workers "$WORKERS" -noGenerateSpecTE -metadir "${TMPDIR:-/tmp}/tlc_meta_$n" \
       -config "$c" MC.tla 2>&1 | grep -v "^Picked up" > "$ROOT/results/tlc_$n.log"
  grep -E "is violated|No error has been found|Error:|distinct states found" "$ROOT/results/tlc_$n.log" | tail -3
done
