# Replicating the genlayer-py test suites, then running its contract tests on studionet

I ran the three test suites in GenLayer Labs' Python SDK, [genlayerlabs/genlayer-py](https://github.com/genlayerlabs/genlayer-py), at commit `38dc2be` (main, 1 December 2026). I ran each one the way the repo's docs describe, then pointed the contract end-to-end suite at the hosted studionet. The offline unit suite passes: 420 of 420. The contract suite fails all 11 of its studionet tests, and every one fails before a contract is created. Three outdated things in the tests cause this. The tests send no fees, and studionet now rejects that with `FeesDistributionMissing`. Their contracts declare a `py-genlayer:test` runner, which studionet rejects. They also use the old contract API. When I fixed all three from outside the repo, 8 of 11 passed. The other 3 need fixtures ported by hand. The suite is not run in CI, and that is why this went unnoticed. A draft issue is below. It has not been filed.

| | Result |
|---|---|
| Unit suite (as CI runs it) | **420 passed**, 12 deselected, 0 failed (1.4 s) |
| Smoke suite (`-m testnet`, Clarke + Bradbury) | 12 failed: **environment**. This sandbox can't reach `rpc.testnet-chain.genlayer.com` |
| Contract e2e on studionet, as documented | **0 / 11 passed**: 11 × `FeesDistributionMissing` revert (26 s) |
| + fees injected | 0 / 11: every deploy finalizes with a leader ERROR (runner rejected, see probe A) |
| + runner `:test` → `:latest` | 0 / 11: `:latest` is rejected too (probes B, C); 1 Studio DB error |
| + pinned runner + current contract API (mechanical) | 4 / 11 in one pass. Reruns took it to 7 / 11; the 3 that moved had hit a shared-IP rate limit |
| + Studio per-call fee quote for writes that emit messages | **8 / 11** |
| Not passing, and why | `log_indexer` (embeddings lib `:test` runner), `multi_file_contract` (zip `runner.json` `py-genlayer-multi:test`), `intelligent_oracle_factory` (child-contract code passed as an argument still has `:test`). All three are outdated fixtures that I did not port. |
| Real SDK defects found | 1 at the SDK/Studio boundary (a default call is rejected). It is already reported upstream for Studio Next; **new:** hosted studionet 61999 and PyPI 0.19.2 are affected too. Plus 1 docs defect. |

## Why this repo

