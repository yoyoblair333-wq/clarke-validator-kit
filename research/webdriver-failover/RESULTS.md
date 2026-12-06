# Results: GenVM v0.6.0-rc19 webdriver failover against six sidecar faults

Pre-registration: `PREREG.md` (sha256 `7a07afed...c9e5`, commit `4f104093`), amendments A1-A4 in `PREREG_AMENDMENTS.md`. 26 cells, 5,200 renders through the release `genvm-modules web` binary (`v0.6.0-rc19-x86_64-linux-release`), plus one re-run (A4). Studionet: 0 transactions. Every number below is recomputed from `data/` by `python3 -I verify.py`.

## Verdicts

- **H1: supported** - with two sidecars, a stopped sidecar, one killed mid-render and one answering 500 cost no render: 0 of 200 abstentions in each of `R-F1-n2`, `R-F2-n2`, `R-F3-n2` (93, 102 and 103 renders were retried from the failed sidecar, all correct).
- **H2: supported** - with two sidecars, a frozen sidecar (F4) still cost 108 of 200 (47.1-60.8%) and a slow-but-alive one (F5) 109 of 200 (47.6-61.3%). Both intervals contain 50%. No render was retried: every abstention was a 300 s client timeout.
- **H3: supported (watchdog restart not tested)** - with three sidecars, F4 cost 65 of 200 (26.4-39.3%), interval containing 1/3; with one, 200 of 200. Abstentions fell in every quarter of each cell (n=2: [31, 22, 28, 27]; n=3: [18, 12, 18, 17]), so nothing took the frozen sidecar out of the pick list. Whether the kit's watchdog then restarts it was **not tested** (no Docker image or Docker Hub here); see the glv-chaos result below for the simulated answer.
- **Timeout: supported** - every F4/F5 abstention ended between 300.00 and 300.04 s and was marked `timed_out`: the compiled-in client timeout (`implementation/src/common/mod.rs:715-718`), not a config value.
- **One sidecar: supported** - F1-F5 with one sidecar abstained 200 of 200 each (the retry goes back to the same sidecar).
- **All down (F6): supported** - 200 of 200 abstained, median under 0.01 s, with and without the patch.
- **NC1: pass** - no fault, 200 of 200 correct in all five configurations.
- **NC2: pass** - one sidecar stopped: 200 of 200 abstained.
- **NC3: fail** - four of the five release/patched pairs are equal; `P-F3-n2` is not (118 ok, 60 abstain, 22 page-load failures against 200 ok). See "NC3" below. With the one re-run (A4) of that cell: pass.
- **PATCH: not supported** - the abstention half held: with the patch, F4 cost 0 of 200 on two sidecars and 0 of 200 on three, and F5 0 of 200 on two (release: 108, 65 and 109). The time half did not: renders retried after the 150 s first share answered in 152.0-159.8 s (F4, n=2) and 152.0-155.1 s (F4, n=3), inside the pre-registered 150-165 s, but under F5 31 of 96 took longer than 165 s (max 181.2 s), because the healthy sidecar itself was slow in that cell (renders that were not retried took up to 30.8 s).

## Table (all cells)

