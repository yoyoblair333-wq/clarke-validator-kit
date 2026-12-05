# Results

Studio `v0.123.6` (`41c7366`), clean checkout in `/tmp/w71/genlayer-studio`, CI commands from `PREREG.md`. Every number below is recomputed from `data/` by `python3 -I verify.py`.

## Per-suite table

| Suite | Collected | Passed | Skipped / xfail | Failed | Errors | Runs | CI expectation | Match |
|:--|--:|--:|--:|--:|--:|:--|:--|:--|
| Unit (`pytest tests/unit --cov ... -n auto`) | 1,959 | 1,952 | 7 skipped | 0 | 0 | run1, run2 (identical) | all pass (job fails on any failure) | yes |
| Database (`pytest -svv tests/db-sqlalchemy`, PostgreSQL 16) | 294 | 293 | 1 xfail | 0 | 0 | run1 | all pass on PostgreSQL 12.19 | yes |
| Frontend type-check (`vue-tsc --build --force`) | n/a | exit 0 | | | | run1 | exit 0 | yes |
| Frontend (`vitest run --coverage`) | 244 tests in 35 files | 244 | 0 | 0 | 0 | run1 | all pass | yes |
| Integration, in-process (`tests/integration/rpc`), as CI collects them, no stack | 13 | 0 | 0 | 0 | 13 | arm a | CI has a stack | environment |
| Integration, in-process, `--noconftest` | 13 | 13 | 0 | 0 | 0 | arm b | | yes |
| Integration on studionet (19 tests, cap 40 tx) | | | | | | **prepared, not run** | | |

- Static counts at the tag: unit 1,596 `def test_` in 97 files (1,959 collected after parametrisation); database 290 in 31 files (294 collected); frontend 35 unit test files run by vitest (plus 7 e2e and 2 MetaMask files that the config excludes).
- **Unit skips (7):** all "requires a lua interpreter" (`test_rate_limiter_lua.py` ×6, `test_llm_lua_prompt_validation.py` ×1). Supplementary: with Lua 5.4.6 installed they pass 7/7. Whether CI's `ubuntu-latest` image has `lua` was not checked.
- **Database xfail (1):** `test_concurrent_state_update.py::test_concurrent_accepted_updates_preserve_both`, marked xfail by the authors ("update_contract_state does full-field replacement by design").
- **Frontend:** 244 tests; two in `calldata/parse.test.ts` share the name "string escapes". Coverage (all files): 56.67% statements.
- **Three-run rule:** no test failed in any first run, so no reruns were needed and no test is flaky by the rule. Unit run1 and run2 gave the same 1,952 passed ids (NC2).

## Hypotheses

| | Result |
|:--|:--|
| H1: unit suite passes ≥ 99% at the tag | **Holds.** 1,952 / 1,959 collected = 99.64%; 100% of the tests that ran. It needed the checkout folder to be named like CI's (amendment A1, finding F1). |
| H2: at least one integration test assumes a local-only behaviour | **Not tested on the network** (studionet arm not run). Static evidence, before any run: `test_upgrade_contract.py` (28 tests) and `test_deploy_reroute_to.py` (8) build their client with genlayer-py's `localnet` chain (chain id 61127, `genlayer_py/chains/localnet.py:19`). Studio rejects a signed transaction whose chain id differs from its own with `InvalidChainId` (`backend/protocol_rpc/endpoints.py:3139-3144`); studionet's chain id is 61999 (`genlayer_py/chains/studionet.py:21`). These tests also use a new, unfunded account. On studionet they are therefore expected to fail at the first write. The arm is ready to measure it. |

## Integration classification (static, `prereg/integration_classification.A3.json`)

| Rule | Tests | Meaning |
|:--|--:|:--|
| R1 | 25 | `error_handling` / `gasless` markers: deselected by `tests/integration/pytest.ini` in CI's main job as well |
| R2 | 2 | need admin methods blocked on a hosted network (`test_validators.py`, `test_llm_providers_registry.py`): **not runnable on studionet**, not failures |
| R3 | 13 | in-process app tests, run locally (table above) |
| R4 | 3 | no writes: on the studionet plan |
| R5 | 59 | writes: one per module on the studionet plan (16 tests, projected 34 writes); 3 modules over budget |

Also recorded: 57 of the 62 R4 and R5 tests reach admin methods only conditionally, through `setup_validators` or `ensure_validators_exist` (when the network has fewer than 5 validators, or with mocked LLMs); on studionet the run uses `TEST_WITH_MOCK_LLMS=false`, and the proxy blocks any admin call that is still attempted.

## Failures and their classes

| # | What | Where | Class | Product defect? |
|:--|:--|:--|:--|:--|
| F1 | 94 of 97 unit modules fail to import `backend` when the checkout folder name is a Python identifier (root `__init__.py` + pytest `prepend` mode) | amendment A1 run | test bug (infrastructure) | no; Bug Report draft `bug_reports/BR1_...md` with reproduction and a checked one-line fix |
| F2 | 13 in-process RPC tests error when no Studio runs on `localhost:4000`: the package `conftest.py` autouse fixture `ensure_rate_limiting_disabled` probes it before any test, though these tests never use the network | arm a | environment (CI always has the stack) | no; noted only. With `--noconftest` all 13 pass |
| F3 | database run with the server not started | amendment A2 | harness error (mine) | no |

No Studio product defect was found in the unit, database or frontend suites.

## Negative controls

| | Expected | Observed |
|:--|:--|:--|
| NC1: `test_validator_to_dict` with `"stake": 101` | fail; unmodified passes | 1 failed; unmodified 1 passed |
| NC2: unit run1 vs run2, `PYTHONHASHSEED=0` | same passed ids | identical, 1,952 |
| NC3: `tokenAmount.test.ts` with `.toBe(1n)` | fail; unmodified passes | 1 failed, 1 passed; unmodified 2 passed |
| NC4: studionet ≤ 40 tx, 0 admin forwarded | | arm not run. Proxy self-test offline: 40 forwarded, 2 refused at the cap, admin call refused and not forwarded |

## Studionet arm: prepared, not run

Studionet was in use by another study and no free slot was confirmed during this work, so nothing was sent to studionet: 0 transactions, 0 requests. Ready to run with `python3 -I scripts/run_studionet.py`: 19 tests (`prereg/studionet_plan.A3.json`, all collect offline), projected 34 writes plus 1 funding transaction, hard cap 40 in `scripts/txproxy.py`, study key role `studio-tests` (created on first run).