The fee-simulator suite has already been submitted, so I needed a different repo. genlayer-py is what every Python user and gltest build on. Its `tests/e2e` suite deploys real contracts to a network and is parametrised over `localnet`, `studionet` and `testnet`. That makes it the Labs suite that touches live network behaviour most directly. According to [`docs/contributing/howto/testing.md`](https://github.com/genlayerlabs/genlayer-py/blob/38dc2bec7d739f546f25a9b9d31959dc5c61b435/docs/contributing/howto/testing.md), it also runs in **no** CI job, so it is the suite most likely to have drifted.

## Method

| Item | Value |
|---|---|
| Repo / commit | `genlayerlabs/genlayer-py` @ `38dc2bec7d739f546f25a9b9d31959dc5c61b435` (main, 2026-12-01), package version `0.20.0-rc.1` |
| Cross-check | genlayer-py **0.19.2** (latest on PyPI) for the headline repro |
| Toolchain | uv 0.11.32, CPython 3.12.3, pytest 8.3.3, web3 7.13.0 (`uv sync` from the repo's `uv.lock`) |
| Network | hosted studionet `https://studio.genlayer.com/api`, chain id `0xf22f` (61999). `sim_getFeeConfig` reports `enabled: true` |
| Accounts | the suite's own: a fresh in-memory `create_account()` per test. No keys were read, printed or committed. Testnet-marked cases (they need funded keys) were not run |
| When | 4 December 2026, 02:20–04:50 UTC |

Commands, exactly as documented:

```bash
uv run pytest tests/unit --disable-warnings -m "not testnet"    # Tests workflow
uv run pytest tests/unit/smoke -v -m testnet                      # Smoke workflow
uv run pytest tests/e2e -m studionet -v                           # contract e2e, studionet target
```

To find each root cause, I ran the e2e suite again with `scripts/studio_compat.py`. It is a pytest plugin, loaded with `-p studio_compat`, so **no repo file was edited**. It switches on one fix at a time:

- `COMPAT_FEES=1`: when a test leaves `fees` out, it passes `client.estimate_transaction_fees()`.
- `COMPAT_RUNNER=1|pin`: it rewrites the runner tag to `:latest`. With `pin`, it uses the hash that `genlayer-project-boilerplate` pins and applies a 7-rule mechanical port to the current contract API (`gl.contract.Contract`→`gl.Contract`, `gl.storage.DynArray`→`DynArray`, and so on).
- `COMPAT_WRITE_ESTIMATE=1`: writes use `client.estimate_transaction_fees_for_write()`, which is Studio's per-call quote and sizes `messageAllocations`.
- It also prints the leader's result payload for every receipt, so the root cause shows up even when pytest truncates the assert.

## Results

### Per test (studionet)

| Test | As documented | + fees | + `:latest` | + pin + API port | Final (+ per-write quote, reruns) |
|---|---|---|---|---|---|
| football_prediction_market | revert `FeesDistributionMissing` | deploy fails ² | deploy fails ² | **pass** (191 s) | pass |
| llm_erc20 | revert | deploy fails ² | DB error ¹ | **pass** (251 s) | pass |
| multi_read_erc20 | revert | deploy fails ² | deploy fails ² | **pass** (434 s) | pass |
| read_erc20 | revert | deploy fails ² | deploy fails ² | **pass** (372 s) | pass |
| storage | revert | deploy fails ² | deploy fails ² | sim_getFeeConfig failed ¹ | **pass** (87 s, rerun) |
| user_storage | revert | deploy fails ² | deploy fails ² | rate limit ¹ | **pass** (197 s, rerun) |
| wizard_of_coin | revert | deploy fails ² | deploy fails ² | sim_getFeeConfig failed ¹ | **pass** (95 s, rerun) |
| multi_tenant_storage | revert | deploy fails ² | deploy fails ² | write stuck in `processing` → NO_MAJORITY → canceled | **pass** with per-write quote (372 s) |
| intelligent_oracle_factory | revert | deploy fails ² | deploy fails ² | DB error ¹ / factory write canceled | factory write now finalizes. The child oracle never deploys (its code has `:test`) |
| log_indexer | revert | deploy fails ² | deploy fails ² | `invalid_contract malformed_runner` (embeddings lib `:test`) | not ported |
| multi_file_contract | revert | deploy fails ² | deploy fails ² | `invalid_contract runner malformed` (zip `runner.json`) | not ported |

² The deploy transaction is accepted and finalizes, but the leader result is ERROR, so the test fails at its first `assert tx_execution_succeeded(<deploy receipt>)`. The leader payload `invalid_contract runner malformed` shows in the printed receipts of these logs, but pytest truncates the per-test assert messages, so I can't attribute it to each test from the log. I confirmed it in isolation for the Storage contract, variants A–C below.

¹ Studio-side errors: `Rate limit exceeded: 300 requests per minute` (-32029), `Internal database error` (-32603), and `sim_getFeeConfig` failing. I counted the suite's own traffic with `scripts/rpc_counter.py` at 12–22 requests/minute (`logs/09`, `logs/12`). The limit was hit because this sandbox shares one egress IP. All three tests passed on rerun.

### Which runner header studionet accepts today (`logs/06`)

This is the Storage contract from the suite, deployed with estimated fees:

| Variant | Leader result |
|---|---|
| A `py-genlayer:test` + old API (the suite as-is) | `contract_error: invalid_contract runner malformed` |
| B `py-genlayer:latest` + old API | `invalid_contract runner malformed` |
| C `py-genlayer:latest` + current API | `invalid_contract runner malformed` |
| D `py-genlayer:1jb45aa8…` (the boilerplate's pin) + current API | **SUCCESS**, `get_storage → 'hello'` |
| E `py-genlayer:1jb45aa8…` + old API | `contract_error: exit_code 1` |

## Failure analysis

| # | Cause | Tests hit | Class |
|---|---|---|---|
| F1 | A deploy or write sent with no `fees` is reverted by Studio's consensus contract with `FeesDistributionMissing`. The SDK's default, `fees=None`, encodes a zero distribution with `feeValue 0`. Studionet has fee admission switched on, and its `sim_getFeeConfig` even publishes `defaultFees`. PyPI 0.19.2 behaves the same way. | 11 / 11 | **SDK/Studio boundary defect**, plus outdated tests. Known upstream for Studio Next (chain 61997): genlayer-cli#421 (open). Fixes were proposed in genlayer-py#117 and genlayer-testing-suite#121, and both were closed **unmerged** on 2026-11-09. **New here:** hosted studionet (61999) now enforces it too, and so does the current PyPI release. |
| F2 | The fixtures declare `py-genlayer:test`. Studionet rejects that runner, and `:latest` as well (variants A–C). Only a pinned hash works. | 11 / 11 once F1 is fixed | **Outdated test** (fixtures). The rejection of `:latest` on studionet is worth confirming with Labs. Their own boilerplate pins a hash. |
| F3 | The fixtures use the pre-v0.3 contract API (`import genlayer as gl`, `gl.contract.Contract`, `gl.storage.*`, `gl.contract.get_at/deploy`). Under a current runner they fail with `exit_code 1` (variant E). | 11 / 11 | **Outdated test** |
| F4 | Writes that emit a message (`get_at(...).emit()` and `gl.contract.deploy` in a write) are accepted. The leader runs them successfully, but they never finalise: they sit in `processing`, then go to NO_MAJORITY and **canceled** even after 180 s of polling (`logs/10`, `logs/11`). That happens when the fee object has no `messageAllocations`. With Studio's per-call quote (`messageAllocations = 1`), `multi_tenant_storage` passes. | 2 | **Outdated test**. SDK usability note: such a write is not refused at submission; it fails minutes later. |
| F5 | The smoke suite reaches `rpc.testnet-chain.genlayer.com`, and this sandbox's proxy blocks that host (`403 … not on the allow list`). | 12 / 12 smoke | **Environment.** The smoke workflow is advisory (`continue-on-error`) and, by its own comment, skipped on v0.19/v0.20 PRs |
| F6 | Studio rate limit, `Internal database error`, `sim_getFeeConfig` failures | 5 runs, 0 after rerun | **Environment / flaky** (shared egress IP) |
| F7 | `log_indexer` (`py-lib-genlayer-embeddings:test`), `multi_file_contract` (zip with `py-genlayer-multi:test`), and the oracle child code passed as a constructor argument | 3 | **Outdated test**, left unported (my plugin rewrites only top-level single-file code) |

Side finding (docs): the README's "Writing a transaction" example at this commit would not run. It passes a non-existent `transaction=` argument to `write_contract`. It uses `//` comments inside Python. It calls `wait_for_transaction_receipt(hash=…)`, but the parameter is `transaction_hash`. On studionet it would also hit F1.

## Draft issue (not filed)

**Repo:** genlayerlabs/genlayer-py
**Title:** Contract e2e suite fails 11/11 on hosted studionet: default `fees=None` reverts with `FeesDistributionMissing`, and fixtures use the rejected `py-genlayer:test` runner and pre-v0.3 API

> **Summary.** At `38dc2be` (0.20.0-rc.1), `uv run pytest tests/e2e -m studionet` fails all 11 tests in about 26 s, each with
> `GenLayerError: Transaction reverted: … to consensus contract 0xb7278A61aa25c888815aFC32Ad3cC52fF24fE575 was reverted. FeesDistributionMissing`.
> The suite isn't in CI (docs/contributing/howto/testing.md), so this has gone unnoticed. Hosted studionet (chain 61999) reports `sim_getFeeConfig.enabled = true`. The same revert happens with genlayer-py **0.19.2 from PyPI**. This looks like the issue reported for Studio Next in genlayer-cli#421, now reaching hosted studionet. The SDK-side fix (#117) was closed without merging.
>
> **Minimal reproduction** (fresh in-memory account, no keys):
> ```python
> from genlayer_py import create_account, create_client
> from genlayer_py.chains import studionet
> code = open("tests/e2e/contracts/storage.py").read()
> a = create_account(); c = create_client(chain=studionet, account=a)
> c.deploy_contract(code=code, account=a, args=["hello"])
> # -> GenLayerError … reverted. FeesDistributionMissing
> c.deploy_contract(code=code, account=a, args=["hello"], fees=c.estimate_transaction_fees())
> # -> accepted, but the leader returns {"status": "contract_error", "payload": "invalid_contract runner malformed"}
> ```
>
> **Three layers, found by fixing one at a time from a pytest plugin (no repo edits):**
> 1. No fees → `FeesDistributionMissing` (11/11).
> 2. Fixtures declare `# { "Depends": "py-genlayer:test" }`. Studionet answers `invalid_contract runner malformed` for `:test` and also for `:latest`. Only a pinned hash (the boilerplate's `1jb45aa8…`) deploys.
> 3. Fixtures use the pre-v0.3 API (`import genlayer as gl`, `gl.contract.Contract`, `gl.storage.DynArray`, `gl.contract.get_at`, `gl.contract.deploy`). With the pinned runner they fail with `exit_code 1`.
>
> With all three fixed mechanically, 8/11 pass. Two of them (`multi_tenant_storage`, `intelligent_oracle_factory`) also need `messageAllocations`: without them, the message-emitting write is accepted, the leader succeeds, then it goes to NO_MAJORITY and is **canceled**. With `estimate_transaction_fees_for_write()` they finalize. The remaining 3 need their fixtures ported (`log_indexer` embeddings dependency, the `multi_file_contract` zip `runner.json`, and the oracle child code).
>
> **Suggested fixes.**
> (a) Decide the default for omitted fees on fee-enabled Studio chains: either revive #117's "omitted → canonical estimate", or document that `fees` is required and make the error say so.
> (b) Re-pin the e2e fixtures to a current runner hash and port them to the current API.
> (c) Use `estimate_transaction_fees_for_write` for the message-emitting tests.
> (d) Add a scheduled, advisory studionet e2e job, like the smoke job.
> Optional: refuse or warn at submission when a write will emit messages without `messageAllocations`.
>
> Logs, plugin and probes: <link to this folder>.

## Reproduce

```bash
scripts/run_all.sh /tmp/replicate-genlayer-py      # clones genlayer-py, checks out 38dc2be, runs steps 1–8
```

Each studionet step takes 0.5–35 min, mostly time spent waiting for finalisation. The single-purpose scripts:

| File | Purpose |
|---|---|
| `scripts/run_all.sh` | Every run in this README, in order, writing to `logs/` |
| `scripts/studio_compat.py` | pytest plugin with switchable fixes (`COMPAT_FEES`, `COMPAT_RUNNER`, `COMPAT_WRITE_ESTIMATE`, `COMPAT_RETRIES`), plus leader-payload printing |
| `scripts/repro_fees_missing.py` | Minimal repro of F1. `--with-fees` shows F2 |
| `scripts/probe_runner_api.py` | Header/API variants A–E (`logs/06`) |
| `scripts/dump_receipt.py` | Dumps one fee-funded deploy receipt, including the leader result |
| `scripts/rpc_counter.py` | pytest plugin that counts the SDK's RPC calls per method |
| `scripts/classify_log.py` | Summarises the cause of each test in a `-v` log |
| `logs/01`–`14` | Raw output of every run (unit, smoke, e2e variants, reruns, probes) |

## Limits

- **Testnet not exercised from here.** The sandbox proxy blocks the Bradbury/Clarke RPC, so the 12 smoke tests and the `-m testnet` e2e cases were not run. Those cases also need funded keys, and I used none.
- The "8 / 11" uses **my** mechanical API port and a runner pin taken from another Labs repo. It shows that the SDK's deploy, read, write and message paths work on studionet. It does not show that Labs' fixtures are correct.
- Some passes came from single-test reruns made after the Studio rate limit or DB errors. Nothing was run more than twice, so I make no claim about flakiness rates.
- `py-genlayer:latest` being rejected was seen on hosted studionet on 4 December 2026. It may be a deliberate Studio policy.
- Upstream context comes from GitHub search (cli#421, py#117, gltest#121: state and merge status). I did not read the PR diffs.
- `logs/09-rpc-count-wizard.log` shows 0 requests because of a counter bug that I fixed before `logs/09-rpc-count-multi-tenant.log` and `logs/12`. The test result in it is valid.
