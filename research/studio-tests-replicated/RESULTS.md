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
| Integration on studionet (19 planned, cap 40 tx) | 18 run | 16 | 1 not run (budget) | 2 | 0 | once (+ A5 re-run of 6) | all pass on the local stack | 2 local-only tests fail (H2) |

- Static counts at the tag: unit 1,596 `def test_` in 97 files (1,959 collected after parametrisation); database 290 in 31 files (294 collected); frontend 35 unit test files run by vitest (plus 7 e2e and 2 MetaMask files that the config excludes).
- **Unit skips (7):** all "requires a lua interpreter" (`test_rate_limiter_lua.py` ×6, `test_llm_lua_prompt_validation.py` ×1). Supplementary: with Lua 5.4.6 installed they pass 7/7. Whether CI's `ubuntu-latest` image has `lua` was not checked.
- **Database xfail (1):** `test_concurrent_state_update.py::test_concurrent_accepted_updates_preserve_both`, marked xfail by the authors ("update_contract_state does full-field replacement by design").
- **Frontend:** 244 tests; two in `calldata/parse.test.ts` share the name "string escapes". Coverage (all files): 56.67% statements.
- **Three-run rule:** no test failed in any first run, so no reruns were needed and no test is flaky by the rule. Unit run1 and run2 gave the same 1,952 passed ids (NC2).

## Hypotheses

| | Result |
|:--|:--|
| H1: unit suite passes ≥ 99% at the tag | **Holds.** 1,952 / 1,959 collected = 99.64%; 100% of the tests that ran. It needed the checkout folder to be named like CI's (amendment A1, finding F1). |
| H2: at least one integration test assumes a local-only behaviour | **Holds, on studionet.** `test_deploy_reroute_to.py::test_schema_of_explicitly_pinned_legacy_contract` and `test_upgrade_contract.py::TestUpgradeBasic::test_upgrade_returns_transaction_hash` failed with `InvalidChainId` (JSON-RPC -32602) on their first `eth_sendRawTransaction`. Both build their client with genlayer-py's `localnet` chain (id 61127, `genlayer_py/chains/localnet.py:19`); Studio rejects a chain id that is not its own (`backend/protocol_rpc/endpoints.py:3139-3144`), and studionet's is 61999. Studio behaves correctly; the two test modules (36 tests) cannot run against any non-local Studio as written. |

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
| F4 | 2 studionet tests fail with `InvalidChainId`: they sign with the `localnet` chain id | studionet t07, t08 | test bug (local-only assumption, H2) | no: Studio rejects a wrong chain id as it should |
| F5 | 6 studionet tests stopped in gltest's contract lookup: `Multiple contracts named ...` (copies in `frontend/src/assets/examples/`, which the frontend job's setup creates) | studionet first run | environment (my shared checkout); all 5 that fit the budget pass in CI's layout (A5) | no |
| F6 | studionet runner first start: `pydantic_core` would not load under the system Python | amendment A4 | harness error (mine), 0 requests sent | no |

No Studio product defect was found in any arm.

## Negative controls

| | Expected | Observed |
|:--|:--|:--|
| NC1: `test_validator_to_dict` with `"stake": 101` | fail; unmodified passes | 1 failed; unmodified 1 passed |
| NC2: unit run1 vs run2, `PYTHONHASHSEED=0` | same passed ids | identical, 1,952 |
| NC3: `tokenAmount.test.ts` with `.toBe(1n)` | fail; unmodified passes | 1 failed, 1 passed; unmodified 2 passed |
| NC4: studionet ≤ 40 tx, 0 admin forwarded | ≤ 40, 0 | 36 transactions forwarded (20 + 16), 0 admin methods sent or blocked. Offline proxy self-test also passes |

## Studionet arm

Run on 2026-12-05 (21:25-21:45 UTC) after the slot was confirmed free, through `scripts/txproxy.py` (cap enforced in code, admin methods blocked, `provider`/`model`/`plugin`, `node_config` and `llm` blocks scrubbed from the logs), one test at a time with the CI gltest flags, `--network studionet`, `TEST_WITH_MOCK_LLMS=false`, study key role `studio-tests`.

- **Transactions:** 36 of 40. First run 20 (1 funding, 17 accepted test writes, 2 rejected `InvalidChainId` that are still counted); A5 re-run 16. Requests: 566 + 259. 0 admin methods sent; none was attempted (studionet listed 20 validators on every `sim_getAllValidators` call, so `setup_validators` only read).
- **Amendments:** A4 (the runner's first start crashed before any request: wrong Python) and A5 (6 tests never reached the network because of duplicate contract files in my shared checkout, then re-run in CI's layout within the remaining 20).

| # | Test | First run | A5 re-run | Final | Tx |
|--:|:--|:--|:--|:--|--:|
| 1 | `test_descendant_grant_wait::test_wait_for_descendants_visits_all_finalized_levels` | passed | | passed | 0 |
| 2 | `test_descendant_grant_wait::test_wait_for_descendants_propagates_timeout` | passed | | passed | 0 |
| 3 | `test_utf8_roundtrip_contract_over_rpc` | passed | | passed | 1 |
| 4 | `test_accounts::test_accounts_funding` | passed | | passed | 1 |
| 5 | `test_genvm_smoke_contract` | passed | | passed | 1 |
| 6 | `test_multi_file_contract::test_deploy` | passed | | passed | 1 |
| 7 | `test_deploy_reroute_to::test_schema_of_explicitly_pinned_legacy_contract` | failed: `InvalidChainId` | | **failed (local-only, H2)** | 1 rejected |
| 8 | `test_upgrade_contract::TestUpgradeBasic::test_upgrade_returns_transaction_hash` | error: `InvalidChainId` | | **failed (local-only, H2)** | 1 rejected |
| 9 | `test_company_naming` | passed | | passed | 2 |
| 10 | `test_faucet_eoa_transfer::test_faucet_send_to_eoa` | passed | | passed | 2 |
| 11 | `test_football_prediction_market` | failed: duplicate contract name | passed | passed | 2 |
| 12 | `test_llm_erc20` | failed: duplicate contract name | passed | passed | 2 |
| 13 | `test_payable_escrow::test_payable_deposit` | passed | | passed | 2 |
| 14 | `test_read_erc20` | failed: duplicate contract name | passed | passed | 6 |
| 15 | `test_storage` | passed | | passed | 2 |
| 16 | `test_wizard_of_coin` | failed: duplicate contract name | passed | passed | 2 |
| 17 | `test_intelligent_oracle_factory_pattern` | passed | | passed | 5 |
| 18 | `test_user_storage` | failed: duplicate contract name | passed | passed | 4 |
| 19 | `test_multi_read_erc20` | failed: duplicate contract name | not run: 16 + 5 projected > 20 | not run (budget) | 0 |

Totals over the 19 planned tests: **16 passed, 2 failed (both the local-only chain id), 1 not run (budget).** Every LLM-backed test that ran (company naming, LLM ERC20, football prediction market, wizard of coin, oracle factory) passed on studionet's real validators, once each; flakiness was not measured on studionet (budget).

Static write estimates were low for 3 tests (utf8 roundtrip 1 vs 0, read_erc20 6 vs 2, oracle factory 5 vs 4); the cap was never at risk because the proxy counts what is sent.
