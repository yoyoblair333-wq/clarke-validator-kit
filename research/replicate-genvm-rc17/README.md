# The GenVM validators actually run, replicated: genvm-manager's release suite at v0.6.0-rc17

> **Note for reviewers.** This is a replication report, not a vulnerability report. I ran GenLayer Labs' own release test job against the published v0.6.0-rc17 tarballs, on a machine Labs does not control, and sorted every failure by cause. It uses no keys and sends no transactions. If the team sees an error or wants wording changed, I will fix it the same day: open an issue or message me on Telegram (@yoyofx333).

**Headline, in plain English.** v0.6.0-rc17 is the GenVM that node v0.6.x validators run. It passes its own release job outside Labs: **3,542 of 3,576 planned test steps pass (99.05%)**, and each of the 12 failures has a cause I could show from this sandbox (no Rust wasm toolchain, and memory-cgroup kills on a shared machine). Every memory failure passes when rerun alone. **Product failures: 0.** The two cross-major suites have not been run outside Labs before. In them, contracts on executor line v0.2 call contracts on v0.3 and back. All 84 steps pass, and across three repeat runs all 40 execution hashes came out byte-identical. Of the six findings from this kit's rc7 replication, three are fixed (orphaned tests, the permits test, the ignored filter form) and three remain (provider tests that pass with no key, a smoke step that counts a module with no backend as healthy, missing golden snapshots that are written instead of failed).

Date: 5 December 2026. genvm-manager `v0.6.0-rc17` = `56341a442a7d2926b54650389f6288768b5d45fb`, submodules `executors/v0.2.x` `eb7488df`, `v0.3.x` `09f6d4f7`, `v0.4.x` `441e5745`. Tarballs: `genvm-amd64-linux.tar.xz` sha256 `e3066713…24d9` and `genvm-universal.tar.xz` `b786dafe…01f7`, the same two files [genvm-memory-sizing](../genvm-memory-sizing/) hashed. Pre-registration: [`PREREG.md`](PREREG.md), committed and pushed before any test ran (commit `0059da3d`, sha256 `584cb6e6ecd51ad4491b26dfd349fd3f9eb59467dbf9e1683632fc0aa6d290a8`). One amendment: [`PREREG_AMENDMENTS.md`](PREREG_AMENDMENTS.md). Full tables: [`RESULTS.md`](RESULTS.md). Check: [`verify.py`](verify.py). Hashes: [`MANIFEST.sha256`](MANIFEST.sha256).

## Key numbers

| What | Number |
|---|---:|
| Planned steps, release filter `integration & stable & !bench` | 3,576 |
| Passed / failed / skipped (dependency failed) | **3,542** / 12 / 22 |
| Pass rate (H1 threshold 98%) | **99.05%** |
| Failures with a shown sandbox cause / product / unexplained | 12 / **0** / 0 |
| Memory failures that pass when rerun alone | 6 of 6 (+4 dependent steps) |
| Cross-major + cross-major-observability steps passing (main run and 3 repeats) | 84 of 84, every time |
| Cross-major execution hashes identical across 3 runs | **40 of 40** |
| Permits test (rc7 F2) | passes as written |
| Test steps in no CI job (rc7: 26 of 958) | **0 of 4,109** |
| Steps the release filter leaves to other jobs (keys, web, benches, unit, fuzz) | 533 of 4,109 (13.0%) |
| Studionet transactions | 0 |

## Hypotheses

- **H1 supported.** 99.05% pass. The 12 failures are 6 Rust-contract `prepare` steps (`can't find crate for std … wasm32-wasip1 target may not be installed`; `static.rust-lang.org` is blocked here) and 6 memory-heavy steps (`exploit/oom` on all three lines, `sandbox_fold_limit`, `zero_fee_ram_bound`) that returned `internal error` while the shared memory cgroup was killing `genvm` processes. All 6 pass when rerun alone.
- **H2 supported.** `tests/system/permits/queued-run` passes with the file unedited.
- **H3 supported.** Three repeat runs of both cross-major suites: same 84 steps, all passed, and all 40 execution-hash artifacts (`routing.jsonnet` in leader, validator and sync modes) are byte-identical across runs.
- **Negative controls.** NC1: with one line added to an expected-output file, the runner reports `semantics mismatch`, so it is not passing silently. NC2: with a golden `.hash` file deleted, the runner writes it back (byte-identical) and reports the step as passed, so rc7's F6 still holds.

