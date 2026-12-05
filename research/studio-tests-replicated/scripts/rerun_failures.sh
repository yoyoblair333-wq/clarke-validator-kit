#!/usr/bin/env bash
# Three-run flakiness rule: every test that failed or errored in run1 of a suite is run twice more, alone.
# Usage: rerun_failures.sh unit|db|frontend   (reads data/<suite>/run1.xml, writes data/<suite>/rerun_<k>_<n>.xml)
set -uo pipefail
source "$(dirname "$0")/env.sh"
S="$1"
python3 -I "$HERE/scripts/failed_ids.py" "$DATA/$S/run1.xml" "$S" "$STUDIO" > "$DATA/$S/rerun_ids.txt"
n=0
while IFS= read -r id; do
  [ -z "$id" ] && continue
  n=$((n+1))
  for k in 2 3; do
    case "$S" in
      unit) (cd "$STUDIO" && "$VUNIT/bin/pytest" "$id" -p no:cacheprovider --junitxml="$DATA/$S/rerun_${k}_$n.xml" > "$DATA/$S/rerun_${k}_$n.log" 2>&1) ;;
      db) (cd "$STUDIO" && POSTGRES_URL="postgresql+psycopg2://postgres:postgres@127.0.0.1:$PGPORT/postgres" PYTHONPATH="$STUDIO" "$VUNIT/bin/pytest" -svv "$id" -p no:cacheprovider --junitxml="$DATA/$S/rerun_${k}_$n.xml" > "$DATA/$S/rerun_${k}_$n.log" 2>&1) ;;
      frontend) (cd "$STUDIO/frontend" && PATH="$NODEBIN:$PATH" npx vitest run "${id%%::*}" -t "${id#*::}" --reporter=junit --outputFile.junit="$DATA/$S/rerun_${k}_$n.xml" > "$DATA/$S/rerun_${k}_$n.log" 2>&1) ;;
    esac
  done
done < "$DATA/$S/rerun_ids.txt"
echo "$S: $n failing ids rerun twice"
