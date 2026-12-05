# Pre-registration: what a GenVM run really costs in memory

Committed and pushed before the first measured run. Changes after this commit go to `PREREG_AMENDMENTS.md`, dated, with the reason. The sha256 of this file is in `PREREG.sha256`; the frozen parameters and decision rules are in `prereg/plan.json` and the frozen inputs (contracts, page, configs, harness) are hashed in `prereg/frozen_inputs.sha256`. Studionet budget: **0 transactions**. Nothing here contacts a network other than the local machine.

## Question

The GenVM manager admits runs by *permits*: one permit is meant to be one GiB, a non-deterministic (duty) run costs 8 and a sync replay costs 4. Three published statements turn that into a run count, and they disagree. How much memory does a run actually use, how close does it come to the 8 GiB its permits reserve, and what permits setting fits a 4, 8, 16 or 32 GiB server?

## Which GenVM the node ships (re-checked today)

- `genlayer-docs` `a171ba9`, `validators/changelog.mdx:3` is node **v0.6.1**; its entry names no GenVM change. The v0.6.0 entry, `:58`, says the node ships GenVM `v0.6.0-rc17` (`genvm.root_dir: ./opt/genvm/v0.6.0-rc17`), and `setup-guide.mdx:589` still shows that root.
- The newest GenVM tag is `v0.6.0-rc19` (`40eef3f`, 4 Dec). It is measured second, for comparison.

## Pins

| What | Pin |
|:--|:--|
| Release under test | `genvm-manager` tag `v0.6.0-rc17` (`56341a4`). Assets `genvm-amd64-linux.tar.xz` sha256 `e3066713...24d9`, `genvm-universal.tar.xz` sha256 `b786dafe...01f7` (full hashes in `prereg/plan.json`). `bin/genvm-modules` reports `v0.6.0-rc17-x86_64-linux-release`. |
| Executor | `executor/v0.4.0-rc1/bin/genvm` from that asset (runs every contract in this study: fork `genvm/executor/v0.4`, network `dev`). Runners: the asset's `runners/`. Precompiled with the release's own `genvm-modules manager check-install --precompile`. |
| Test host | Labs' `MockHost` (`tests/runner/gvm_extra/mock_host.py`) and `run_genvm` / `ManagerClient` (`tests/runner/origin/base_host.py`) from the **same tag** `v0.6.0-rc17`, imported unchanged. |
| Comparison release | `v0.6.0-rc19` (`40eef3f`), same procedure. |
| Permit code | rc17 `implementation/src/manager/run.rs:505-512` (`permits_for`: a run that needs modules costs `nondet`, any other `sync`), `:699-716` (autodetect: sysinfo `free_memory + free_swap`, floored to GiB), `:1052-1054` (`needs_modules = !no_modules && !is_sync && permissions has 'n'`). `install/config/genvm-manager.yaml:12-17` is byte-identical at rc17 and `81ffbf0` (sha256 `cfe63011...ad96`). |
| ADR-017 | `docs/adr/017. executor memory cgroups.md` at `81ffbf0` (not present at rc17; present at rc19): `a` ≈ 1 GiB process cost, `b` = 4 GiB limiter, `a + 2b` with two workers. |
| Docs | `genlayer-docs` `a171ba9`: `system-requirements.mdx:12,15,19,25`; `setup-guide.mdx:595,600,608,610`; `genvm-configuration.mdx:415`. |
| Webdriver sidecar | `webdriver/` at `genvm-manager` `81ffbf0` (`npm ci && tsc`), run as a process with `/usr/bin/chromium`. It is outside the executor tree and is not measured. |
| Rust contract | `contracts/rust_storage_root.wasm` = this kit's `research/rust-contracts-e2e/wasm/E2.wasm` (commit `40eef7eb`, sha256 `17ca6f93...f9b1`), the Rust SDK's `storage_root` example. |

### The three published statements (the formulas under test)

