# Pre-registration: Labs' 11 GenVM fuzz harnesses, run for 1 hour instead of 30 seconds

Written 5 Dec 2026 and committed+pushed before the first 1-hour fuzz run.
Nothing below is changed after the runs; any deviation is recorded in README.md under "Deviations".

This study is **PRIVATE-FIRST.** Any crash, hang or property failure goes to GenLayer Labs
through the executor's `SECURITY.md` route (a private advisory to the security contact it names) before any public
text. This public folder reports only counts, coverage, execution and corpus-growth numbers, and a
plain "N crashes found, reported privately" line until Labs acknowledge. No reproducer, crashing
input or stack trace is in this folder, in its git history or in any commit message.

## 1. Question and pinned sources

GenLayer ships AFL harnesses for its GenVM parsers and runs them for a 30-second default in CI
(`tests/runner/genvm_tool_plugins/afl.py:130`, `fuzz_timeout` default `30s`). Two questions:

- **H1 (budget):** does a longer budget reach code the 30-second run does not? Pre-registered test:
  at least one of the 11 targets finds **more than twice** the new corpus items (paths) in 1 hour
  that it finds in 30 seconds, from the same shipped seed corpus.
- **H2 (safety of the cross-node parser):** `leader-result-raw` parses the leader result every
  validator receives from another node. Does it hold its pre-registered properties
  (`executor/fuzz/shared/leader-result.rs`) for the full hour? A property failure here is a security
  finding and goes private, not into this folder.

| What | Pin |
|---|---|
| genvm-manager | `81ffbf0` (`fix(ci): keep the macOS release cell on Python 3.12`) |
| genvm-executor (submodule `executors/v0.4.x`) | `15d0f1c` (`feat(executor): report CPU, concurrency and memory metrics to the manager`) |
| Vendored third-party (from `executors/v0.4.x/.git-third-party/manifest.json`) | wasmtime `0a4c15b` + 5 patches; wasm-tools `3711673` + 1 patch |
| cargo-afl (executor + SDK, matches `afl = 0.15.18` runtime) | `0.15.24` (AFL++ 4.34c), from crates.io |
| cargo-afl (manager, matches `afl = 0.18.0` runtime) | `0.18.2`, from crates.io |
| Host | `x86_64-unknown-linux-gnu`, rustc 1.97.0; 2 cores, ~8 GiB RAM + 2 GiB swap; offline sandbox |

Exploratory run before this file was written (disclosed): `fuzz-leader-result-raw` was built and run
once for 30 s to validate the pipeline (seed staging, AFL env, `fuzzer_stats` output). Result:
760,520 execs, 11.99% bitmap coverage, corpus 249 -> 701, **0 crashes, 0 hangs.** No other target was
run and no network call was made. The baseline numbers used for H1 are the dedicated 30-second runs of
section 4, not this smoke run.

## 2. The 11 targets, frozen

| # | Line | Target (AFL example `fuzz-<name>`) | Build root | `--features` | Custom mutator? | Shipped seeds |
|---|---|---|---|---|---|---|
| 1 | executor | `leader-result-raw` | `executors/v0.4.x/executor` | `fuzzing` | no | 249 |
| 2 | executor | `leader-result-structured` | `executors/v0.4.x/executor` | `fuzzing` | yes | 379 |
| 3 | executor | `entry-data-raw` | `executors/v0.4.x/executor` | `fuzzing` | no | 281 |
| 4 | executor | `entry-data-structured` | `executors/v0.4.x/executor` | `fuzzing` | yes | 335 |
| 5 | executor | `runners-parse-raw` | `executors/v0.4.x/executor` | `fuzzing` | no | 1254 |
| 6 | executor | `runners-parse-structured` | `executors/v0.4.x/executor` | `fuzzing` | yes | 529 |
| 7 | executor | `genvm-storage` | `executors/v0.4.x/executor` | `fuzzing` | yes | 207 |
| 8 | SDK | `gvm-tree-map` | `executors/v0.4.x/executor/crates/sdk-rs` | `fuzzing,storage,dont_define_wasi_storage` | yes | 207 |
| 9 | SDK | `gvm-gl-call-roundtrip` | `executors/v0.4.x/executor/crates/sdk-rs` | `fuzzing,storage,dont_define_wasi_storage` | no | 425 |
| 10 | manager | `genvm-modules-complete-json` | `implementation` | `vendored-lua,fuzzing` | no | 909 (+2 curated) |
| 11 | manager | `genvm-modules-normalize-whitespace` | `implementation` | `vendored-lua,fuzzing` | no | 77 |

The two calldata targets are out of scope by the brief (the kit's `calldata-difffuzz` already covers
that decoder). "Seeds" = files under `fuzz/inputs-<name>/` as shipped (the live, already-grown corpus
in the repo), flattened from their name shards, plus any `inputs-<name>-curated/` entries — exactly
what `afl.py:stage_seeds` stages.

## 3. The build, copied from Labs' runner

For each target, reproduced from `tests/runner/genvm_tool_plugins/cargo.py:447-575` and
`afl.py:environment()`:

