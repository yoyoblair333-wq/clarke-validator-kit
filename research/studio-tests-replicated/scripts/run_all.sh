#!/usr/bin/env bash
# One command for every local arm. The studionet arm is separate: python3 -I scripts/run_studionet.py
set -uo pipefail
D="$(dirname "$0")"
bash "$D/setup_env.sh"
bash "$D/run_unit.sh" run1
bash "$D/run_unit.sh" run2
bash "$D/run_db.sh" run1
bash "$D/run_frontend.sh" run1
bash "$D/run_integration_inprocess.sh"
bash "$D/negative_controls.sh"
for s in unit db frontend; do bash "$D/rerun_failures.sh" $s; done
python3 -I "$D/../verify.py"
