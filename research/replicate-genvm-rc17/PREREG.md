# Pre-registration: GenVM's release suite at v0.6.0-rc17, replicated

Committed and pushed before the first test run. Changes after this commit go to `PREREG_AMENDMENTS.md`, dated, with the reason. The sha256 of this file is in `PREREG.sha256`; the frozen parameters are in `prereg/plan.json`. Studionet budget: **0 transactions**. No keys are used. The only network use is the download of the two releases' tarballs and the source checkout.

## Question

Does the GenVM release that validators run (genvm-manager `v0.6.0-rc17`, the GenVM shipped with node v0.6.x) pass its own release test job when someone outside Labs runs it on the published tarballs? Do the two cross-major suites (contracts on one executor line calling contracts on another) pass and give the same hashes every time? And which of the six findings of this kit's rc7 replication (`../replicate-genvm/README.md:119-124`, F1-F6) still hold?

## What was checked before this file (setup only, no test run)

- genvm-manager tag `v0.6.0-rc17` = `56341a442a7d2926b54650389f6288768b5d45fb`; `v0.6.0-rc19` = `40eef3fdf288a7d7e5096bcf372884f7b5222412`.
- rc17 submodules: `executors/v0.2.x` `eb7488df`, `executors/v0.3.x` `09f6d4f7`, `executors/v0.4.x` `441e5745`, `libs/unhardcoded-engine` `74512eb1`.
- rc17 release tarballs (downloaded 5 Dec 2026, HTTP 200): `genvm-amd64-linux.tar.xz` 157,951,316 bytes, sha256 `e30667132e3d40cae641d48efcb196b48942cd95889ff7a6a9d080b0095e24d9`; `genvm-universal.tar.xz` 325,591,336 bytes, sha256 `b786dafec89555cf45aad64e2634031898a65c7c02796689dead6a39aa5901f7` (the same two hashes as `../genvm-memory-sizing/prereg/plan.json`). Unpacked: executors `v0.2.17`, `v0.3.0`, `v0.4.0-rc1`.
- rc19 tarball sizes (HEAD only): 109,349,852 and 325,578,860 bytes. Their hashes are recorded at download time, before the rc19 run.
- The release job's amd64-linux test cell (`support/ci/pipelines/release.py`, `_cell_amd64_linux`): extract every tarball into `build/out`; `genvm-post-install --precompile=true`; smoke `timeout 5 genvm-modules llm --allow-empty-backends --config ./build/out/config/genvm-module-llm.yaml`, exit 0 or 124 = pass; `genvm-tool configure`; `genvm-tool test run --ci --filter-tag "integration & stable & !bench"` (`tests/presets/release.txt`).
- That cell runs inside the nix shell `.#release-tests`. `cache.nixos.org` and `static.rust-lang.org` are blocked here (HTTP 403 at the proxy). The same file's **arm64-macos cell runs the same suite without nix**: a venv, `pip install ./support/tools/genvm-tool`, wabt, and `rustup target add wasm32-wasip1`. This study uses that nixless route on linux: genvm-tool from the rc17 tree in a CPython 3.12.13 venv, system wabt 1.0.34. `rustup target add wasm32-wasip1` fails here (blocked), so any step that compiles a Rust contract is expected to fail for a sandbox reason. The GenVM binaries under test are the published tarballs, unchanged; nothing is built from source.
- `genvm-tool test show plan --filter-tag "integration & stable & !bench"` at rc17 plans **3,576 steps**: 3,554 in one parallel batch plus 22 serial system steps. By area: executor line v0.2.x 704, v0.3.x 1,347, v0.4.x 1,422; `tests/system/cross-major` 61, `cross-major-observability` 23, `manager-socket` 17, `permits` 1, `check-install` 1. The plan starts the `manager` service but not the LLM/web modules.
- Correction to the backlog premise: at rc17 the cross-major suites pair executor lines **v0.2 and v0.3** (contract assets `v0.2/`, `v0.3/`; addresses `ADDR_*_V02`, `ADDR_*_V03`), not v0.2 and v0.4.
- Machine: 2 vCPU, 7 GiB RAM, shared with other long jobs (load average about 5-7 at setup). This makes timeouts more likely; the rerun rule below handles them.

