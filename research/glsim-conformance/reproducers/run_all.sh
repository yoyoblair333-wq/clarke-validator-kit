#!/usr/bin/env bash
# Run every reproducer on its own fresh GLSim (some of them leave the server broken on purpose).
# usage: GLSIM="glsim" PY=python3 bash run_all.sh > output.txt
set -u
GLSIM=${GLSIM:-glsim}; PY=${PY:-python3}; PORT=${PORT:-4130}
HERE=$(cd "$(dirname "$0")" && pwd)
for n in write_noop schema_first schema_other strict_eq rollback plain_fee_message triggered fund_account not_found \
         missing_methods empty_batch parse_error created_at failed_deploy_fields; do
  $GLSIM --port "$PORT" --validators 5 --no-browser > /dev/null 2>&1 < /dev/null &
  pid=$!
  for _ in $(seq 1 60); do curl -s "http://127.0.0.1:$PORT/health" > /dev/null && break; sleep 0.5; done
  $PY "$HERE/repro.py" --url "http://127.0.0.1:$PORT/api" "$n" | grep -v "^[0-9]*/[0-9]* reproducers"
  kill $pid; wait $pid 2> /dev/null
done
