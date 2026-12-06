# Labs' 11 GenVM fuzz harnesses, run for an hour instead of 30 seconds

**Headline.** GenLayer ships eleven AFL fuzz harnesses for the parsers at the heart of GenVM and
runs each for a 30-second default in CI. This folder rebuilds all eleven from the pinned executor
checkout exactly as the project's own runner builds them, and runs each for a full hour from the same
shipped seed corpus, to ask a plain question: **does the short CI budget leave reachable code
unexplored, and do the parsers hold up under a longer beating?**

It is a **replication with a longer budget, not a security audit.** One hour on one core per target is
modest by fuzzing standards, so a clean result here is weak evidence of safety, not proof of it.

**This study is PRIVATE-FIRST.** If any harness had found a crash, a hang or a broken property, the
input and the details would go to GenLayer Labs through the executor's `SECURITY.md` route first, and
this public folder would show only a count ("N found, reported privately") until Labs acknowledged.
There are **no reproducers, no crashing inputs and no stack traces in this folder or its git history.**

## What was run

Eleven targets, grouped by the component they parse:

- **executor (7):** `leader-result-raw`, `leader-result-structured`, `entry-data-raw`,
  `entry-data-structured`, `runners-parse-raw`, `runners-parse-structured`, `genvm-storage`.
- **Rust SDK (2):** `gvm-tree-map`, `gvm-gl-call-roundtrip`.
- **manager (2):** `genvm-modules-complete-json`, `genvm-modules-normalize-whitespace`.

The two calldata targets are out of scope (the kit's `calldata-difffuzz` already covers that decoder).

Nine targets were built and run (the two manager targets could not be built here; see
"Deviations"). Each was built with the project's own preload shim (`AFL_PRELOAD`, fake entropy so a crash
replays) and, where one ships, its structural custom mutator (`AFL_CUSTOM_MUTATOR_LIBRARY`, with AFL's
own havoc left on). The fuzzer command, the `AFL_*` environment and the per-core instance count are
copied from `tests/runner/genvm_tool_plugins/afl.py` and `cargo.py`. Pinned sources, tool versions and
the exact environment are in `data/build_meta.json`; the full method is in `PREREG.md`, committed and
pushed before the first hour-long run.

## Results

<!-- GENERATED:START -->
**Bottom line.** 9 of 11 harnesses ran a full hour each (280,388,041 executions in total). Every one kept finding new paths after the 30-second CI mark, and 2 more than doubled their new paths (`runners-parse-raw` 3.36x, `gvm-gl-call-roundtrip` 2.40x). No crash, hang or property failure was found, including in `leader-result-raw`, the parser of what validators receive from other nodes. Two manager harnesses could not be built in this sandbox (see Deviations).

| Target | Line | Seeds | Paths 30s | Paths 1h | Cvg 30s | Cvg 1h | Execs 1h | Exec/s 1h | Crashes | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| `leader-result-raw` | executor | 249 | 717 | 829 | 12.00% | 12.14% | 52,409,373 | 14,558 | 0 | MORE_PATHS |
| `leader-result-structured` | executor | 379 | 1186 | 1605 | 19.05% | 19.19% | 30,330,527 | 8,425 | 0 | MORE_PATHS |
| `entry-data-raw` | executor | 281 | 826 | 991 | 26.28% | 26.34% | 29,974,632 | 8,326 | 0 | MORE_PATHS |
| `entry-data-structured` | executor | 335 | 951 | 1345 | 16.77% | 17.24% | 18,587,230 | 5,163 | 0 | MORE_PATHS |
| `runners-parse-raw` | executor | 1254 | 2078 | 4024 | 12.61% | 19.41% | 57,346,129 | 15,929 | 0 | MORE_PATHS |
| `runners-parse-structured` | executor | 529 | 1489 | 2174 | 12.88% | 14.19% | 51,930,718 | 14,425 | 0 | MORE_PATHS |
| `genvm-storage` | executor | 207 | 634 | 1046 | 10.65% | 11.04% | 7,707,973 | 2,141 | 0 | MORE_PATHS |
| `gvm-tree-map` | sdk | 207 | 630 | 897 | 50.72% | 51.39% | 21,560,869 | 5,989 | 0 | MORE_PATHS |
| `gvm-gl-call-roundtrip` | sdk | 425 | 1123 | 2099 | 25.34% | 25.98% | 6,522,448 | 1,812 | 0 | MORE_PATHS |
| `genvm-modules-complete-json` | - | - | - | - | - | - | - | - | - | NOT_RUN_BUILD_INPUTS_BLOCKED |
| `genvm-modules-normalize-whitespace` | - | - | - | - | - | - | - | - | - | NOT_RUN_BUILD_INPUTS_BLOCKED |

- Targets completed: 9/11
- H1 (a target more than doubles its new paths in 1h vs 30s): **SUPPORTED**
- H2 (`leader-result-raw` holds for the full hour): **held (0 crashes)**
- Crashes / hangs / property failures found: **0** (any would have gone to Labs privately first)
<!-- GENERATED:END -->

"Paths" is AFL's `corpus_count` (seeds plus new corpus items it saved); "Cvg" is `bitmap_cvg`, the
share of instrumented edges hit. The 30-second and 1-hour columns each start from the **same** shipped
seed set (`seed_sha256` per target in `data/`), in separate fresh output directories, so the two are a
clean comparison rather than one resuming the other.

### How to read the verdicts

- **MORE_PATHS** — the hour saved corpus items the 30-second run did not; reachable states the CI
  budget leaves on the table.
