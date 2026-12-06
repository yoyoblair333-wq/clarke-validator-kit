# What a GenVM run really costs in memory: permits against measured RSS, and a sizing table for validator servers

**In plain English:** GenVM prices a duty (validator) run at 8 "permits", described as 8 GiB. I measured the real memory of runs on the GenVM release the node ships (`v0.6.0-rc17`). I used Labs' own test host, 8 contracts, 3 run classes and 10 runs each. **A typical run peaks at about 150-180 MiB. The median over 80 duty runs is 165.5 MiB, about 1/50 of what its permits reserve.** The heaviest realistic contract, one that loads the bundled embedding model, peaks at 1,021.3 MiB. A sync replay uses as much memory as a duty run, though it is priced at half. A Rust contract uses about 21.5 MiB.

The three published permit rules then give very different answers for the recommended 16 GB + 128 GB swap server:

- The manager's own rule counts free RAM plus swap. It admits 16 duty runs. That is more model-loading runs than the RAM can hold.
- The node's rule (the default when the node starts GenVM) caps it at 1.
- The example config's `permits: 32` is lowered to that same 1 by the node.

**For node operators: leave `genvm.permits` empty.** The node's cap is safe. On these contracts it is also conservative: RAM holds 2-14× more worst-case runs than it admits, and 12-86× more typical runs. Don't run a standalone manager with `total: null` on a big-swap host.

Independently verified: the hypotheses, contracts, sampling rule, decision rules and negative controls were committed before any measured run (`PREREG.md`, commit `3eb529d1`, sha256 `bf6b9717dd21a76357eaa2c0c0325a1161b8ddfce4d98ad0447aeef83bdbc32e`). Five dated amendments are in `PREREG_AMENDMENTS.md`. `python3 -I verify.py` recomputes every number below from the raw records in `data/`, offline, with the standard library only. Studionet transactions: **0**.

## Results

| Hypothesis | Verdict |
|:--|:--|
| H1: a duty run peaks well under its 8 GiB (median < 2 GiB) | **supported**: median 165.5 MiB, max 1,021.4 MiB |
| H2: on 16 GB + 128 GB swap, the manager's rule admits more duty runs than RAM holds, and the node's rule admits fewer | **supported**: 16 runs × 0.997 GiB = 15.96 GiB > 14.90 GiB; node rule 1 run. This holds for model-loading runs only. |
| H3: once swap is touched, per-run time rises more than 3× | **not testable**: the shared build machine ran out of memory during the swap arm (A5). The one clean swapping round was 1.07× slower. |

| Per-run peak RSS, rc17, median of 10 (MiB) | det | duty (nondet) | sync |
|:--|--:|--:|--:|
| `noop` (Python) | 149.0 | 149.7 | 149.0 |
| ordinary Python contracts (storage, 4 MiB calldata, web render, LLM call, contract call) | 152-174 | 152-177 | 150-174 |
| `vecdb` (embedding model + VecDB) | 1,021.3 | 1,021.3 | 1,021.2 |
| `rust` (Rust SDK example) | 21.1 | 21.5 | 20.5 |
| `alloc_1g` control (1 GiB buffer) | 1,174.2 | 1,174.2 | 1,174.3 |

- **Controls pass:** `noop` is the lowest Python contract in every class. 1 GiB control − `noop` = 1.0005-1.0013 GiB. With 8 permits, a second duty run waits (3 of 3 rounds).
- **Admission works as documented:** 32 permits start 4 duty runs at once, and the fifth waits about 21 s. The manager's autodetection counts `MemFree`, not `MemAvailable`: in 5 discriminating starts it gave 8 permits, where available memory would have given 20.
- **rc19** (newest tag) is within 2.2% of rc17, except the web and LLM contracts at +12% (about 21 MiB).
- **Not settled here:** whether swapping slows runs 3×. The concurrency phase ran into the build machine's shared memory limit, not the scaled host's (details and the clean rounds in `RESULTS.md`, section 5).

## Sizing table (what to set)

Per-run figures are this study's measurements: the worst realistic contract (`vecdb`, p95 0.997 GiB) and a typical Python contract (median 0.162 GiB). Each row reserves 2 GiB for the OS and node, uses threads = RAM / 2, and uses swap = 8 × RAM (the documented 16 : 128 ratio). "Duty" is duty runs at once.

