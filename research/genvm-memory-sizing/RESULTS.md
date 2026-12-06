# Results: what a GenVM run really costs in memory

Every number here is recomputed from `data/` by `verify.py`. The decision rules are the ones in `PREREG.md` / `prereg/plan.json`. The deviations are in `PREREG_AMENDMENTS.md` (A1-A5). Studionet transactions: **0**.

## 1. Peak memory per run, GenVM v0.6.0-rc17 (the release node v0.6.1 ships)

Median `peak_tree_rss` in MiB (sum of resident memory over the executor process tree, sampled every 10 ms). 10 runs per cell, all 250 returned. Each run used one executor process, in every class.

| Contract | det | nondet | sync | nondet range | nondet sum of VmHWM | nondet cgroup delta | nondet median time |
|:--|--:|--:|--:|--:|--:|--:|--:|
| `noop` | 149.0 | 149.7 | 149.0 | 148.5-150.4 | 150.2 | 122.2 | 0.57 s |
| `storage_heavy` | 152.2 | 152.1 | 152.8 | 151.9-153.8 | 153.6 | 125.5 | 4.78 s |
| `big_calldata` | 174.2 | 174.2 | 173.9 | 172.5-174.3 | 174.2 | 150.0 | 0.74 s |
| `web_render` | n/a | 176.9 | 149.7 | 175.5-177.5 | 177.3 | 133.4 | 2.03 s |
| `llm_call` | n/a | 177.2 | 150.8 | 175.5-177.5 | 177.3 | 133.0 | 1.28 s |
| `vecdb` | 1,021.3 | 1,021.3 | 1,021.2 | 1,021.0-1,021.4 | 1,021.3 | 991.5 | 74.05 s |
| `c2c` | 156.7 | 158.0 | 157.6 | 156.6-158.5 | 158.3 | 128.2 | 0.86 s |
| `rust` | 21.1 | 21.5 | 20.5 | 19.5-41.8 | 22.1 | 13.1 | 0.26 s |
| `alloc_1g` (control) | 1,174.2 | 1,174.2 | 1,174.3 | 1,174.0-1,174.5 | 1,174.2 | 1,148.2 | 2.7 s |

- The three measures agree. The per-process high-water mark sits 0.5 MiB above the sampled peak. The cgroup delta is lower because part of the interpreter's mapped files was already charged before the run.
- **A Python run's floor is about 150 MiB.** That is the interpreter and the standard library. ADR-017's process cost *a* ≈ 1 GiB is about 7× what was measured. The Rust contract has no interpreter and uses about 21 MiB.
- **Sync replays cost as much memory as duty runs.** Sync is priced at 4 permits and nondet at 8. For `vecdb` the two used 1,021.2 and 1,021.3 MiB. The nondet-only cost (a render or LLM call) is about 27 MiB, in the executor.
- Loading the bundled embedding model (`vecdb`) is the only realistic contract here near 1 GiB.
- Times are on 2 CPUs shared with other studies (load average 5-11), so only the order of the times means anything.

## 2. Hypotheses

| | Rule | Measured | Verdict |
|:--|:--|:--|:--|
| H1 | median nondet peak < 2 GiB, every run < 8 GiB | median **165.5 MiB** over 80 runs, max 1,021.4 MiB | **supported** |
| H2 | 16 GB / 128 GB host, 16 threads: F_mgr duty runs × worst p95 > RAM, and F_node < F_mgr | F_mgr 132 permits = 16 duty runs × 0.997 GiB = 15.96 GiB > 14.90 GiB (15 runs and 14.96 GiB at the low end of the free-RAM band); F_node 12 permits = 1 duty run | **supported** |
| H3 | swap arm: per-run time at the first all-swapping step > 3 × the last clean step | no step had every round touch swap (A5) | **not testable** |

H2 holds only for model-loading runs. With typical contracts (median 0.16 GiB), 16 duty runs need about 2.6 GiB. A 16 GiB server holds 86 such runs (sizing table).

## 3. Negative controls

| Control | det | nondet | sync |
|:--|:--|:--|:--|
| NC1 `noop` lowest of the Python contracts | pass | pass | pass |
| Rust below `noop` (predicted) | yes | yes | yes |
| NC2 `alloc_1g` − `noop` within 10% of 1 GiB | 1.0012 GiB, pass | 1.0005 GiB, pass | 1.0013 GiB, pass |
| NC3 with 8 permits the second duty run waits | | 3 of 3 rounds, pass | |

