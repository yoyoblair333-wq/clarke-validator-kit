# Replicating GenVM's own test suites at v0.3.0-rc7

> **Note for reviewers.** This is a replication report, not a vulnerability report. I ran GenLayer Labs' own GenVM tests the way the repo and its CI describe, on the public v0.3.0-rc7 release, and sorted every failure by cause. It needs no keys and sends no transactions. Almost every failure here comes from my sandbox (blocked downloads, no DNS, a 6 GiB memory cap), not from GenVM. Where I found something in the tests or tooling themselves, I say so and show the evidence. If the team sees an error or wants wording changed, I will fix it the same day: open an issue or message me on Telegram (@yoyofx333).

**Does GenVM, the engine every GenLayer validator runs, pass its own test suite when someone outside Labs builds it from the public release? Yes, for the part a validator relies on most. Running the release job's own filter against the v0.3.0-rc7 release binaries, 749 of 758 test steps pass and 122 of 125 test files are fully green. Each of the three files that did not pass failed for a sandbox reason I could show. The Python SDK passes 642 tests on Python 3.12.13, but on Python 3.12.3, which the package's `^3.12` pin allows, 373 tests fail and coverage drops under the 75% gate. I also found five places where a test can pass without checking anything, or can never pass: 26 of 958 test cases are in no CI job; the permits test cannot pass as written; all 20 LLM-provider tests report "passed" when no API key is set; the release smoke step counts an LLM module with zero working backends as healthy; and a tag filter written the way the testing doc shows it is silently ignored.**

Date: December 4, 2026. GenVM: `genlayerlabs/genvm` tag `v0.3.0-rc7` = `b84d5b83b54a90ae40070636f285b8e0321abfbe`, the version this kit already pins in [ai-monoculture](../ai-monoculture/) and [docs-vs-code](../docs-vs-code/). Release tarball `genvm-linux-amd64.tar.xz` sha256 `029df682…4cb5`, the same file those studies hashed. Raw logs: [`data/logs/`](data/logs/). Tables: [`data/`](data/). Checks: [`verify.py`](verify.py) (independent re-derivation) and [`tests/`](tests/) (9). Hashes: [`MANIFEST.json`](MANIFEST.json).

## Key numbers

| What | Number | Kind |
|---|---:|---|
| Test cases GenVM's runner knows about (`ya-test-runner show test`) | 958 | observed |
| ...selected by no CI job (bench 5, `tests/cases/claude/` 17, parse_version 3, permits 1) | **26** | read from CI config + inventory |
| Release-job filter `integration & stable & !bench`: planned steps | 758 | observed |
| ...passing (626 printed + 123 prepare steps the runner passes silently) | **749** | observed |
| ...failed / skipped because a dependency failed | 3 / 6 | observed |
| Test files in that filter / fully green | 125 / **122** | observed |
| `exploits/oom` step failing when its `s` and `v` steps run in parallel / one at a time | 3 of 3 reruns / 0 of 2 | observed |
| Python SDK, as CI runs it, Python 3.12.3 | 5 errors (collection stops) | observed |
| ...continuing past collection errors, 3.12.3 | 373 failed, 263 passed, coverage 73.76% (gate 75%) | observed |
| ...same packages on Python 3.12.13 | 642 passed, 3 errors (model download), coverage 82.61% | observed |
| GenVM modules Rust tests (lib + 7 test files) | 78 passed, 9 failed (all 9: no DNS in sandbox) | observed |
| ...LLM-provider tests that print "skipping test: API key is not set" and report passed | 20 of 20 | observed |
| Release smoke step (`genvm-modules llm --allow-empty-backends`, 5 s) | exit 124 = pass, while logging `no valid backend detected` | observed |
| Second run of `post-install.py` on the same install | exit 1, `MemoryError: std::bad_alloc` | observed |
| Studionet transactions sent | 0 | n/a |

## How this differs from existing kit work