| RAM | Swap | Threads | Manager rule (`total: null`) | Node rule (default) | `permits: 32` after the node's clamp | Worst-case runs RAM holds | Typical runs RAM holds | Manager rule, worst-case demand | Permits to set |
|:--|:--|--:|:--|:--|:--|--:|--:|:--|:--|
| 4 GiB | 0 GiB | 2 | 8 permits, 1 duty | 2 permits, 1 duty | 1 duty | 2 | 12 | 1.0 GiB | leave empty (2) |
| 4 GiB | 32 GiB | 2 | 34 permits, 4 duty | 2 permits, 1 duty | 1 duty | 2 | 12 | 4.0 GiB (over RAM) | leave empty (2) |
| 8 GiB | 0 GiB | 4 | 8 permits, 1 duty | 6 permits, 1 duty | 1 duty | 6 | 36 | 1.0 GiB | leave empty (6) |
| 8 GiB | 64 GiB | 4 | 70 permits, 8 duty | 6 permits, 1 duty | 1 duty | 6 | 36 | 8.0 GiB (over RAM) | leave empty (6) |
| 16 GiB | 0 GiB | 8 | 14 permits, 1 duty | 14 permits, 1 duty | 1 duty | 14 | 86 | 1.0 GiB | leave empty (14) |
| 16 GiB | 128 GiB | 8 | 142 permits, 17 duty | 14 permits, 1 duty | 1 duty | 14 | 86 | 17.0 GiB (over RAM) | leave empty (14) |
| 32 GiB | 0 GiB | 16 | 30 permits, 3 duty | 30 permits, 3 duty | 3 duty | 30 | 184 | 3.0 GiB | leave empty (30) |
| 32 GiB | 256 GiB | 16 | 286 permits, 35 duty | 30 permits, 3 duty | 3 duty | 30 | 184 | 34.9 GiB (over RAM) | leave empty (30) |

Reading it:

- With the node starting GenVM, the node's cap always binds, and swap never raises it.
- It is safe on every row.
- A setting above the cap is lowered by the node (`setup-guide.mdx:602`), so a larger value buys nothing.
- The manager's own rule overcommits RAM with model-loading runs once swap is counted. It matters only for a manager started on its own.
- The table bounds what these 8 contracts use. A contract that loads a bigger model needs its own row: add it to `contracts/` and rerun.

Docs wording that reconciles the three statements: [`docs_proposal.md`](docs_proposal.md).

## Files

| Path | What |
|:--|:--|
| `PREREG.md`, `PREREG.sha256`, `prereg/` | pre-registration, frozen plan and decision rules, frozen-input hashes, the word-scan hash list, the recorded harness change (A1/A3) |
| `PREREG_AMENDMENTS.md` | A1-A5, dated, with what had been seen |
| `RESULTS.md` | full tables: all classes, admission, autodetection, concurrency rounds, rc19 |
| `docs_proposal.md` | proposed text for three docs pages |
| `contracts/`, `pages/`, `config/` | the 9 contracts, the test page, the web module config |
| `scripts/harness.py` | drives the release manager through Labs' `MockHost`. Phases: `rss`, `conc`, `admit`, `autoperm` |
| `scripts/stack.sh`, `scripts/fixtures.py`, `scripts/make_llm_config.py` | page server, LLM stub, webdriver sidecar, LLM module config |
| `scripts/analyze.py` | writes `data/results.json` |
| `data/*.jsonl` | raw records: `rss-rc17` (250), `rss-rc19` (90), `admit-rc17` (21), `autoperm-rc17` (10), `conc-rc17` (36) |
| `data/oom_kills.tsv`, `data/cgroup_counters.json` | kernel OOM-kill lines and cgroup counters from the concurrency phase |
| `verify.py`, `MANIFEST.sha256` | re-derivation and file hashes |

## Reproduce

```sh
# in a fresh shell, from this folder, with nothing else needed:
python3 -I verify.py
# optional live check against an unpacked GenVM release:
GENVM_RELEASE=/path/to/genvm python3 -I verify.py
```

To re-measure, unpack a GenVM release, run its `genvm-post-install`, clone `genvm-manager` at the same tag for `tests/runner`, build the `webdriver/` sidecar, and then:

1. `WEBDRIVER=<sidecar dir> scripts/stack.sh up <release> <work>`
2. `GENVM_TEST_RUNNER=<clone>/tests/runner python3 scripts/harness.py rss --release <release> --label <tag> --out data/rss-<tag>.jsonl`

The page server needs `192.88.99.78` on the loopback interface. The release's executor config must point its modules at ports 3931/3932 (`PREREG.md`, set-up).
