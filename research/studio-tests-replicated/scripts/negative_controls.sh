#!/usr/bin/env bash
# NC1: tests/unit/test_types.py::test_validator_to_dict with "stake": 100 changed to "stake": 101 in the expected
#      dict must FAIL; the unmodified test must PASS. NC3: the same for the frontend test
#      test/unit/utils/tokenAmount.test.ts with toBeNull() on '-1' changed to toBe(1n).
#      Files are restored with git checkout afterwards. (NC2 = run1 vs run2 of the unit suite, checked in verify.py.)
set -uo pipefail
source "$(dirname "$0")/env.sh"
mkdir -p "$DATA/negative_controls"
cd "$STUDIO"
P=tests/unit/test_types.py::test_validator_to_dict
"$VUNIT/bin/pytest" "$P" -p no:cacheprovider --junitxml="$DATA/negative_controls/nc1_clean.xml" > "$DATA/negative_controls/nc1_clean.log" 2>&1; echo "exit $?" >> "$DATA/negative_controls/nc1_clean.log"
sed -i 's/        "stake": 100,/        "stake": 101,/' tests/unit/test_types.py
git diff --stat tests/unit/test_types.py >> "$DATA/negative_controls/nc1_broken.log"
"$VUNIT/bin/pytest" "$P" -p no:cacheprovider --junitxml="$DATA/negative_controls/nc1_broken.xml" >> "$DATA/negative_controls/nc1_broken.log" 2>&1; echo "exit $?" >> "$DATA/negative_controls/nc1_broken.log"
git checkout -q tests/unit/test_types.py
cd frontend; export PATH="$NODEBIN:$PATH"
F=test/unit/utils/tokenAmount.test.ts
npx vitest run "$F" --reporter=default --reporter=junit --outputFile.junit="$DATA/negative_controls/nc3_clean.xml" > "$DATA/negative_controls/nc3_clean.log" 2>&1; echo "exit $?" >> "$DATA/negative_controls/nc3_clean.log"
sed -i "s/expect(parseGenAmountToWei('-1')).toBeNull();/expect(parseGenAmountToWei('-1')).toBe(1n);/" "$F"
git diff --stat "$F" >> "$DATA/negative_controls/nc3_broken.log"
npx vitest run "$F" --reporter=default --reporter=junit --outputFile.junit="$DATA/negative_controls/nc3_broken.xml" >> "$DATA/negative_controls/nc3_broken.log" 2>&1; echo "exit $?" >> "$DATA/negative_controls/nc3_broken.log"
git checkout -q "$F"
git -C "$STUDIO" status --short tests frontend/test | head
