# Studio's own tests, replicated at v0.123.6

**In plain English:** GenLayer Studio's tests normally run only in Labs' own CI. I ran them myself from a clean copy of the `v0.123.6` release, with the same commands CI uses. **They pass: 1,952 unit tests, 293 database tests and 244 frontend tests, with 0 failures, and two full unit runs gave the identical result.** The only skips are 7 unit tests that need a `lua` program (they pass once Lua is installed) and 1 database test the authors mark as an expected failure. One real problem turned up, in the test setup rather than in Studio itself: the unit tests only work if the repository folder is named like CI's (`genlayer-studio`). Clone it into a folder called `studio` or `src` and 94 of 97 test files fail before running, because a stray `__init__.py` at the repository root changes how Python finds the code. A one-line fix is drafted and checked. The integration suite needs a full Studio stack (Docker), which this sandbox cannot run. I sorted its 102 tests into what can and cannot run against the hosted network, and prepared a capped run of 19 of them on studionet (at most 40 transactions, enforced in code). **That studionet run did not happen:** another study was using studionet and no free slot was confirmed. The code also points to a test that will fail on hosted Studio: 36 integration tests sign with the local network's chain id, which hosted Studio rejects.

Independently verified: the commands, the three-run flakiness rule, the failure classes, the integration classification, the studionet subset and its transaction cap were committed before any test ran (`PREREG.md`, sha256 `3ab9da93…8a90`, commit `c5cb1406`). Three dated amendments are in `PREREG_AMENDMENTS.md`. `python3 -I verify.py` recomputes every number from the raw junit XML and logs in `data/`, offline, standard library only, and also works from a `git archive` copy of this folder.

## Results

| Suite | Collected | Passed | Skipped / xfail | Failed | CI expectation |
|:--|--:|--:|--:|--:|:--|
| Unit (2 runs, identical) | 1,959 | 1,952 | 7 (need `lua`) | 0 | all pass, matched |
| Database (PostgreSQL 16) | 294 | 293 | 1 xfail (by design) | 0 | all pass, matched |
| Frontend type-check + vitest | 244 | 244 | 0 | 0 | all pass, matched |
| Integration, in-process RPC tests | 13 | 13 with `--noconftest`; 13 errors as collected (they probe `localhost:4000` first) | | | needs the stack |
| Integration on studionet | 19 planned | **not run** | | | |

Details, hypotheses and every classified failure: [`RESULTS.md`](RESULTS.md).

## What was found

| # | Finding | Evidence |
|:--|:--|:--|
| F1 | **The unit suite depends on the checkout folder's name.** The repository root has an empty `__init__.py`. pytest then imports the tests as part of a package named after the folder, and only a folder name that is not a valid Python identifier (CI's `genlayer-studio`) keeps the repository root on `sys.path`. Cloned into `studio`: `ModuleNotFoundError: No module named 'backend'` in 94 of 97 modules. Fix checked: `pythonpath = ../..` in `tests/unit/pytest.ini` makes the full suite pass in a folder named `studio`. | `data/unit/a1_checkout_named_src.log`, `bug_reports/BR1_*` |
| F2 | The 13 in-process RPC tests in `tests/integration/rpc` need no network, but the package `conftest.py` probes `http://localhost:4000/api` before any test, so without a running Studio all 13 error. With `--noconftest` all 13 pass. | `data/integration/inprocess/` |
| F3 | **H2, from the code only (not run on the network):** `test_upgrade_contract.py` (28 tests) and `test_deploy_reroute_to.py` (8) sign transactions with genlayer-py's `localnet` chain (id 61127). Studio rejects a transaction whose chain id is not its own (`InvalidChainId`, `backend/protocol_rpc/endpoints.py:3139-3144`), and studionet's is 61999, so these tests cannot pass on hosted Studio as written. | `RESULTS.md`, Hypotheses |
| F4 | Of 102 integration tests: 25 are deselected by markers in CI too, 2 need admin methods that hosted Studio blocks (not runnable there), 13 are in-process, 3 make no writes, 59 write. | `prereg/integration_classification.A3.json` |

No Studio product defect was found in the unit, database or frontend suites.

## How GenLayer could use this

1. Add `pythonpath = ../..` to `tests/unit/pytest.ini` (or remove the root `__init__.py`), so `pytest tests/unit` works from any clone folder ([BR1](bug_reports/BR1_unit_tests_depend_on_checkout_folder_name.md)).
2. Move `ensure_rate_limiting_disabled` out of the package-wide `conftest.py` (or skip it for `tests/integration/rpc`), so the in-process tests run without a stack.
3. Read the chain from the environment in `test_upgrade_contract.py` and `test_deploy_reroute_to.py` (as gltest does with `--network`), so they can run against a hosted Studio.
4. `scripts/run_studionet.py` + `scripts/txproxy.py` give a capped, logged way to point the integration suite at any hosted Studio.

## Reproduce

```
bash scripts/run_all.sh                   # clean env, all local arms, negative controls, verify.py
python3 -I scripts/run_studionet.py       # studionet arm (only when studionet is free; at most 40 transactions)
python3 -I verify.py
```

Environment and deviations from CI: Python 3.12.13 with dependencies from the repo's pinned files (installed with `uv pip`); Node 24.23.0 (from the npm package `node-linux-x64`, because nodejs.org is blocked here); PostgreSQL 16 instead of CI's 12.19, because no Docker daemon runs in this sandbox; 2 CPUs. Versions: `data/env/`. In the saved logs and XML, the absolute path of this folder is written as `<folder>`; nothing else in them was edited.

## Files

- `PREREG.md`, `PREREG_AMENDMENTS.md`: frozen plan and the three dated amendments.
- `prereg/`: integration classification and the studionet plan (original and A3 with class-qualified ids).
- `scripts/`: one script per arm, `run_all.sh`, the classifier, the transaction-cap proxy and its offline self-test, `make_manifest.py`.
- `data/`: junit XML and logs per run, negative controls, supplementary runs, environment versions.
- `bug_reports/`: BR1 draft and its reproduction script.
- `verify.py`, `MANIFEST.sha256`.