| Study | What it tested | What this one adds |
|---|---|---|
| [replicate-genlayer-py](../replicate-genlayer-py/) | The Python **client** SDK (`genlayer-py`): unit suite offline, contract e2e against hosted studionet. | A different repo and layer: the **GenVM engine** itself (wasm executor, LLM/web modules, manager, the in-contract `genlayer` std library), run locally from the release binaries. One link between them: the runner hash `py-genlayer:1jb45aa8…` that study found studionet accepts is one of the two `py-genlayer` runners in the rc7 `genvm-runners-all.tar.xz`; the rc7 executor resolves `py-genlayer:latest` to the other one, `1zr6nqk5…` (logged in `release_preset.log`). |
| [fee-simulator](../fee-simulator/) (the Labs replication) | The fee-distribution simulator's pytest suite. Found invariant checks whose return value the tests ignore, so they never fail. | The same "never enforced" lens on a much bigger suite, with different mechanisms: tests that skip but report passed, a test that cannot pass because nothing runs it, snapshot files written on first run, and a filter form that is ignored. |
| [determinism-replay](../determinism-replay/) | Re-executed studionet transactions in the **genlayer-test direct mode** (CPython, no GenVM) and compared result bytes and state hashes with the chain. | Runs the **real GenVM wasm executor** against Labs' own committed expected outputs (`.stdout` semantics and `.hash` files). 749 release steps reproduced those on a machine Labs does not control, so the release binary's deterministic results are not tied to Labs' CI hosts. It does not touch on-chain data. |

## Method

I followed the repo's documents in this order: `README.md` "Building from source", `doc/contributing/tests.md`, and the CI scripts the workflows call (`support/ci/pipelines/`). The from-source build needs nix (`nix develop .#mock-tests`). That could not work here because `cache.nixos.org` is blocked, and a plain `ninja -C build all/bin` ran out of disk ([`ninja_build_attempt.log`](data/logs/ninja_build_attempt.log)). So I used the route GenVM's own **release job** uses (`.github/workflows/release.yaml`, job `test-linux-amd64`): unpack the three published artifacts into `build/out`, run `post-install.py`, run the smoke step, then run `ya-test-runner` with `tests/presets/release.txt`. I made two changes, both with the runner's documented options, and edited no repo file:

1. `--no-manager`, with a manager I started myself (`scripts/run_release_preset.sh`). Without it the runner's manager service also starts the LLM module, and that module refuses to start with no keys (`Starting module Llm failed: 500 {'error': 'no valid backend detected'}`). Stable tests send `no_modules: true`, so they do not need it.
2. Tag filters go after `run`, the form the CI scripts use (see finding F5).

Separately, I ran:

- The Python SDK suite, the way `support/ci/pipelines/src/test-python.sh` runs it (`poetry install --with dev`, `poetry run -- pytest`), on the system Python 3.12.3. I then ran the same installed packages under CPython 3.12.13, plus a 6-line CPython reproducer (`scripts/pep695_repro.py`).
- The GenVM modules Rust tests (`cargo test --features vendored-lua --lib --tests`). The nix shell normally provides `LSQLITE3_SRC`. Instead I linked the `liblsqlite3_bundle.a` that the release tarball ships, which is the `LSQLITE3_PREBUILT` path in `modules/implementation/build.rs`.
- Module start-up checks without keys (`scripts/module_selfcheck.sh`): the release smoke step plus four variants.
- Every tier with no filter, as an inventory of what fails in a keyless sandbox, and the 26 cases no CI job runs.
- The permits test in isolation. To find out whether it is the test or the manager that is broken, I applied a probe patch to the throwaway clone in `/tmp` ([`data/permits_probe_fix.diff`](data/permits_probe_fix.diff)), ran it, and reverted.

| Item | Value |
|---|---|
| Machine | 2 vCPU, 8 GiB RAM, 6 GiB memory cgroup ([`toolchain.log`](data/logs/toolchain.log)) |
| Toolchain | rustc/cargo 1.97.0, CPython 3.12.3 / 3.12.13 / 3.13.18, poetry 2.4.3, ruby 3.3.6, ninja 1.11.1, wabt 1.0.34, ya-test-runner 0.1.0 (from the repo) |
| Artifacts | `genvm-linux-amd64.tar.xz` `029df682…`, `genvm-linux-amd64-executor.tar.xz` `2ed7d6b0…`, `genvm-runners-all.tar.xz` `e218a185…` ([`release_artifacts.sha256`](data/logs/release_artifacts.sha256)) |
| Blocked hosts (sandbox) | `storage.googleapis.com` (runner CDN), `cache.nixos.org`, `huggingface.co`, `static.rust-lang.org`, Docker Hub, and all local DNS ([`env_probe.log`](data/logs/env_probe.log)) |
| When | 4 December 2026, about 19:55–20:55 UTC |

## Results

### 1. Release-job filter on the release binaries (`integration & stable & !bench`)

| | Steps |
|---|---:|
| Planned | 758 |
| Passed (printed) | 626 |
| Passed (`prepare` steps; the runner prints these only when they fail) | 123 |
| Failed | 3 |
| Skipped, dependency failed | 6 |

