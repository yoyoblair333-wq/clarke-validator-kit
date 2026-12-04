#!/usr/bin/env bash
# Run GenVM's ya-test-runner against the assembled v0.3.0-rc7 release root in $G/build/out.
# Usage: run_release_preset.sh <output.log> [runner options after `run`, e.g. --filter-tag "..."]
# Uses the runner's documented --no-manager option with a manager started here, because the
# runner's own manager service also starts the LLM module, which refuses to start without keys.
# Filters go AFTER `run`: placed before it they are silently ignored (see README).
set -u
G=${G:-${WORK:-/tmp}/genvm}
[ -d "$G" ] || G=/tmp/genvm
YA_BIN=${YA_BIN:-/tmp/yavenv/bin/ya-test-runner}
cd "$G"
OUT=$1; shift
./build/out/bin/genvm-modules manager --port 3999 --reroute-to v0.3.0-rc7 > "$OUT.manager.log" 2>&1 &
MPID=$!
sleep 3
"$YA_BIN" ${YA_PRE:-} run --genvm-reroute-to v0.3.0-rc7 --no-manager "$@" > "$OUT" 2>&1
RC=$?
kill $MPID; wait $MPID 2>/dev/null
echo "EXIT $RC" >> "$OUT"