## Runs (in this order)

1. **rc17 main run**: `scripts/run_release.sh` (frozen here). Runner argv exactly as CI: `genvm-tool test run --ci --filter-tag "integration & stable & !bench"`, default concurrency. Fallback, used only if the `manager` service fails to start and the log shows the LLM module needing keys: add `--no-manager` with a manager started by hand (the rc7 option). Its use is reported.
2. **rc17 rerun of failures**: the failed steps once more, alone (`--filter-continue` with the runner's continue file, or `--filter-name` per step). Used only to classify causes; H1 is judged on the main run.
3. **rc17 controls**: `scripts/run_controls.sh` (cross-major x3, NC1, NC2) and `scripts/inventory.sh` (F1, F5).
4. **rc19 main run** and its rerun of failures, same scripts, after removing the rc17 install (disk).

Disk rule: one release unpacked at a time; stop if free space on `/` is under 2 GB.

## Outcomes and decision rules

Every planned step gets one status from the runner (passed, failed, skipped). Every failed step gets one cause, fixed now:

- **sandbox**: the log shows a resource this machine lacks (no `wasm32-wasip1` std, blocked host, no DNS, cgroup or OOM kill), or a timeout that passes on the rerun.
- **test**: the test's own code or expectation is wrong, shown from source (for example a missing argument), or it needs a file the release does not ship.
- **product**: the release gives a wrong result (semantics or hash mismatch against the committed golden, executor crash, internal error) that repeats on the rerun and no sandbox cause explains.
- **unexplained**: none of the above can be shown. Counts against H1.

**PRIVATE-FIRST.** Any product failure that could affect consensus (a hash or semantics mismatch, a crash, a determinism failure across modes or runs) is not described in this folder. Its details go to a private report for Labs (genvm-manager `SECURITY.md`); this folder states only that one exists and how many steps it covers.

- **H1** (supported if both): at least 98% of the 3,576 planned rc17 steps pass in the main run, **and** every failed step has a sandbox, test or product cause with evidence.
- **H2** (supported if): `tests/system/permits/queued-run` passes in the rc17 main run, test file unedited.
- **H3** (supported if both): across the three cross-major runs, every cross-major and cross-major-observability step that writes a `hash` artifact writes the same value each time, **and** every case has the same status in all three runs. Fewer than three completed runs = not judged.
- **NC1** (runner not silently passing): with `hash_random.0.stdout` of `executors/v0.4.x/tests/integration/nasty-determinism/hash_random` edited (one line appended), at least one step of that case is reported failed. If none is, the main-run pass counts are reported as not trustworthy.
- **NC2** (re-check of F6): with that case's `hash_random.0.hash` removed, the run must report it. Prediction from source (`tests/runner/genvm_tool_plugins/integration.py`, the `else:` branch that writes `expected_hash_path`): the file is written back and the step passes, so F6 still holds. Outcome = file written (yes/no) and step status.
- **F1** (cases in no CI job): count the tests from `show test` whose tags match none of the presets CI pipelines reference (`support/ci`, `.github/workflows`). Still present if > 0.
- **F2**: = H2.
- **F3** (LLM-provider tests pass without keys): the modules Rust tests need a from-source build (nix), so this is judged from rc17 source only: still present if the provider tests still return success when the key is missing. Reported as "source only".
- **F4** (smoke step counts a module with no backend as healthy): the smoke step's exit code and log. Still present if it passes while the log reports no valid backend.
- **F5** (filter before the subcommand ignored): planned actions with the filter before vs after `show plan`. Still present if the counts differ and the before-count equals the unfiltered plan.
- **F6**: = NC2.

## What is not tested

Tiers needing LLM keys, web access or the webdriver image (outside the release filter anyway), fuzzing, the arm64 and macOS cells, the from-source build. The report gives the fraction of all tests `show test` lists that the release filter leaves out.

## Published-text rule

One Labs test directory's name is on this kit's word list (`prereg/wordscan.json`); in published files that path segment is replaced by `labs-ai-example`.