- **F_mgr** (the manager's own rule; `genvm-manager.yaml:13-17`, `system-requirements.mdx:15`, `genvm-configuration.mdx:415`): with `total: null`, permits = floor((free RAM + free swap) / GiB) × `per_gib` (1), raised to at least 8. "Every 8 GiB of free memory admits 1 non-deterministic execution", and swap counts.
- **F_node** (`setup-guide.mdx:600,608`): the node's `genvm.permits` holds max(2, min(CPUs × 8, memory GiB − 2)); "the manager's own pool is never below 8".
- **F_example** (`setup-guide.mdx:595,610`): the shipped example `permits: 32`, "32 permits admit 4 duty runs".

## Set-up (frozen)

- **Machine.** The build machine: 2 CPUs, 7.8 GiB RAM, Linux 6.18, **cgroup v1** (no `memory.peak`). It is shared: other studies run on it at the same time, so CPU time and load average are recorded with every run and no claim here rests on absolute run time. The 16 GB / 128 GB host is not run directly; it is reached by arithmetic from measured per-run peaks, and the swap behaviour is tested on a scaled host made with a cgroup limit (below).
- **Release changes, all forced by the build machine and none touching execution:** the manifest's executor list is trimmed to `v0.4.0-rc1` (the two older executor binaries, 700 MB, are not unpacked; their forks stay in the schedule); the executor config's module addresses move from ports 3031/3032 to 3931/3932 (another study holds 3032); the manager listens on 3978. The llm module config is the release file with its `backends:` section replaced by one local stub backend (`scripts/make_llm_config.py`); the web module config is the release file with the stub page host in `always_allow_hosts` and the sidecar on port 4478 (`config/genvm-module-web.yaml`). Both modules are started inside the manager through `POST /module/start`, as the node does.
- **Fixtures.** A static page (`pages/page.html`, 13 kB, marker `memory sizing test page v1`) served on `192.88.99.78:8078`, an address added to the loopback interface because the webdriver refuses loopback. An OpenAI-compatible stub on `127.0.0.1:3979` that answers `OK` to every request (`scripts/fixtures.py`).
- **Driver.** `scripts/harness.py` builds each request with `base_host.run_genvm`, serves the host side with `MockHost`, and reads the manager's own `queued` / `started` / `finished` events.

### Contracts (frozen, `contracts/`)

| Name | Work | Measured step |
|:--|:--|:--|
| `noop` | returns 0 | `main()` |
| `storage_heavy` | writes 2,000 `TreeMap` entries of 200 characters | `main()` |
| `big_calldata` | takes a 4 MiB `bytes` argument, returns its length | `main(4 MiB)` |
| `web_render` | renders the local page in text mode inside `strict_eq` | `main(url)` |
| `llm_call` | one `exec_prompt` to the stub inside `strict_eq` | `main()` |
| `vecdb` | embeds 9 sentences with `all-MiniLM-L6-v2`, inserts 8 into a 384-d `VecDB`, one k-NN query | `main()` |
| `c2c` | calls a view of a second deployed contract | `main(callee)` |
| `rust` | the Rust SDK's `storage_root` example (runs on deploy) | the deploy |
| `alloc_1g` (control) | builds a 1 GiB `bytes` object, every byte written | `main()` |

Setup deploys (and the callee deploy for `c2c`) run once per contract and are not measured; every measured run starts from the same stored state.

### Classes

- **det**: leader mode with `no_modules` (a sync-priced run that cannot reach the modules). Not applicable to `web_render` and `llm_call`.
- **nondet**: validator mode with the leader's public data from one leader run per contract, modules running, `allow_two_workers: true` (release default). Priced 8 permits.
- **sync**: sync replay (`is_sync`) with the same leader data. Priced 4 permits.

10 runs per cell; order rep → contract → class; one run at a time; before each measured run the harness waits until the manager has no child process.

### What is measured

- **Primary: `peak_tree_rss`**, the maximum over 10 ms samples of the summed `VmRSS` of every descendant of the manager process (the executor tree). The manager and its in-process modules are excluded.
- `sum_hwm`: the summed per-process `VmHWM` (exact per process; an upper bound of the tree peak). `cg_peak − cg_before`: cgroup v1 `memory.max_usage_in_bytes` of a cgroup holding the manager and its children, reset before each run (adds manager growth and page cache). All three are reported.
- Time to start: manager `started` event − submission. Total: `finished` − submission. Outcome, cause and exit code from the manager's `finished` event.
- Medians and ranges per cell; p95 where stated.

### Concurrency on a scaled host (frozen)

- Workload: validator runs of the contract with the **highest median nondet `peak_tree_rss`** among the 8 contracts in the rc17 phase (rule fixed now; applied to the data).
- The manager runs in its own cgroup v1 with `memory.limit_in_bytes` = 2 GiB. Arm **noswap**: `memory.memsw.limit_in_bytes` = 2 GiB. Arm **swap**: 2 GiB + 1.5 GiB. Manager `oom_score_adj` −500, each executor +500 (written by the sampler when it first sees it), so the kernel kills a run before the manager.
- Steps N = 1, 2, 3 concurrent runs, submitted together, permits set to 8 × 3 so that all are admitted; 3 rounds per step (fewer than the 10 of the single-run cells, because one run of the expected workload takes tens of seconds on 2 shared CPUs). Per run: time to start, total, outcome; per round: wall time, peak tree RSS, peak cgroup swap (`memsw.usage − usage`, sampled), failcnt delta, OOM kills, manager alive. A round "touched swap" when its peak cgroup swap is at least 64 MiB.

### Admission (frozen)

Validator runs of `storage_heavy` (about 2 s each), 3 rounds per case: `total: 8` with 2 concurrent runs (NC3; also what F_mgr and F_node give on this machine, checked below), and `total: 32` (F_example) with 5 concurrent runs. A run *waits* if its `started` event comes no earlier than 0.05 s before the first-finishing run of its round ends.

### Autodetection check

The manager is started 5 times with `total: null`; its logged permit count is compared with floor((MemFree + SwapFree) / GiB) from `/proc/meminfo` read just before and after it starts (the docs say "free (not available) RAM plus free swap").

## Hypotheses (decision rules in `prereg/plan.json`)

- **H1.** On these contracts a nondet run's peak RSS is well under the 8 GiB its permits reserve: the median `peak_tree_rss` over all 80 nondet runs is under 2 GiB, and no nondet run reaches 8 GiB.
- **H2.** For the recommended host (16 GB = 14.90 GiB RAM, 128 GB = 119.21 GiB swap, 16 threads): (a) F_mgr admits more duty runs than the RAM can hold: its duty runs × the worst contract's p95 nondet peak exceed 14.90 GiB (free RAM taken as RAM − 2 GiB, with free RAM from 8 GiB to RAM as a sensitivity band); and (b) F_node gives fewer duty runs than F_mgr. Supported if both hold.
- **H3.** On the scaled host, once swap is touched the per-run time rises more than 3×: in the swap arm, B = median per-run makespan (round wall time / N) over the rounds of the largest N in which no round touched swap; at the smallest N in which every round touched swap, the median per-run makespan exceeds 3 × B. Not testable if no step touches swap or none stays below it. Raw per-run total times are reported beside it, because two shared CPUs already slow concurrent runs without any swap.

## Negative controls

- **NC1.** In each class, `noop` has the lowest median `peak_tree_rss` of the Python contracts. The Rust contract has no interpreter and is predicted *below* `noop`.
- **NC2.** In each class, median(`alloc_1g`) − median(`noop`) is within 10% of 1 GiB (0.9 to 1.1 GiB).
- **NC3.** With `total: 8` (one duty run), the second of two concurrent duty runs waits, in every round.

## Comparison release

The single-run phase is repeated on `v0.6.0-rc19` with the same contracts and classes, 10 runs per cell if disk and time allow (the minimum is the nondet class). It is descriptive: median ratios per contract and class, no hypothesis.

## Deliverables

The harness, raw JSONL records, the RSS table per class and contract, the concurrency and admission records, H1–H3 and NC1–NC3 judged by `verify.py` from `data/`, a sizing table for 4/8/16/32 GiB servers with and without swap (swap = 8 × RAM, the documented ratio; threads = RAM / 2; a 2 GiB reserve for the OS and node, as F_node assumes) giving the permits setting to use, and a short docs proposal reconciling the three statements.

## Pilot runs before this commit (not data)

One run of each cell on rc17 (debug mode `safe`, which captures stderr) to fix the harness and two contract bugs (`gl.TreeMap` is `gl.storage.TreeMap`; a view call returns the value directly). The pilot saw, in `peak_tree_rss`: `noop` about 150 MiB, `vecdb` about 1,020 MiB and 36-47 s per run, `alloc_1g` about 1,170 MiB, `rust` 20-44 MiB; one executor process per run in every class (the second worker did not show as a process). H1 was set by the backlog before these pilots; with these numbers it is very likely to hold, and the interest is in the size of the gap and in H2/H3. Pilot records are not kept and are not used.

## Limits stated now

- Eight contracts are not the network's workload. The table bounds what these contracts use; operators can add theirs to `contracts/` and rerun.
- The page and the LLM answer are local and tiny; a large page or a long LLM answer adds memory in the manager's modules, which this study does not attribute to a run.
- A one-hour run on the operator's standby server would confirm the 16 GB row directly. It is optional, read-only for the validator (the standby node is stopped), and not part of this pre-registration.