| Cell | Fault | Sidecars | OK | Abstain (95% CI) | Other | Median s (95% CI) | p95 s | Max s | CPU busy % mean / max | Load max |
|:--|:--|--:|--:|:--|--:|:--|--:|--:|:--|--:|
| R-C0-n1 | C0 | 1 | 200 | 0 (0.0-1.9%) | 0 | 1.61 (1.56-1.66) | 2.00 | 2.71 | 89.4 / 100.0 | 6.68 |
| R-C0-n2 | C0 | 2 | 200 | 0 (0.0-1.9%) | 0 | 1.71 (1.67-1.76) | 2.47 | 3.00 | 94.1 / 100.0 | 7.81 |
| R-C0-n3 | C0 | 3 | 200 | 0 (0.0-1.9%) | 0 | 1.81 (1.75-1.85) | 2.53 | 3.39 | 93.3 / 100.0 | 9.48 |
| R-F1-n1 | F1 | 1 | 0 | 200 (98.1-100.0%) | 0 | 0.00 (0.00-0.00) | 0.01 | 0.03 | 82.5 / 100.0 | 6.81 |
| R-F1-n2 | F1 | 2 | 200 | 0 (0.0-1.9%) | 0 | 1.42 (1.39-1.45) | 1.73 | 1.96 | 67.5 / 100.0 | 4.08 |
| R-F1-n3 | F1 | 3 | 200 | 0 (0.0-1.9%) | 0 | 1.29 (1.28-1.30) | 1.52 | 1.83 | 42.0 / 98.5 | 1.2 |
| R-F2-n1 | F2 | 1 | 0 | 200 (98.1-100.0%) | 0 | 0.63 (0.62-0.63) | 1.03 | 1.05 | 79.5 / 100.0 | 6.25 |
| R-F2-n2 | F2 | 2 | 200 | 0 (0.0-1.9%) | 0 | 3.88 (3.74-3.94) | 4.99 | 5.50 | 100.0 / 100.0 | 10.46 |
| R-F3-n1 | F3 | 1 | 0 | 200 (98.1-100.0%) | 0 | 0.05 (0.05-0.05) | 0.06 | 0.07 | 100.0 / 100.0 | 10.1 |
| R-F3-n2 | F3 | 2 | 200 | 0 (0.0-1.9%) | 0 | 2.72 (2.68-2.77) | 3.55 | 4.51 | 100.0 / 100.0 | 11.14 |
| R-F4-n1 | F4 | 1 | 0 | 200 (98.1-100.0%) | 0 | 300.01 (300.00-300.01) | 300.01 | 300.03 | 100.0 / 100.0 | 10.3 |
| R-F4-n2 | F4 | 2 | 92 | 108 (47.1-60.8%) | 0 | 300.00 (4.06-300.00) | 300.01 | 300.02 | 100.0 / 100.0 | 9.81 |
| R-F4-n3 | F4 | 3 | 135 | 65 (26.4-39.3%) | 0 | 2.99 (2.84-3.22) | 300.01 | 300.02 | 100.0 / 100.0 | 11.55 |
| R-F5-n1 | F5 | 1 | 0 | 200 (98.1-100.0%) | 0 | 300.01 (300.01-300.01) | 300.01 | 300.02 | 100.0 / 100.0 | 9.99 |
| R-F5-n2 | F5 | 2 | 91 | 109 (47.6-61.3%) | 0 | 300.00 (3.43-300.00) | 300.01 | 300.04 | 100.0 / 100.0 | 10.21 |
| R-F6-n2 | F6 | 2 | 0 | 200 (98.1-100.0%) | 0 | 0.00 (0.00-0.00) | 0.01 | 0.01 | 100.0 / 100.0 | 6.35 |
| P-C0-n1 | C0 | 1 | 200 | 0 (0.0-1.9%) | 0 | 3.08 (3.00-3.33) | 4.42 | 4.95 | 100.0 / 100.0 | 10.46 |
| P-C0-n2 | C0 | 2 | 200 | 0 (0.0-1.9%) | 0 | 2.84 (2.79-2.90) | 3.66 | 3.97 | 100.0 / 100.0 | 13.95 |
| P-F1-n2 | F1 | 2 | 200 | 0 (0.0-1.9%) | 0 | 3.69 (3.50-3.96) | 6.00 | 7.36 | 100.0 / 100.0 | 13.4 |
| P-F2-n2 | F2 | 2 | 200 | 0 (0.0-1.9%) | 0 | 4.86 (4.77-5.00) | 7.49 | 31.85 | 99.9 / 100.0 | 16.32 |
| P-F3-n2 | F3 | 2 | 118 | 60 (24.1-36.7%) | 22 | 87.81 (42.61-109.32) | 178.90 | 186.31 | 99.9 / 100.0 | 72.07 |
| P-F4-n1 | F4 | 1 | 0 | 200 (98.1-100.0%) | 0 | 300.01 (300.01-300.01) | 300.02 | 300.07 | 100.0 / 100.0 | 39.03 |
| P-F4-n2 | F4 | 2 | 200 | 0 (0.0-1.9%) | 0 | 152.09 (5.70-152.51) | 154.93 | 159.79 | 100.0 / 100.0 | 10.97 |
| P-F4-n3 | F4 | 3 | 200 | 0 (0.0-1.9%) | 0 | 3.28 (3.03-3.70) | 153.82 | 155.06 | 100.0 / 100.0 | 12.56 |
| P-F5-n2 | F5 | 2 | 200 | 0 (0.0-1.9%) | 0 | 30.48 (22.86-152.36) | 177.32 | 181.15 | 100.0 / 100.0 | 11.38 |
| P-F6-n2 | F6 | 2 | 0 | 200 (98.1-100.0%) | 0 | 0.00 (0.00-0.00) | 0.01 | 0.03 | 100.0 / 100.0 | 9.24 |

