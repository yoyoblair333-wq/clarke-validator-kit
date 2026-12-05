# Pre-registration: Studio's own test suites, replicated at v0.123.6

Committed and pushed before any test of any suite is run. Changes after this commit go to `PREREG_AMENDMENTS.md`, dated, with the reason.

## Question

GenLayer Studio's tests run only in Labs' own CI. Do they pass when someone outside Labs runs them from a clean checkout of the release tag, the way the CI workflows run them? And which of the integration tests can run against the hosted network (studionet) at all?

## Pins

| What | Pin |
|:--|:--|
| Studio | `genlayer-studio` tag `v0.123.6`, commit `41c7366b4384e6d2f50133d51b3c242bf50282af`, shallow clone into `/tmp/w71/src` (deleted at the end) |
| Python | CPython 3.12.13 (CI: `actions/setup-python` 3.12). Dependencies installed from the repo's pinned files with `uv pip` (CI: `pip`); exact versions saved in `data/env/pip-freeze-*.txt` |
| Node | 24.23.0 (CI: `setup-node` 24), from the npm package `node-linux-x64@24` because nodejs.org is not reachable from this sandbox; npm 10.9.9; `npm ci` from the lock file |
| PostgreSQL | 16 (local cluster on 127.0.0.1). CI uses `postgres:12.19-alpine` in Docker. **Deviation:** a Docker client is installed here but no Docker daemon runs (`docker info`: "Cannot connect to the Docker daemon"), so the CI compose files cannot be used |
| Machine | linux x86_64, 2 CPUs, 8 GB RAM (`-n auto` therefore means 2 workers) |

## Test inventory at the tag (counted before running)

| Suite | Files | Test functions (`def test_`) | Note |
|:--|--:|--:|:--|
| `tests/unit` | 97 `test_*.py` (96 with a `def test_`) | 1,596 | backlog said 97 / 1,596 |
| `tests/db-sqlalchemy` | 31 with a `def test_` | 290 | backlog said 19 files; the count of files was wrong, the test count matches |
| frontend `test/unit` (vitest) | 37 | (counted by the runner) | `vitest.config.ts` excludes `test/e2e/**` (7 files) and `test/metamask/**` (2 browser files); 37 + 7 = the backlog's 44 |
| `tests/integration` | 31 `test_*.py` | 102 | the backlog's 119 is the `def test_` count of the whole folder, which includes 17 contract methods named `test_*` inside `icontracts/contracts/error_*.py` |

Pytest counts collected items (parametrised tests expand), so the runner's totals are reported next to the static counts.

## Commands (copied from CI; only reporting flags added)

| Arm | CI source | Command here |
|:--|:--|:--|
| U unit | `.github/workflows/unit-tests-pr.yml:62-65` | `pytest tests/unit --cov=backend --cov-report=xml --cov-branch -n auto` + `--junitxml`, `-p no:cacheprovider` (`scripts/run_unit.sh`). CI does not install `pytest-timeout`; neither does this run, so `timeout = 240` in `tests/unit/pytest.ini` is ignored, as in CI |
| D database | `backend_integration_tests_pr.yml` job `db-integration-test` → `tests/db-sqlalchemy/Dockerfile`: `pytest -svv` with `POSTGRES_URL` | the same `pytest -svv` against local PostgreSQL 16, from the repo root with `PYTHONPATH` = checkout (`scripts/run_db.sh`) |
| F frontend | `frontend-unit-tests.yml`: copy `examples` into `frontend/src/assets/examples`, `npm ci`, `npm run type-check`, `npm run coverage` | the same; `vitest run --coverage` with an added junit reporter (`scripts/run_frontend.sh`) |
| I integration | `backend_integration_tests_pr.yml:264`: `gltest --contracts-dir . --default-wait-retries 140 tests/integration/ -svv -n 8 --dist loadgroup --ignore=tests/integration/test_validators.py` against the local compose stack | see "Integration arm" below |

Every Python run uses `PYTHONHASHSEED=0`.

## Flakiness rule (three runs)

- Unit: the full suite runs twice (run1, run2). Every test that fails or errors in run1 is then run once more alone (run3).
- Database and frontend: the full suite runs once; every test that fails or errors in run1 is run twice more alone.
- A test that fails in all three runs is **deterministic**; one that fails in one or two of three is **flaky**.
- Studionet tests run once (transaction budget); their failures are classified from one run and that is stated.

## Failure classification (every failing or erroring test gets exactly one)

1. **environment**: the failure is caused by something this sandbox has and CI does not, or lacks and CI has (missing service, missing binary, network, Python/Node/PostgreSQL version, no Docker, hosted-network restrictions), and the log shows that cause.
2. **flaky**: by the three-run rule.
3. **test bug**: the product behaves as documented or as the code clearly intends, and the test's expectation, fixture or setup is wrong or depends on CI-only state not stated anywhere.
4. **product bug**: Studio code at the tag does something wrong. Each one gets a minimal reproduction (standard library + the checkout only, where possible) and a separate Bug Report draft in `bug_reports/` (not filed).