Per step: [`data/release_preset_results.csv`](data/release_preset_results.csv). The 9 steps that did not pass come from 3 files:

| File | Steps | Cause | Kind |
|---|---|---|---|
| `stable/storage/storage_dyn_array_rust` | prepare ✗, 3 skipped | `cargo build --target wasm32-wasip1` needs the wasm std library, and `rustup target add wasm32-wasip1` could not download it | env |
| `stable/storage/storage_root_rust` | prepare ✗, 3 skipped | same | env |
| `stable/exploits/oom` | `0s` ✗ (`l`, `v` passed) | The kernel's memory cgroup killed genvm at 2.9 GB RSS while the `s` and `v` steps ran at the same time (dmesg). The expected output is `VMError("exit_code 1")`. Reruns: one of the two parallel steps failed 3 of 3 times. Run one at a time, both passed (2 of 2). | env (6 GiB cap) |

Every step that ran compared its output against Labs' committed `.stdout` and `.hash` files, and none of them disagreed. No snapshot files were missing in this filter (the run wrote no new file; [`git_status_after_runs.txt`](data/logs/git_status_after_runs.txt) shows the one file written by the unfiltered run).

### 2. Python SDK (`runners/genlayer-py-std`, what contracts import as `genlayer`)

| Run | Result | Coverage |
|---|---|---:|
| CI command, Python 3.12.3 | collection stops: 5 errors (3 × huggingface.co, 2 × `NameError: name 'S' is not defined` in `test_storage_vecdb*.py`) | n/a |
| + `--continue-on-collection-errors`, 3.12.3 | **373 failed**, 263 passed, 5 errors. All 373 failures are `test_run_fuzz_for_coverage` (the vec_db fuzz corpora) with the same `NameError` | 73.76% (fails the `--cov-fail-under=75` gate) |
| Same packages, CPython 3.12.13 | 3 errors (huggingface.co only) | n/a |
| + `--continue-on-collection-errors`, 3.12.13 | **642 passed**, 3 errors | 82.61% |