## 4. Admission and autodetection (rc17)

- **8 permits, 2 concurrent duty runs of `storage_heavy`:** in every round one starts at once and the other starts 4.6-4.9 s later, when the first ends.
- **32 permits, 5 concurrent runs:** four start within 0.06 s, and the fifth starts 20.7, 21.7 and 23.3 s after submission. The registered 0.05 s rule counts round 2 as "none waited", because the manager frees permits before the client has the result (see the note in `PREREG_AMENDMENTS.md`).
- **Autodetection (A1):** the 5 registered starts (`per_gib: 1`) all gave 8 permits. They could not separate free from available memory: both fell below the floor. In the 5 discriminating starts (`per_gib: 4`), free RAM was 1.6-1.8 GiB, giving 8, and available RAM was 5.9 GiB, giving 20. The manager gave **8 every time**: it counts `MemFree` + free swap, as `genvm-configuration.mdx:415` says.

## 5. Concurrency on a 2 GiB cgroup-scaled host (rc17, `vecdb` duty runs)

Per round: wall time, the peak tree RSS, the peak swap of the scaled cgroup, and how many runs returned.

| Arm | N | Rounds (wall s / peak RSS MiB / swap MiB / returned) |
|:--|--:|:--|
| noswap | 1 | 67.0/1021/0/1; 67.6/1021/0/1; 62.3/1021/0/1 |
| noswap | 2 | 76.8/2037/5/2; 77.0/2038/6/2; 112.4/2033/7/2 |
| noswap | 3 | 170.5/2109/7/2; 104.8/2103/7/1; 194.7/2109/8/2 |
| swap | 1 | 90.3/1021/1/1; 95.4/1021/0/1; 91.0/1021/0/1 |
| swap | 2 | 194.2/2038/303/2; 48.9/1889/132/0; 4.8/449/13/0 |
| swap | 3 | 1.4/29/7/0; 180.9/2079/319/0; 5.7/458/7/0 |

- The shared 6 GiB machine cgroup ran out during this phase (A5, `data/oom_kills.tsv`, `data/cgroup_counters.json`). The no-swap arm's own 2 GiB limit was never hit (`failcnt` 0). The swap arm's later rounds were killed within seconds, so they say nothing about the workload.
- The one clean swapping round (swap, N = 2, round 1) touched 303 MiB of swap. Its per-run makespan was 97.1 s, against 91.0 s for single runs in the same arm (1.07×). That is far from the 3× of H3, but it is one round, and H3 stays untested by its rule.
- The time to start was 0.04-0.07 s in every round: with 24 permits nothing queued, and memory pressure did not delay starts.

## 6. rc19 against rc17 (nondet class, A4)

| Contract | rc17 median MiB | rc19 median MiB | rc19 / rc17 |
|:--|--:|--:|--:|
| `noop` | 149.7 | 151.2 | 1.010 |
| `storage_heavy` | 152.1 | 155.4 | 1.022 |
| `big_calldata` | 174.2 | 176.6 | 1.014 |
| `web_render` | 176.9 | 198.6 | 1.123 |
| `llm_call` | 177.2 | 198.2 | 1.119 |
| `vecdb` | 1,021.3 | 1,023.8 | 1.002 |
| `c2c` | 158.0 | 159.6 | 1.010 |
| `rust` | 21.5 | 21.6 | 1.005 |
| `alloc_1g` | 1,174.2 | 1,176.6 | 1.002 |

All 90 rc19 runs returned. The two module-calling contracts use about 21 MiB more on rc19. The rest are within 2.2%.

## 7. Limits

- Eight contracts are not the network's workload. A contract that loads a larger model, or holds more data in memory, will use more. Add it to `contracts/` and rerun `scripts/harness.py`.
- The page (13 kB) and the LLM answer (`OK`) are tiny. Memory used by the manager's in-process web and LLM modules is not attributed to a run.
- The build machine is cgroup v1, 2 CPUs, shared with other studies. The 16 GB row of the sizing table is arithmetic from measured per-run peaks, not a run on such a host. A one-hour read-only run on a 16 GB standby server would confirm it.