When a failure could be "environment" or "product bug", it is reproduced outside the test before it is called a product bug.

## Integration arm

The CI stack (Docker compose: jsonrpc, consensus-worker, PostgreSQL, GenVM, LLM keys) cannot run here. Studio's integration tests can target another endpoint through `TEST_JSONRPC_URL` (`tests/common/request.py:48-62`) and gltest's `--network`/`--rpc-url`.

`scripts/classify_integration.py` (frozen; output `prereg/integration_classification.json`) reads each test's AST and the helpers and fixtures it reaches, and assigns one category:

| Rule | Category | Count | Treatment |
|:--|:--|--:|:--|
| R1 | marked `error_handling` or `gasless` | 25 | deselected by `tests/integration/pytest.ini` (`addopts = -m "not error_handling and not gasless"`) in CI's main job too; not run |
| R2 | calls a method guarded by `require_admin_access` (`backend/protocol_rpc/endpoints.py:468-510`, blocked when `VITE_IS_HOSTED=true`), or is `test_validators.py` | 2 | **not runnable on a hosted network**; listed, not counted as failures |
| R3 | builds an in-process app (FastAPI `TestClient`), no network | 13 | run locally, no studionet: arm a exactly as collected by CI (the package `conftest.py` autouse fixture `ensure_rate_limiting_disabled` posts to `http://localhost:4000/api`), arm b with `--noconftest` |
| R4 | no write call site | 3 | allowed on studionet |
| R5 | has write call sites (deploy, transact, `sim_fundAccount`, `eth_sendRawTransaction`, `sim_upgradeContractCode`) | 59 | at most one per module on studionet, by R6 |

The `setup_validators` and `ensure_validators_exist` fixtures call admin methods only when the network has fewer than 5 validators or when `TEST_WITH_MOCK_LLMS=true`; on studionet the run sets `TEST_WITH_MOCK_LLMS=false` and these are recorded as conditional, not as R2.

**R6, the studionet subset** (`scripts/select_studionet.py` → `prereg/studionet_plan.json`, frozen): all R4 tests, then from each R5 module the test with the fewest static write sites, modules in ascending order of that count, while the projected total stays ≤ 38. Result: 19 tests, projected 34 writes. Over budget, not run: `test_multi_tenant_storage`, `test_log_indexer`, `test_descendant_grants`. Static counts do not expand loops, so they can be low; the cap below is enforced independently.

**Studionet budget: at most 40 transactions, enforced in code.** All traffic goes through `scripts/txproxy.py`. A transaction is any `eth_sendRawTransaction`, `sim_fundAccount` or `sim_upgradeContractCode`. The proxy refuses (never forwards) a body that would take the count past 40, and never forwards an admin method. The runner (`scripts/run_studionet.py`) runs the plan's tests one at a time, sequentially (no `-n 8`: studionet is shared), with the CI flags `--contracts-dir . --default-wait-retries 140 -svv`, `--network studionet --rpc-url <proxy>`, `TEST_JSONRPC_URL=<proxy>`, and skips a test when transactions sent plus its projected writes would pass 40. One `sim_fundAccount` funds the study key (role `studio-tests`) first. Requests are at least 0.5 s apart; 429 / `-32029` back off. `tests/load` is never run. Validator `node_config` blocks are replaced with `<scrubbed>` before logging.

**Scheduling:** studionet is in use by another study. The studionet arm runs only after the slot is confirmed free. If it is not confirmed before the local arms finish, it is reported as prepared, not run.

## Hypotheses

- **H1:** the unit suite passes at ≥ 99% of collected tests at the tag in this clean environment.
- **H2:** at least one integration test assumes a local-only behaviour that studionet does not have. Candidates found while classifying, before any run: `test_upgrade_contract.py` and `test_deploy_reroute_to.py` sign with genlayer-py's `localnet` chain (`create_client(chain=localnet, ...)`) and fund nothing; `sim_config.genvm_executor_selector` is described as "studio-only"; `test_upgrade_without_signature_works_locally`.
- Not a hypothesis, a stated expectation: the database suite passes on PostgreSQL 16 as on 12.19 except where a test depends on version-specific output.

## Negative controls

- **NC1:** in `tests/unit/test_types.py::test_validator_to_dict`, the expected `"stake": 100` is changed to `101`; the test must fail. Unmodified, it must pass.
- **NC2:** unit run1 and run2 (same `PYTHONHASHSEED=0`) must give the same set of passed test ids.
- **NC3:** in the frontend test `test/unit/utils/tokenAmount.test.ts`, `expect(parseGenAmountToWei('-1')).toBeNull()` is changed to `.toBe(1n)`; the file must fail. Unmodified, it must pass.
- **NC4 (studionet arm):** the proxy log must show ≤ 40 transactions and 0 forwarded admin methods.

## Outputs

`data/` raw logs and junit XML per run; `RESULTS.md` tables; `verify.py` recomputes every count from `data/` (standard library only, works from a `git archive` copy); `MANIFEST.sha256`.