1. `cargo build --manifest-path <manager-root>/crates/fuzzing/preload/Cargo.toml --target <host> --target-dir <TD>`
   -> `libgenvm_fuzz_preload.so`. Set `AFL_PRELOAD` to it (fake entropy so a crash replays).
2. If `<root>/fuzz/mutators/<name>/Cargo.toml` exists: `cargo build --manifest-path <that> ...`
   -> `libfuzz_mutator_<name>.so`. Set `AFL_CUSTOM_MUTATOR_LIBRARY` to it. AFL's own havoc stays on
   (`AFL_CUSTOM_MUTATOR_ONLY` is **not** set, matching Labs' default).
3. `cargo-afl afl build --target <host> --target-dir <TD> --example fuzz-<name> --features <features>`.

Build+run environment (every `AFL_*` knob from `afl.py:environment()` plus the two from `cargo.py`):
`AFL_AUTORESUME=1 AFL_BENCH_UNTIL_CRASH=1 AFL_FUZZER_LOOPCOUNT=20 AFL_NO_CFG_FUZZING=1
AFL_NO_FASTRESUME=1 AFL_NO_WARN_INSTABILITY=1 AFL_TRY_AFFINITY=1 AFL_NO_STARTUP_CALIBRATION=1 CARGO=cargo`.
Accommodations for this box, which do not change what is fuzzed and are logged as deviations:
`AFL_SKIP_CPUFREQ=1`, `AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES=1`, and `CARGO_BUILD_JOBS=1` (memory).

## 4. The run

The fuzzer command is `afl.py`'s verbatim: `cargo-afl afl fuzz -c - -t 5000+ -S main -i <seeds>
-o <out> -V <seconds> <binary>`. `jobs()` on a 2-core box is `max(1,(2-2)//1)=1`, so each target runs
as a single `-S main` instance on one core — Labs' own per-target configuration.

- **30-second baseline** (`-V 30`) into a fresh output dir, from the shipped seeds.
- **1-hour run** (`-V 3600`) into a **separate** fresh output dir, from the **same** shipped seeds.

Deviation from `afl.py` (stated now): `afl.py` reuses one output dir so a rerun *resumes*. For a
clean 30 s-vs-1 h comparison from identical seeds, the two budgets use separate fresh output dirs.
Both therefore start from the shipped corpus, not from each other.

Recorded per run, read from AFL's own `fuzzer_stats`: `execs_done`, `execs_per_sec`, `corpus_count`
(reported as "paths"; = seeds + new corpus items), `bitmap_cvg` (edge coverage %), `stability`,
`saved_crashes`, `saved_hangs`, plus `crashing_seeds` parsed from the console. Corpus growth =
`corpus_count` minus the staged seed count.

To fit the shared-disk cap, after a target's two runs finish its instrumented binary and the two
output `queue/` directories are deleted; `fuzzer_stats`, `plot_data`, and the (expected-empty) crash
counts are kept. Grown corpora are **not** stored in this public folder (disk, and the PRIVATE-FIRST
rule on any input that turns out to crash); corpus-growth is reported as a count. The build script
regenerates a binary and corpus on demand from the pinned checkout.

## 5. Hypotheses, judged after

- **H1.** At least one of the 11 targets has `corpus_growth(1h) > 2 x corpus_growth(30s)`.
- **H2.** `leader-result-raw` saves 0 crashes and 0 hangs over the full hour and no seed crashes.
- A per-target verdict: MORE_PATHS (1h grows the corpus beyond the 30 s run), COVERAGE_GAIN
  (`bitmap_cvg` at 1 h > at 30 s), CRASH (any saved crash / hang / crashing seed -> private), or
  SATURATED (1 h adds no corpus item and no coverage over 30 s).

## 6. Negative controls (must pass or the study is void)

- **NC1 (a planted assertion is caught):** a copy of `leader-result.rs` with one extra always-false
  assertion on a planted seed, built as `fuzz-leader-result-raw-negctl`, must save or seed-crash
  within a 30-second run. This proves the harness, the AFL build and the crash plumbing would surface
  a real property failure. Its crash input stays in the private workspace.
- **NC2 (a reported crash is deterministic):** any crash NC1 (or a real finding) reports must
  reproduce **3 of 3** times via `AFL_PRELOAD=<preload> cargo-afl afl showmap -o /dev/null -- <bin> <input>`
  before it counts, matching `afl.py`'s replay command.
- **NC3 (the comparison is sound):** the 30 s and 1 h runs of each target start from byte-identical
  seed sets (same sha256 of the sorted seed list); recorded in `data/`.

## 7. Verification

`verify.py` (standard library only, `python3 -I verify.py`) recomputes every number in README.md and
RESULTS.md from `data/`, re-checks H1/H2 and the per-target verdicts, confirms the negative-control
records, checks `MANIFEST.sha256`, and runs a content scan: no reproducers/crashing inputs, no
forbidden vendor/tooling words (stored as sha256 prefixes), no IP addresses, no key-like strings,
and zero overlap with `/root/.config/glkit/keys.json` (SKIPs that one check cleanly if the file is
absent). It SKIPs, rather than fails, when the toolchain or a data file is missing, so it passes from
a clean `git archive` with only the committed data.

## 8. Budget

Studionet: **0 transactions.** Everything runs offline in the sandbox; no input is sent to any network.