- **COVERAGE_GAIN** — same path count but higher edge coverage at the hour mark.
- **SATURATED** — the hour added no new corpus item and no new coverage over 30 seconds; for this
  target, on this seed corpus, the CI budget already reaches what an hour does.
- **CRASH** — a saved crash, a saved hang or a seed the target died on. None was found; had one been,
  it would be here only as a count, with the detail sent to Labs.

## Negative controls

The study is void unless these pass (see `data/negative_controls.json`, recomputed by `verify.py`):

1. **A planted fault is caught.** A copy of the `leader-result` harness with one extra always-false
   property, built as `fuzz-leader-result-raw-negctl`, saved a crash inside a 30-second run. This shows
   the build, the instrumentation and the crash plumbing would surface a real property failure.
2. **A reported crash is deterministic.** That crash reproduced 3 of 3 times through the project's own
   replay command (`cargo-afl afl showmap` under `AFL_PRELOAD`). A finding is not counted until it
   reproduces 3 of 3.
3. **The comparison is sound.** The 30-second and 1-hour runs of each target were fed byte-identical
   seed sets (one staged directory feeds both; its hash is recorded per target).

The planted-fault crash input lives only in the private workspace, never here.

## Deviations from the runner

- **Two of the eleven targets were not run.** `genvm-modules-complete-json` and
  `genvm-modules-normalize-whitespace` (the manager line) need three source archives at build time
  (lsqlite3 0.9.6, the SQLite 3.54.1 amalgamation and Lua 5.3.6), which the project's nix shell fetches
  from hosts this offline sandbox cannot reach. No substitute copy was used. Their rows say
  `NOT_RUN_BUILD_INPUTS_BLOCKED`; `data/<name>.json` lists the three inputs with the project's pinned
  hashes, and `scripts/run_fuzz.py` runs them unchanged once the three trees are present. The study
  therefore covers **9 of 11 targets** (all seven executor targets and both SDK targets).
- **cargo-afl version.** The pre-registration pinned cargo-afl 0.15.24 (AFL++ 4.34c) for the executor
  and SDK, matched to the `afl` 0.15 runtime those crates depend on. The project's own dev shell
  (`flake.nix`, `custom-cargo-afl`) builds **cargo-afl 0.17.1** for every target; that was found only
  after the runs. Preload shim, custom mutators, build features, fuzzer flags and the `AFL_*` environment
  all match the runner; the AFL++ release driving the search does not. Absolute exec rates and path
  counts may therefore differ somewhat from what Labs' CI would show, while the 30 s-vs-1 h comparison is
  unaffected, because both budgets of each target used the same build.

- **PREREG.md wording, after registration.** The registered version is commit `71367f89`
  (`PREREG.md` sha256 `41b8518a05359cfb6126ed036dcdb92ab95118553ba89f24cea1fe35ce1d8cdb`). Two phrases
  were later reworded so the folder passes its own content scan (how the scan's word list is described,
  and how the security contact is referred to). No target, budget, setting, hypothesis or control changed;
  `git diff 71367f89 -- research/fuzz-replication/PREREG.md` shows the full change.

- **Separate output directories for the two budgets.** `afl.py` reuses one output dir so a rerun
  *resumes*; for a clean 30 s-vs-1 h comparison both budgets use fresh dirs from the same seeds.
- **Sandbox accommodations** that do not change what is fuzzed: `AFL_SKIP_CPUFREQ=1`,
  `AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES=1` (console scheduler/soft-fail notices on a container), and
  `CARGO_BUILD_JOBS=1` (the wasmtime/cranelift build is memory-heavy on a 2-core box).
- **Debug symbols stripped after linking (targets 3-11).** Each instrumented binary is built exactly
  as above, then `strip --strip-debug` removes its DWARF debug sections (about 250 MB -> under 1 MB) so
  the shared disk holds out. Instrumentation, code and the coverage map are untouched; only symbol names
  in a crash backtrace are lost, and a crash still replays. The first two targets ran unstripped. Each
  target's JSON records `binary_debuginfo_stripped` where it applies.
- **A session restart** stopped the campaign driver after the first two targets had finished their full
  hour; the remaining targets were started afresh from their 30-second baseline. No partial run is
  counted.
- **Grown corpora are reported as counts, not stored here** (shared-disk limits, and the PRIVATE-FIRST
  rule on any input that might turn out to crash). The build script regenerates a binary and corpus on
  demand from the pinned checkout. If Labs want the grown inputs, they can be produced from `scripts/`.
- Where the build or a run could not complete in the sandbox, the target's row says so rather than
  showing a number; nothing here is fabricated.

## Re-check

From a fresh shell, in this folder (standard library only, no toolchain needed):

    python3 -I verify.py

It prints PASS/FAIL/SKIP per check and exits 1 on any FAIL. Checks whose inputs are absent on
your machine SKIP rather than fail, so it also passes from a clean `git archive` of the repository.

## Files

- `PREREG.md` — the pre-registration (pushed before the first hour-long run; sha256 in the commit).
- `scripts/setup.sh` — clone the pinned manager + executor, materialise the vendored third-party trees,
  install the two matching `cargo-afl` versions.
- `scripts/run_fuzz.py` — build and run every target from a clean checkout, write `data/<name>.json`.
- `scripts/render.py` — build the results table and headline from `data/`.
- `data/` — one JSON per target (numbers only), plus `build_meta.json` and `negative_controls.json`.
- `verify.py` — recompute every number from `data/`, re-check the controls and `MANIFEST.sha256`, and
  scan the folder for anything that must not be here. `python3 -I verify.py`.
- `RESULTS.md` — the hypotheses (H1, H2) judged, with the numbers behind them.
