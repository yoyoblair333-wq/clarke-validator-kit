# Results: GenVM release suite at v0.6.0-rc17

All numbers are recomputed by `verify.py` from `data/`. The pre-registration is `PREREG.md` (commit `0059da3d`, sha256 `584cb6e6…90a8`). One amendment, A1 in `PREREG_AMENDMENTS.md`: rc19 was not run because of the disk limit, and the sources are compared instead.

## Release job, amd64-linux cell, on the published tarballs

| Cell step | Result |
|---|---|
| Extract `genvm-amd64-linux.tar.xz` `e3066713…24d9` + `genvm-universal.tar.xz` `b786dafe…01f7` into `build/out` | 1,791,158,135 bytes; executors v0.2.17, v0.3.0, v0.4.0-rc1 |
| `genvm-post-install --precompile=true` | exit 0 (1,185 s); about 1.74 GB of precompiled caches |
| Smoke: `timeout 5 genvm-modules llm --allow-empty-backends …` | exit 124 = pass (see F4) |
| `genvm-tool configure` | exit 0 |
| `genvm-tool test run --ci --filter-tag "integration & stable & !bench"` | exit 1: 3,542 passed, 12 failed, 22 skipped |

The runner was started with CI's exact argv. The `--no-manager` fallback was not needed, because the release filter starts the manager but no LLM or web module.

### Per-step outcome (3,576 planned steps)

| Area | Planned | Passed | Failed | Skipped |
|---|---:|---:|---:|---:|
| executors/v0.2.x | 704 | 703 | 1 | 0 |
| executors/v0.3.x | 1,347 | 1,330 | 6 | 11 |
| executors/v0.4.x | 1,422 | 1,406 | 5 | 11 |
| tests/system/cross-major | 61 | 61 | 0 | 0 |
| tests/system/cross-major-observability | 23 | 23 | 0 | 0 |
| tests/system/manager-socket | 17 | 17 | 0 | 0 |
| tests/system/permits | 1 | 1 | 0 | 0 |
| tests/system/check-install | 1 | 1 | 0 | 0 |
| **Total** | **3,576** | **3,542 (99.05%)** | **12** | **22** |

The runner's own summary prints `success_count: 3021` and `failed_count: 34`. Its success count leaves out the 521 `prepare` steps, which pass without a printed line, and its failed count includes the 22 skipped steps. The JUnit file holds all 3,554 steps that ran (`data/raw/rc17_junit.xml`).

### Cause of every failure

| Steps | Cause | Evidence | Rerun alone |
|---|---|---|---|
| 6 `prepare` steps (`storage_root_rust`, `storage_dyn_array_rust`, `custom_runner_wasm`, lines v0.3.x and v0.4.x) | **sandbox**: `error[E0463]: can't find crate for std … the wasm32-wasip1 target may not be installed`; `static.rust-lang.org` is blocked here | `data/raw/rc17_failures.txt` | fail again (same cause) |
| 6 memory-heavy steps (`exploit/oom` v0.2/v0.3/v0.4, `sandbox_fold_limit` v0.3/v0.4, `zero_fee_ram_bound` v0.3) | **sandbox**: `internal error`, `result_data: no_result`; the kernel log shows 9 memory-cgroup kills of `genvm` processes inside the run window, 5 of them above 2 GB anon RSS. The cgroup was shared with other long jobs, some of which also run GenVM, so not every kill is from this run | `data/raw/rc17_dmesg_oom.txt` | **all pass**, and so do the 4 steps that were skipped because of them |
| 22 skipped | dependency failed: 18 behind the 6 Rust `prepare` steps, 4 behind the `oom` steps | runner log | see above |

Product failures: **0**. Test failures: **0**. Unexplained: **0**.

## Hypotheses and controls

| | Rule (pre-registered) | Observed | Verdict |
|---|---|---|---|
| H1 | ≥ 98% of 3,576 steps pass and every failure has a shown cause | 99.05%; 12 of 12 failures have a sandbox cause | **supported** |
| H2 | `tests/system/permits/queued-run` passes, file unedited | passed (5.7 s) | **supported** |
| H3 | 3 runs of both cross-major suites: identical hashes, identical statuses | 84 of 84 steps pass in all 3 runs; 40 of 40 execution-hash artifacts identical in all 3 runs | **supported** |
| NC1 | edited expected output must be reported failed | `hash_random/0l` failed, `semantics mismatch` | runner is not silently passing |
| NC2 | removed golden hash must be reported, not written | file written back (byte-identical), all 3 steps pass | **F6 still present** |

At rc17 the cross-major routing cases run between executor lines **v0.2 and v0.3**, both directions (`v02-to-v03`, `v03-to-v02`). The v0.2 ↔ v0.4 pairing named in the backlog belongs to rc19 (`data/raw/rc19_vs_rc17_sources.txt`: the assets moved from `v0.3` to `v0.4`, and `executors/v0.3.x` was removed).

## The kit's rc7 findings, re-checked at rc17

| # | rc7 finding (`../replicate-genvm/README.md`) | rc17 | Evidence |
|---|---|---|---|
| F1 | 26 of 958 cases in no CI job | **fixed**: 0 of 4,109 steps are in no CI job | `data/rc17_tests_tags.csv` against the five queue cells in `support/ci/pipelines/tests.py` |
| F2 | permits test cannot pass as written | **fixed**: passes as written, and is now tagged `integration`, `stable` | H2 |
| F3 | LLM-provider tests report passed with no key | **still present (source only)**: `implementation/tests/providers.rs` returns `Ok(())` after "skipping test: API key is not set" (L136, L208, L261, L348); two providers' tests remain commented out (L479, L483). Not run: it needs a from-source build. | rc17 source |
| F4 | smoke step counts a module with no backend as healthy | **still present, now documented as the intent**: exit 124 while the module logs `no valid backend detected`; `release.py:83` says the step "proves the binary runs and its config parses" | `data/raw/rc17_smoke.log` |
| F5 | filter placed before the subcommand silently ignored | **fixed**: that form now stops with `unrecognized arguments: --filter-tag`, and the docs show the filter after `run` | `data/raw/rc17_f5_filter_before.txt` |
| F6 | missing snapshots written, not failed | **still present**: NC2. Source `tests/runner/genvm_tool_plugins/integration.py` L977 (semantics) and L1063 (hash); the same code is in rc19 | NC2 |

## What the release filter leaves out

`show test` lists 4,109 steps. The release filter selects 3,576 (87.0%). The other 533 (13.0%) are unstable or semi-stable tiers that need LLM keys or web access, benches, Rust unit and fuzz targets, and Python unit tests. Labs' queue job runs these, and they were not run here.
