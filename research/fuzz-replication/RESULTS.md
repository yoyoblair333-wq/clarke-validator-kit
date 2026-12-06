# Results: Labs' 11 GenVM fuzz harnesses, 30 seconds vs 1 hour

Generated from `data/` by `scripts/render.py`; `verify.py` checks this file is current.

Targets completed: **9/11**. Crashes, hangs and property failures found: **0** (any would be reported privately to GenLayer Labs; none is described here).

## H1: does an hour reach paths the 30-second CI budget does not?

Pre-registered test: some target saves more than twice as many new corpus items in 1 hour as in 30 seconds, from the same seeds.

| Target | New paths 30s | New paths 1h | Ratio 1h/30s | More than 2x? | Cvg 30s -> 1h | Verdict |
|---|---|---|---|---|---|---|
| `leader-result-raw` | 468 | 580 | 1.24 | no | 12.00% -> 12.14% | MORE_PATHS |
| `leader-result-structured` | 807 | 1226 | 1.52 | no | 19.05% -> 19.19% | MORE_PATHS |
| `entry-data-raw` | 545 | 710 | 1.30 | no | 26.28% -> 26.34% | MORE_PATHS |
| `entry-data-structured` | 616 | 1010 | 1.64 | no | 16.77% -> 17.24% | MORE_PATHS |
| `runners-parse-raw` | 824 | 2770 | 3.36 | yes | 12.61% -> 19.41% | MORE_PATHS |
| `runners-parse-structured` | 960 | 1645 | 1.71 | no | 12.88% -> 14.19% | MORE_PATHS |
| `genvm-storage` | 427 | 839 | 1.96 | no | 10.65% -> 11.04% | MORE_PATHS |
| `gvm-tree-map` | 423 | 690 | 1.63 | no | 50.72% -> 51.39% | MORE_PATHS |
| `gvm-gl-call-roundtrip` | 698 | 1674 | 2.40 | yes | 25.34% -> 25.98% | MORE_PATHS |
| `genvm-modules-complete-json` | - | - | - | - | - | NOT_RUN_BUILD_INPUTS_BLOCKED |
| `genvm-modules-normalize-whitespace` | - | - | - | - | - | NOT_RUN_BUILD_INPUTS_BLOCKED |

**H1: SUPPORTED** (2 of 9 completed targets more than doubled).

## H2: does `leader-result-raw` hold its properties for the full hour?

`leader-result-raw` ran 52,409,373 executions in the hour (14,558/s on the final reading), ending at 829 paths and 12.14% edge coverage, with 0 saved crashes, 0 saved hangs and 0 crashing seeds.

**H2: HELD.** One hour on one core is a modest budget, so this is weak evidence of safety, not proof.

## What this does and does not show

- A path count that keeps rising after 30 seconds means the CI budget stops before the search is done; it does not by itself mean a bug is hiding in the unexplored part.
- Coverage (`bitmap_cvg`) is the share of instrumented edges in the whole binary, including library code a harness cannot reach, so its absolute level is low for every target; the change between 30 s and 1 h is the useful signal.
- No result here is a security audit. A clean hour is reported so the negative is on record.