"Other" counts answers that were neither correct nor `WEBDRIVER_UNAVAILABLE` (here only `WEBPAGE_LOAD_FAILED`). CPU and load are for the whole machine, which other jobs shared throughout (compilers, fuzzers, browser tests); the timings are therefore loose upper bounds, and the shares are what the hypotheses use.

## What it means

- **The failover works for crashes.** A sidecar that is stopped, killed in the middle of a render, or answering 5xx costs nothing once a second sidecar is listed. Before rc19 (rc17, which nodes ship) every such render was an abstention.
- **It does not cover a hang.** The first sidecar is chosen at random (`genvm-web-default.lua:63-65`) and a timeout is deliberately not retried (`:11-14`). A frozen or very slow sidecar therefore keeps costing 1/n of renders, each after a full 300 s wait, until something restarts it. With two sidecars that is about half: a second sidecar halves the damage of the failure the kit's TROUBLESHOOTING entry 3 describes; it does not remove it.
- **The patch closes that gap** in this test (0 abstentions under F4 and F5) at the price of a ~150 s answer for the renders that hit the hung sidecar, and of cutting any legitimate render on a healthy sidecar that takes longer than 150 s. Its tests (`data/patch_tests.json`, 11 of 11) show the lone-sidecar path and the 400/500/dead-host paths unchanged.
- **For validators:** nothing to do until a node release ships GenVM rc19 or later (`changelog.mdx:58-59`: nodes ship rc17). On that day, `operator/` has the compose override, the config line and a watchdog that covers every sidecar.

## NC3 and the re-run (A4)

In the first `P-F3-n2` run the failures were on the healthy sidecar B: 37 renders went to B first, got a 5xx (or a broken read) and were retried onto A's 500; 22 went to A first and then failed on B; 22 were page-load failures inside B; 1 failed without a retry. Correct renders by quarter: [50, 35, 2, 31]. The machine's load reached 72; B's log shows 40 failed renders and 12 "could not open a page" (`data/rerun/P-F3-n2.first-run.sidecar-B-log-counts.txt`). No render timed out (0), so the patched branch never ran. Re-run once, unchanged, at normal load: 200 of 200 correct (`data/rerun/P-F3-n2.jsonl`). The pre-registered verdict stays "fail".

## Tooling delivered

- `patch/`: the Lua patch (diff against `81ffbf0` and the full file); `scripts/test_patch.py`, 11 cases against the release binary with stub sidecars, all pass.
- `operator/`: `docker-compose.webdriver-2.yaml` (checked with `docker compose config` against the node's compose service: two identical sidecars on 4444/4445), `genvm-module-web.two-sidecars.yaml`, `webdriver-watchdog-each.sh` (4 tests with a fake `docker`), `OPERATOR-NOTE.md`.
- `chaos/`: a patch to the kit's glv-chaos: the new experiment `webdriver-hang-one-of-two`, probes and clean checks that follow the fault's `container`, and a simulated host with a second sidecar. The full suite passes on a scratch copy (151 = 145 existing + 6 new). Simulated result: with the kit's single-container watchdog a frozen second sidecar is never restarted (FAIL, rollback unpauses it); with `webdriver-watchdog-each.sh` it is (PASS).

## Limits

- The sidecars are the `81ffbf0` webdriver run as processes with the machine's Chromium, not the node's `0.0.12` image (Docker Hub is not reachable here). F4 is SIGSTOP of every process of the sidecar, the process-level equivalent of `docker pause`. The failover logic under test is all in the web module, which is the release binary.
- The renders go to the web module over its wire protocol, not through a contract execution; that the node turns the fatal `WEBDRIVER_UNAVAILABLE` into a Timeout vote is from source (`implementation/src/common/mod.rs:246-262`), not observed.
- The machine was shared and often saturated; amendments A2 (pacing) and A3 (restart retry) and the A4 re-run all trace back to that. Timings should not be read as what a dedicated validator host would see.
- A related report about the shared webdriver went privately to the GenVM maintainers; nothing from it is used here.