Root cause, shown in isolation by [`pep695_repro.py`](scripts/pep695_repro.py) ([output](data/logs/pep695_repro.txt)): a class with PEP 695 type parameters (`class VecDB[T, S, V, D]`) in a module with `from __future__ import annotations` makes `typing.get_type_hints` raise `NameError` on 3.12.3, but not on 3.12.13 or 3.13. This matches CPython issue gh-114053, whose 3.12 backport [python/cpython#118104](https://github.com/python/cpython/pull/118104) is the change that took effect in 3.12.4 (the PR thread describes it as fixing a "bad interaction of PEP-695, PEP-563 and get_type_hints"). `genvm-sdk-python`'s `pyproject.toml` asks for `python = "^3.12"`, which allows 3.12.0–3.12.3. CI uses nix's `python312`; I did not check which patch release that is (**unverified**).

### 3. GenVM modules (LLM, web, scripting) Rust tests

78 passed, 9 failed. Per test binary: lib 22/3, `lsqlite3` 3/0, `overloaded` 1/0, `providers` 20/0, `rat` 30/0, `request_localhost` 1/3, `timeout` 1/0, `dflt_requests` 0/3. All 9 failures are DNS: 6 call `test-server.genlayer.com` and 3 use `localhost.direct`, a public name that resolves to 127.0.0.1. This sandbox has no local DNS (`getent` fails for both). One of them, `test_filtering_resolver_rejects_loopback_host`, checks that the web module refuses hosts that resolve to loopback. Here it failed before the filter was reached (`SENDING_REQUEST` instead of `ADDRESS_FORBIDDEN`), so **that protection was not tested by this run**.

### 4. Module start-up self-checks, no keys ([`module_selfcheck.log`](data/logs/module_selfcheck.log))

| Check | Exit | Notes |
|---|---:|---|
| S1 release smoke step: `llm --allow-empty-backends`, 5 s | 124 | The release job counts 124 as pass. The log shows a warning for each of anthropic, google, heurist and xai, then `error: no valid backend detected` and `no provider with json support detected` |
| S2 `llm`, default config, no flag | 1 | `Error: no valid backend detected` (the correct refusal) |
| S3 `web`, default config | 124 | starts |
| S4 `llm`, missing config file | 1 | `Error: loading config` |
| S5 `manager` | 124 | starts |

### 5. Everything else (no filter; keyless sandbox)

[`data/full_suite_results.csv`](data/full_suite_results.csv): 652 printed passes, 54 failures, 98 skipped. Every unstable and semi-stable LLM/web test failed with `modules are required but not running`. That is expected: the run had no keys and no webdriver image, so those tiers say nothing about GenVM here. The rest:

- Executor and interface Rust tests: 20 of 20 pass (calldata, common, sdk-rs, the executor lib, the two runner tools).
- Fuzz targets: `cargo-afl` is not installed (env).
- The modules crate inside the runner: `LSQLITE3_SRC` is unset outside nix (env). See result 3 for the workaround.

## Findings in the tests themselves (constructive; none is a GenVM runtime bug)

| # | Finding | Evidence | Suggested fix |
|---|---|---|---|
| F1 | **26 of 958 cases are in no CI job.** CI runs `rust.txt` (queue), `rust-fuzz.txt` (queue) and `release.txt` (release), plus the Python suite directly. Bench (5) is excluded everywhere, `parse_version` (3) and `permits` (1) carry neither `rust` nor `integration`, and `tests/cases/claude/` (17) is tagged `fuzz integration`. `rust.txt` excludes `fuzz`, and `rust-fuzz.txt` needs `rust`. | [`ci_coverage.csv`](data/ci_coverage.csv); `parse_logs.py` header lists the job → preset map | Tag `parse_version`/`permits` `integration`, or add them to a preset; decide whether `claude/` should run |
| F2 | **The permits test cannot pass as written.** It calls `base_host.run_genvm` without the required `bucket_totals` argument. The `TypeError` is swallowed by `except Exception: pass`, so no genvm ever starts, and it fails with "permits were not consumed". After adding that one argument it still fails, this time because its raw `POST /genvm/run` lacks `initial_time_units_allocation`. The manager answers `500 field missing` at once, and the test reads that as "did not block". With both fixed, it **passes**: the manager does block when permits run out. | [`permits_signature_check.txt`](data/logs/permits_signature_check.txt), [`permits_probe_step1…`](data/logs/permits_probe_step1_bucket_totals.log), [`permits_probe_step2…`](data/logs/permits_probe_step2_all_fields.log), [`permits_probe_fix.diff`](data/permits_probe_fix.diff) | Apply the two field additions (minus my logging line); add `integration` so CI catches drift |
| F3 | **LLM-provider tests pass without testing.** `providers.rs` returns `Ok(())` after printing "skipping test: API key is not set" (L134, L206). All 20 report passed in 0.01 s with no keys. CI's queue passes the keys as secrets, but any run without them, such as a fork, goes green. The `xai` and `atoma` tests are commented out (L477, L481), although xai is enabled in the shipped default LLM config ([ai-monoculture](../ai-monoculture/)). | [`modules_providers_nocapture.log`](data/logs/modules_providers_nocapture.log) | Use `#[ignore]` or an explicit skip status, and fail in CI when a key is missing; re-enable xai |
| F4 | **The release smoke step counts a module with no working backend as healthy.** `timeout 5 … --allow-empty-backends … \|\| test $? -eq 124` passes while the module logs `no valid backend detected`. It checks that the process stays up for 5 s, not that the shipped config resolves a backend. | S1 above | Also run S2 with keys and expect exit 124 |
| F5 | **A filter placed before `run`, as `doc/contributing/tests.md` shows it (`ya-test-runner --filter-tag 'stable' run`), is silently ignored.** The plan is identical to the unfiltered one (958 vs 958; placed after `run`: 758). `run` re-adds the filter options through `parents=[filter_parser]`, so the subparser's defaults (`.*`, `true`) overwrite the values parsed before it. CI puts the filter after `run`, so CI is not affected. | [`plan_filter_before_run.txt`](data/logs/plan_filter_before_run.txt) vs [`plan_filter_after_run.txt`](data/logs/plan_filter_after_run.txt) | Use `argparse.SUPPRESS` defaults on the subparser, or fix the doc |
| F6 | **Missing snapshots are written, not failed.** If a `.stdout` or `.hash` file is absent, `integration.py` writes it and passes (L751, L785). The release filter wrote none, but the unfiltered run created `stable/bench/read_tree_map.0.hash`. Unstable tests also get 3 attempts (L920). | [`autowritten_read_tree_map.0.hash`](data/logs/autowritten_read_tree_map.0.hash) | Fail on a missing snapshot unless an `--update` flag is given |
| F7 | **The Python package allows a Python that breaks it** (`^3.12` includes 3.12.0–3.12.3). | result 2 | `python = ">=3.12.4,<4"` |
| F8 | **Small tooling drift.** (a) Running `post-install.py` a second time on the same install crashes in LIEF's ELF writer (`MemoryError: std::bad_alloc`, exit 1). The binary was left unchanged and still runs. (b) `./configure.rb` (README build step 5) regenerates `executor/crates/sdk-rs/src/abi/consts.rs` with `impl Into<String> for VmError`, while the committed file has `impl From<VmError> for String`. The template is `executor/codegen/templates/rs.rb` L133, so a configure leaves the tree dirty. | [`post_install_run2.log`](data/logs/post_install_run2.log), [`configure_codegen_drift.diff`](data/logs/configure_codegen_drift.diff) | Skip patching when already patched; update the template |

## Root causes at a glance

| Cause | Where it showed | Kind |
|---|---|---|
| Runner CDN, nix cache, Hugging Face, rustup, Docker Hub blocked | from-source build, embeddings tests, `*_rust` cases, webdriver tier | env |
| No local DNS | 9 modules tests | env |
| 6 GiB memory cgroup | `exploits/oom` under parallel load | env |
| No LLM keys / webdriver | unstable + semi-stable tiers | env (by design) |
| CPython 3.12.3 `get_type_hints` bug | 373 failures + 2 collection errors in the Python SDK | env, plus a packaging gap (F7) |
| Stale test code | permits test (F2) | real test bug |
| Tests or checks that cannot fail | F3, F4, F6 | test-design gap |
| Docs vs tool | F5, F8b | doc gap |

**Real GenVM runtime bugs found: none.**

## Limits

- **Not built from source.** The nix route needs `cache.nixos.org`, and a plain `ninja` build ran out of the sandbox's disk. I tested the published release binaries, exactly as Labs' release job does. That shows the release passes its own tests on another machine. It does not show the release was built from this tag.
- **Node v0.6.x bundles GenVM v0.6.0-rc17**, which has no public source or release (see [docs-vs-code](../docs-vs-code/)). Everything here is about v0.3.0-rc7, the newest public GenVM release.
- Not run: the LLM/web integration tiers (no keys, no webdriver image), fuzzing (no AFL), the three embeddings test files (no Hugging Face access), the two Rust-contract cases (no wasm32 std), arm64 and macOS jobs.
- `exploits/oom` was classified as env because it passes when run alone and the kernel log shows a cgroup kill. I did not rerun it on a machine with more memory.
- The nix `python312` patch version CI uses is unverified (F7 rests on the `pyproject.toml` range, not on CI failing).
- The loopback filter test (result 3) did not run past DNS, so that protection is untested here.

## Reproduce

```bash
./run_all.sh            # offline: logs -> tables -> MANIFEST.json -> verify.py -> pytest (seconds)
./run_all.sh --rerun    # whole replication via scripts/replicate.sh (~45 min, ~15 GB disk, no keys)
```

`scripts/replicate.sh` clones GenVM to `$WORK` (default `/tmp/rgv-work`), downloads the three release artifacts, and runs every step above in order. Nothing is written inside this kit. `verify.py` re-derives every number in **Key numbers** from the raw logs with its own code and prints PASS/FAIL. `tests/` checks the parser and recomputes every hash in `MANIFEST.json`.

Current `verify.py` result: **PASS, 25/25 checks**.

## Verified vs not

| Claim | Status |
|---|---|
| Release-filter counts (749/758, 122/125 files), per-step causes | **Verified** from logs; `verify.py` |
| `exploits/oom` failure is a memory-cgroup kill | **Verified** (dmesg line and serial reruns); not rerun on a bigger machine |
| Python 3.12.3 vs 3.12.13 results and the CPython reproducer | **Verified** |
| gh-114053 / PR #118104 is the CPython fix | **Matches** the PR description and the 3.12.3→3.12.4 boundary; I did not bisect CPython |
| CI's nix Python version | **Not verified** |
| F1 (26 cases in no CI job) | **Verified** from the workflow files and presets at the tag |
| F2 permits test is stale, and passes once both call sites are updated | **Verified** (probe patch in a throwaway clone, reverted) |
| F3, F4, F5, F6, F8 | **Verified** from logs and source lines cited |
| Modules failures are DNS-only | **Verified** for all 9 (error text names the unresolvable host) |
| Loopback/SSRF filter works | **Not tested** here |
| Results apply to node-bundled GenVM v0.6.0-rc17 | **Not verified** (no public source) |