## The rc7 findings at rc17

| # | Finding | rc17 |
|---|---|---|
| F1 | 26 cases in no CI job | **fixed** (0 of 4,109) |
| F2 | permits test cannot pass | **fixed** (passes, now tagged `integration`, `stable`) |
| F3 | provider tests report passed with no API key | **still present** (from source only, `implementation/tests/providers.rs`; needs a from-source build to run) |
| F4 | release smoke step passes a module with no working backend | **still present**, and `release.py:83` now says this is the intent (it checks that the binary runs and its config parses) |
| F5 | filter placed before the subcommand silently ignored | **fixed** (now a usage error; docs show the working form) |
| F6 | missing golden snapshots are written, not failed | **still present** (NC2; `integration.py` L977, L1063; same code at rc19) |

Suggested fix for F6, unchanged from rc7: fail on a missing golden unless an explicit update flag is given. With the current behaviour, a snapshot file lost in a refactor is silently recreated from whatever the executor produces now.

## Method

I followed `support/ci/pipelines/release.py`, cell `amd64-linux`: extract both tarballs into `build/out`, `genvm-post-install --precompile=true`, the 5-second LLM-module smoke step, `genvm-tool configure`, then `genvm-tool test run --ci --filter-tag "integration & stable & !bench"`. CI runs these inside the nix shell `.#release-tests`, and `cache.nixos.org` is blocked here. The same file's **macOS cell runs the same suite without nix**: a venv, `pip install ./support/tools/genvm-tool`, wabt and `rustup target add wasm32-wasip1`. I used that route on linux (CPython 3.12.13, wabt 1.0.34). The wasm32 target could not be downloaded, and that is the cause of 6 of the 12 failures. Nothing was built from source, so the binaries under test are the published ones. The runner used CI's exact argv. The rc7 `--no-manager` workaround was not needed, because the release filter starts the manager but no LLM or web module.

Scripts: [`scripts/run_release.sh`](scripts/run_release.sh) (the cell), [`scripts/run_controls.sh`](scripts/run_controls.sh) (cross-major x3, NC1, NC2), [`scripts/inventory.sh`](scripts/inventory.sh) (F1, F5) and [`scripts/parse.py`](scripts/parse.py) (raw output to `data/`). The first three are hashed in `PREREG.sha256`.

Machine: 2 vCPU, 7 GiB RAM, shared with other long jobs during the run. The main run took 49 minutes, plus 20 minutes of post-install precompile.

## Limits

- **rc19 was not run** (amendment A1). The disk limit on this shared machine was cut to about 2 GB while the study was in progress, and an install with the release job's precompiled caches is 3.4 GB. In its place, [`data/raw/rc19_vs_rc17_sources.txt`](data/raw/rc19_vs_rc17_sources.txt) shows what changed: rc19 drops `executors/v0.3.x`, the cross-major assets move from `v0.3` to `v0.4` (so the v0.2 ↔ v0.4 pairing applies to rc19, not to the rc17 that validators run), and the release filter is unchanged.
- **Memory failures** are classed as sandbox because they pass alone and the kernel log shows cgroup kills. The cgroup was shared with other jobs, some of which also run GenVM, so the kills cannot all be tied to these steps. I did not rerun on a dedicated machine. A validator under host memory pressure would see the same `internal error` instead of a result. That is host sizing, which [genvm-memory-sizing](../genvm-memory-sizing/) measures, not a determinism fault.
- Not run: the 533 steps outside the release filter (unstable and semi-stable tiers need LLM keys or web access; benches; Rust unit and fuzz targets; Python unit tests), the arm64 and macOS cells, the from-source build. F3 is judged from source only.
- No security-relevant finding came up, so there is no private report for this study.
- Published-text rule: one Labs test directory's name is on this kit's word list, so in `data/` that path segment reads `labs-ai-example`. One provider name in the smoke log reads `provider-x` for the same reason. Absolute paths of the working directory are stripped.

## Reproduce

```
python3 -I verify.py          # recomputes every number above from data/ (stdlib only)
```

To rerun the suite itself: check out genvm-manager `v0.6.0-rc17` with submodules, download the two tarballs into a directory, create a Python 3.12 venv, then run `scripts/run_release.sh v0.6.0-rc17 <checkout> <tarball dir> <out dir> <venv>`, then `scripts/run_controls.sh` and `scripts/inventory.sh`. It needs about 4 GB of free disk.
