# Amendments to PREREG.md

PREREG.md (sha256 `3ab9da937918c31c4bc815d4579095767fe6eccea128871080e588637bc98a90`) was committed and pushed in `c5cb1406` before any test ran. Every change after that is listed here. No hypothesis, rule or threshold was changed.

## A1 (2026-12-05): the checkout folder is named `genlayer-studio`, as in CI

- **What happened.** The first unit run used a checkout at `/tmp/w71/src`. 94 of 97 test modules failed to import (`ModuleNotFoundError: No module named 'backend'`); 18 tests passed and 1 was skipped. Raw files kept: `data/unit/a1_checkout_named_src.{xml,log}`.
- **Cause.** The repository root has an empty `__init__.py`. With pytest's default `prepend` import mode, pytest walks up through folders that contain `__init__.py` and stops at the first one whose name is not a valid Python identifier (`_pytest/pathlib.py`, `resolve_package_path`). CI checks out into a folder named `genlayer-studio` (a hyphen, so not an identifier), so the repository root lands on `sys.path`. A folder named `src`, `studio` or any other identifier puts the parent folder on `sys.path` instead, and `backend` cannot be imported.
- **Change.** The checkout was moved to `/tmp/w71/genlayer-studio` (same commit, same files), `scripts/env.sh` points there, and every pre-registered run (unit run1 and run2, database, frontend, in-process integration, negative controls) was done from that folder. The A1 run is reported, not scored.
- **Classification.** Test-infrastructure defect (test bug class), drafted as `bug_reports/BR1_unit_tests_depend_on_checkout_folder_name.md` with a reproduction.

## A2 (2026-12-05): database run repeated after a harness error

- **What happened.** In the first database run, my script's `pg_ctl ... -l /tmp/w71/pg.log` could not write its log file (the `postgres` user cannot write in the root-owned folder), so the server did not start. 283 tests errored with `connection ... port 55432 failed: Connection refused`; 10 that need no database passed; 1 xfailed. Raw files kept: `data/db/a2_harness_server_not_started.{xml,log}`.
- **Change.** The server log moved into the data folder the `postgres` user owns (`$PGDATA_DIR/server.log`). The cluster had just been created by `initdb` and the server had never run, so no test had touched it. The suite was then run once, as pre-registered. The A2 run is a harness error, not a Studio result.

## A3 (2026-12-05): class-qualified node ids in the studionet plan

- **What happened.** An offline `--collect-only` check of the studionet plan (pointed at an unused local port, no request to studionet) failed: `test_upgrade_contract.py` defines its 28 tests inside classes, and the frozen classifier wrote ids without the class name.
- **Change.** `scripts/classify_integration.py` now records the enclosing class. Its output `prereg/integration_classification.A3.json` differs from the frozen `prereg/integration_classification.json` only in those 28 `id` fields (checked by `verify.py`); categories, counts and write estimates are identical, so the selection is the same 19 tests and the projected 34 writes (`prereg/studionet_plan.A3.json`). The runner uses the A3 plan. All 19 ids now collect (`data/integration/studionet_collect_only.log`).

## Supplementary run (after all pre-registered local runs): Lua

The 7 unit tests skipped for "requires a lua interpreter" were run once more after installing Lua 5.4.6 (`apt-get install lua5.4`): 7 passed (`data/supplementary/lua54_skipped_tests.*`). This is extra information, not part of the pre-registered counts.

Also supplementary, after the pre-registered runs: the BR1 fix (option 2) was checked with the full unit suite in a clone named `studio` (`data/supplementary/br1_fix_option2_full_unit.*`, 1,959 passed with Lua installed).
