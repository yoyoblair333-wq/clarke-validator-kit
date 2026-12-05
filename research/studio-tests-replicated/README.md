# Studio's own tests, replicated at v0.123.6

**In plain English:** GenLayer Studio's tests normally run only in Labs' own CI. I ran them myself from a clean copy of the `v0.123.6` release, with the same commands CI uses. **They pass: 1,952 unit tests, 293 database tests and 244 frontend tests, with 0 failures, and two full unit runs gave the identical result.** The only skips are 7 unit tests that need a `lua` program (they pass once Lua is installed) and 1 database test the authors mark as an expected failure. One real problem turned up, in the test setup rather than in Studio itself: the unit tests only work if the repository folder is named like CI's (`genlayer-studio`). Clone it into a folder called `studio` or `src` and 94 of 97 test files fail before running, because a stray `__init__.py` at the repository root changes how Python finds the code. A one-line fix is drafted and checked. The integration suite normally needs a full Studio stack (Docker), which this sandbox cannot run, so I pointed it at the hosted network, studionet. I sorted its 102 tests into what can and cannot run there, and ran 19 of them one at a time with a hard limit of 40 transactions (36 used). **16 passed, 1 was not run because the budget ran out, and 2 failed for the reason the code predicted:** they sign transactions with the local network's chain id, and hosted Studio correctly rejects them (`InvalidChainId`). That local-only assumption is in 36 of the integration tests; it is not a bug in Studio. Every contract test that calls a language model and ran passed on studionet's real validators.

Independently verified: the commands, the three-run flakiness rule, the failure classes, the integration classification, the studionet subset and its transaction cap were committed before any test ran (`PREREG.md`, sha256 `3ab9da93…8a90`, commit `c5cb1406`). Five dated amendments are in `PREREG_AMENDMENTS.md`. `python3 -I verify.py` recomputes every number from the raw junit XML and logs in `data/`, offline, standard library only, and also works from a `git archive` copy of this folder.

## Results

| Suite | Collected | Passed | Skipped / xfail | Failed | CI expectation |
|:--|--:|--:|--:|--:|:--|
| Unit (2 runs, identical) | 1,959 | 1,952 | 7 (need `lua`) | 0 | all pass, matched |
| Database (PostgreSQL 16) | 294 | 293 | 1 xfail (by design) | 0 | all pass, matched |
| Frontend type-check + vitest | 244 | 244 | 0 | 0 | all pass, matched |
| Integration, in-process RPC tests | 13 | 13 with `--noconftest`; 13 errors as collected (they probe `localhost:4000` first) | | | needs the stack |
| Integration on studionet (cap 40 tx, 36 used) | 18 run of 19 planned | 16 | 1 not run (budget) | 2 (`InvalidChainId`, local-only tests) | all pass on a local stack |

Details, hypotheses and every classified failure: [`RESULTS.md`](RESULTS.md).

## What was found

| # | Finding | Evidence |
|:--|:--|:--|
| F1 | **The unit suite depends on the checkout folder's name.** The repository root has an empty `__init__.py`. pytest then imports the tests as part of a package named after the folder, and only a folder name that is not a valid Python identifier (CI's `genlayer-studio`) keeps the repository root on `sys.path`. Cloned into `studio`: `ModuleNotFoundError: No module named 'backend'` in 94 of 97 modules. Fix checked: `pythonpath = ../..` in `tests/unit/pytest.ini` makes the full suite pass in a folder named `studio`. | `data/unit/a1_checkout_named_src.log`, `bug_reports/BR1_*` |
| F2 | The 13 in-process RPC tests in `tests/integration/rpc` need no network, but the package `conftest.py` probes `http://localhost:4000/api` before any test, so without a running Studio all 13 error. With `--noconftest` all 13 pass. | `data/integration/inprocess/` |
| F3 | **H2 holds on studionet.** `test_upgrade_contract.py` (28 tests) and `test_deploy_reroute_to.py` (8) sign transactions with genlayer-py's `localnet` chain (id 61127). The one test from each module that ran on studionet failed on its first transaction with `InvalidChainId` (-32602): Studio rejects a chain id that is not its own (`backend/protocol_rpc/endpoints.py:3139-3144`), and studionet's is 61999. Studio is right; these tests cannot run against a hosted Studio as written. | `data/integration/studionet/t07.log`, `t08.log` |
| F5 | On studionet, 16 of 19 planned tests passed, including every LLM-backed contract test that ran (company naming, LLM ERC20, football prediction market, wizard of coin, oracle factory). 6 first failed only because my shared checkout also held the frontend job's copy of the example contracts, so gltest found each contract twice. Re-run in CI's layout within the remaining budget, the 5 that fit passed (amendment A5). | `data/integration/studionet*/`, `RESULTS.md` |
| F4 | Of 102 integration tests: 25 are deselected by markers in CI too, 2 need admin methods that hosted Studio blocks (not runnable there), 13 are in-process, 3 make no writes, 59 write. | `prereg/integration_classification.A3.json` |

No Studio product defect was found in any arm.

## How GenLayer could use this

1. Add `pythonpath = ../..` to `tests/unit/pytest.ini` (or remove the root `__init__.py`), so `pytest tests/unit` works from any clone folder ([BR1](bug_reports/BR1_unit_tests_depend_on_checkout_folder_name.md)).
2. Move `ensure_rate_limiting_disabled` out of the package-wide `conftest.py` (or skip it for `tests/integration/rpc`), so the in-process tests run without a stack.
3. Read the chain from the environment in `test_upgrade_contract.py` and `test_deploy_reroute_to.py` (as gltest does with `--network`), so they can run against a hosted Studio.
4. `scripts/run_studionet.py` + `scripts/txproxy.py` give a capped, logged way to point the integration suite at any hosted Studio.
5. gltest's `--contracts-dir .` fails on duplicate contract class names, so a checkout that also ran the frontend setup (`frontend/src/assets/examples`) breaks 6 integration tests. Excluding that folder from gltest's search (as `node_modules` already is in `tests/integration/gltest_compat.py`) would remove the trap.

## Reproduce

```
bash scripts/run_all.sh                   # clean env, all local arms, negative controls, verify.py
/tmp/w71/venv-integ/bin/python -I scripts/run_studionet.py   # studionet arm (only when studionet is free; at most 40 transactions)
python3 -I verify.py
```

Environment and deviations from CI: Python 3.12.13 with dependencies from the repo's pinned files (installed with `uv pip`); Node 24.23.0 (from the npm package `node-linux-x64`, because nodejs.org is blocked here); PostgreSQL 16 instead of CI's 12.19, because no Docker daemon runs in this sandbox; 2 CPUs. Versions: `data/env/`. In the saved logs and XML, the absolute path of this folder is written as `<folder>`; in the studionet proxy logs, validator `node_config`, `config`, `plugin_config` and `llm` blocks and the `provider`, `model` and `plugin` names are replaced by `<scrubbed>`. Nothing else in them was edited.

## Files

- `PREREG.md`, `PREREG_AMENDMENTS.md`: frozen plan and the five dated amendments.
- `prereg/`: integration classification and the studionet plan (original and A3 with class-qualified ids).
- `scripts/`: one script per arm, `run_all.sh`, the classifier, the transaction-cap proxy and its offline self-test, `make_manifest.py`.
- `data/`: junit XML and logs per run, negative controls, supplementary runs, environment versions; `data/integration/studionet/` and `studionet_a5/` hold the scrubbed proxy logs, per-test logs and junit files.
- `bug_reports/`: BR1 draft and its reproduction script.
- `verify.py`, `MANIFEST.sha256`.
