# Direct Mode fidelity: where genlayer-test's in-memory runner disagrees with GenVM

**A Direct Mode test can pass while the same contract fails on GenLayer. I ran 61 paired
micro-contracts in genlayer-test's Direct Mode and on studionet (GenVM), with the same
runner hash on both sides. 39 of the 61 behaved differently, and the Direct Mode
documentation mentions only 3 of those 39. In 17 cases the Direct Mode call succeeds
while GenVM rejects the same call. Examples: a failed call keeps its storage writes, a
method without `@gl.public` can be called, value can be sent to a non-payable method,
and a `float` return value is accepted. In 16 more, both sides succeed but return
different values or leave different storage: a tuple stays a tuple, `hash()` changes on
every run, `warp()` leaves `time.time()` on the host clock, and a mocked LLM reply of
`"100"` comes back as an `int`. All 10 negative controls matched, and a repeated studionet
run gave identical results. The same divergences are present in genlayer-test 0.30.2,
the current PyPI release, and at the pinned `main` commit `aa8f27f`. The suite includes a
drop-in pytest file in which every undocumented divergence is one failing test, and a
40-line patch to the documentation.**

Independently verified: `python3 verify.py` (stdlib only) re-derives every number below
from the raw logs and checks the pre-registration and manifest hashes.

## Results

| | |
|---|---|
| Cases | 71: 10 negative controls + 61 test cases in 17 classes |
| Negative controls (must be 10/10) | **10/10 match** |
| Studionet repeat (CTL01, CTL03 deployed and run twice) | **2/2 identical** |
| Test cases that diverge (arm A: same runner hash on both sides) | **39 / 61** |
| …stated in `docs/direct-runner.md` | 3 (L1 validators, L4 messages to an address, mocks required) |
| …**not stated anywhere in the docs** | **36** (17 distinct mechanisms; plus 1 incidental finding) |
| Direct call succeeds, GenVM call fails | 17 (15 undocumented) |
| Both succeed, different value or storage | 16 |
| Both fail, but Direct keeps the failed call's storage writes | 4 |
| Direct call fails, GenVM call succeeds | 2 (`sys.exit(0)`; an unmocked fetch, documented) |
| Errors other than `UserError` whose text survives on chain | **0 / 7**: GenVM reports only `exit_code 1` |
| Same verdict in genlayer-test `aa8f27f` / 0.30.2 as in arm A | 59/59 and 59/59 (2 cases not applicable) |
| Pre-registered predictions correct | 57 / 61 |
| Every divergence reproduced by a minimal contract | 21/21 reproducers diverge on studionet and in both Direct runs |
| Studionet transactions | 206 (144 main, 40 reproducers, 14 rejected first attempt, 8 pilots) |

The full per-case table, with transaction hashes, is in [`results/MATRIX.md`](results/MATRIX.md)
(machine-readable: `results/matrix.json`).

### The undocumented divergences, one line each

Each row has a minimal reproducer in `reproducers/contracts/` and, except the error-text
row, a failing test in `reproducers/test_known_divergences.py`. Studionet transaction
hashes are in the test docstrings.

| # | What a Direct Mode test sees | What GenVM does | Cases |
|---|---|---|---|
| R01 | A call that raises **keeps its storage writes**, so `expect_revert` followed by a state check passes | Every write of the failed call is discarded | ROLL01–04 |
| R02 | `sys.exit(0)` raises `SystemExit` | Returns `None` | UERR03 |
| R03 | Returning `float`, NaN, a `set`, a plain object or `{1: "a"}` works | Call fails (`exit_code 1`): calldata cannot encode it | FLT01, FLT04, RET02, RET03, RET05 |
| R04 | Returning a tuple, `TreeMap`, `DynArray` or stored dataclass gives that Python object | Arrives as `list` / `dict` | RET01, STO02–04 |
| R05 | Recursion 5000 deep works: the recursion limit is **100000**, set process-wide by the `py_ecc` dependency (`py_ecc/__init__.py:13`) | Fails | REC01 |
| R06 | `hash("…")`, `set` order and `random` change on every test run | Fixed (`hash("a") == 1044374687`) | HASH01–03 |
| R07 | `warp()` moves only `datetime.datetime.now()`; `time.time()`, `date.today()`, `utcnow()` stay on the host clock | All clocks follow the transaction time | TIME02–04 |
| R08 | A method with no `@gl.public` decorator, or with `@gl.private`, can be called | Call refused | DISP01, DISP04 |
| R09 | Value sent to a non-payable method is accepted | Call refused | DISP02 |
| R10 | A `@gl.public.view` that writes storage keeps the write | A read never changes state | DISP03 |
| R12 | Mocked web responses have no headers | 23 headers for the pinned file | NDW02 |
| R13 | `web.render(mode="text")` returns the mock body verbatim | Browser-rendered text (different hash) | NDW03 |
| R14 | `gl.nondet.web.get` / `exec_prompt` work outside `run_nondet` | Call fails | NDW04, NDL03 |
| R16 | A mocked LLM reply that parses as JSON (`"100"`, `'{"a": 1}'`) is returned as `int` / `dict`, even without `response_format="json"` | `exec_prompt` returns `str` | NDL01, NDL02 |
| R18 | A leader function may return a value calldata cannot encode | Call fails | NDV02 |
| R19 | Storage can be written inside a leader function | Call fails | NDV03 |
| R20 | `sys.platform == "linux"`, host files readable, threads start | `wasi`; no files; no threads | SBX01–03 |
| R21 | *Incidental, not a pre-registered case:* a second comment line directly under `# { "Depends": … }` loads fine | Deployment rejected: `invalid_contract runner malformed` | found by amendment 1 |
| — | `expect_revert("my message")` matches any exception's text | Errors other than `UserError` carry only `exit_code 1` | EXC01–03, ROLL02, OVF01, CALL03, MSG02 |

The three documented divergences behave as the docs say. Validators never run (NDV01,
which got `MAJORITY_DISAGREE` on studionet). An unmocked request raises (NDW05). A
transfer message to an address is silently dropped, where GenVM refuses a transfer larger
than the contract's balance (MSG01).

### What matched

These all matched: plain arithmetic, strings, `TreeMap`/`DynArray`/dataclass storage,
`UserError` messages, `gl.advanced.user_error_immediate`, u256/i64 overflow on store,
unbounded int returns, `0.1 + 0.2` and six transcendental functions (bit-identical), a
2 MB string return, a 1 GiB allocation (GenVM allowed it), `datetime.now()` under
`warp`, calldata edge values (2**256+5, empty `str`/`bytes`, wrong argument count),
`Address` and `bytes` returns, the "no messages inside nondet" guard, `strict_eq`, and a
float storage field.

## How GenLayer could adopt this

1. **Drop-in failing tests.** Copy `reproducers/test_known_divergences.py` and
   `reproducers/contracts/v03/` into genlayer-testing-suite (for example under
   `tests/gltest_direct/fidelity/`, marked `xfail(strict=True)`). Each of the 18 tests
   fails today with genlayer-test `aa8f27f` and 0.30.2 (`results/test_known_divergences_gltest-*.txt`).
   A test starts passing when Direct Mode is fixed, and strict xfail then flags it.
2. **Docs patch.** `docs_patch/direct-runner.md.patch` adds a "Known divergences from
   GenVM" table under Limitations in `docs/direct-runner.md`. It applies cleanly to `aa8f27f`.
3. **Where the fixes would go** (suggestions only; none were made):
   * `loader._make_contract_proxy`: snapshot storage before each call and restore it on
     an exception (`VMContext.snapshot()` already exists). Round-trip return values
     through calldata, as the proxy already does for arguments. Apply the bootloader's
     public, payable and view checks (`check_abstracts` in `_genlayer_bootloader.py`).
   * `_DirectRunNondet`: make storage read-only while `leader_fn` runs, calldata-encode
     its result, and refuse nondet calls when no leader function is running.
   * `wasi_mock._handle_llm_request`: parse JSON only when `response_format == "json"`.
   * `VMContext.activate`: also patch `time.time`, `date.today` and `utcnow`; restore the
     recursion limit to Python's default; seed `random`; run tests with a fixed
     `PYTHONHASHSEED`.

## Method

* **Pre-registration first.** The case list, each case's predicted outcome and the
  comparison rules were committed before any case ran: `PREREG.md`, `prereg.json`,
  `prereg.sha256`, commit `eee0c18`. One amendment followed, before any comparison
  (`PREREG_AMENDMENTS.md`, commit `75d5b85`). Studionet had rejected the first 14
  deployments because the generated header had a second comment line. The fix moved that
  line into a docstring and changed no case logic; this is also how R21 was found.
  A second amendment, made during the main run, added a decoder for the raw base64 form
  in which studionet reports some results (2 cases). No rule changed. `verify.py` checks
  that the frozen files changed only as recorded.
* **Three Direct Mode arms.** Studionet accepts only the v0.2-layout runner
  `py-genlayer:1jb45aa8…`. genlayer-test 0.30.x loads only the v0.3 SDK layout
  (`sdk_compat.py`), and studionet rejects the v0.3 runner (pilot `0xe8c302ee…`). So:
  * **A** = genlayer-test 0.29.2 with runner `1jb45aa8…`, the same hash on both sides.
  * **B** = genlayer-test `aa8f27f` and **C** = 0.30.2, both with runner `1zr6nqk5…`.
    These use mechanically translated contracts (`cases/build.py`, `V03_RULES`).

  A and B/C agree on every applicable case, so none of the divergences is version skew.
* **Runs.** Each case was run twice per arm in Direct Mode, each run in a fresh process
  with no `PYTHONHASHSEED`, using only the documented API (`VMContext`, `sender`, `warp`,
  `mock_web`, `mock_llm`, `deal`, `value`, `deploy_contract`). On studionet, each case got
  a fresh deployment, then the call (write transaction, or a read for DISP03), then a
  `dump()` read of storage. Web and LLM cases ran leader-only, except NDV01, which
  measures consensus. Web cases fetch a file pinned by commit, and the Direct mock serves
  the same bytes.
* **Comparison** (frozen in PREREG.md, implemented in `harness/compare.py`, re-implemented
  independently in `verify.py`): outcome class, type-aware returned value, `UserError`
  message and the storage dump. Studionet reports a result either as readable text or as
  raw base64 calldata, and both are decoded.
* **Minimisation.** Each mechanism was cut down to the shortest contract that still
  diverges (`reproducers/build_repro.py`), then run twice more in Direct Mode (arms A and
  B) and once more on studionet. With the main run, that is two independent studionet
  reproductions of each divergence.

## Limitations

* **One network.** Studionet does not report its executor version in receipts. The
  runner hash is pinned and recorded, but the executor build is not.
* **Different runner in arms B and C.** Their contracts use the v0.3 runner, while
  studionet runs the v0.2 one. Arm A is the clean comparison. Arms B and C show that the
  Direct-side behaviour is unchanged in current code; they say nothing about GenVM v0.3.
* **Bundle provenance.** The v0.3 runners came from a `genvm-runners-all` bundle
  (executor `v0.3.0-rc7`) already on the machine, not downloaded for this study. Its copy
  of the shared runner `1jb45aa8…` is byte-identical (sha256 `0626f0af…`) to the one in
  the genvm-manager `v0.2.16` bundle used by arm A.
* **Single runs.** Each studionet case ran once, apart from the repeat control and the
  reproducer run. This is not a flakiness study. Web and LLM cases depend on the live
  leader; the LLM cases measure only the type of the reply.
* **Error text not in the verdict.** By pre-registration, `vm_error` messages are not
  compared; they are reported separately (0/7 retained).
* **Not covered.** Gas (L3) and persistence (L5) were not tested. Message delivery was
  observed only as success or failure.
* **Recursion limit not measured directly.** GenVM's default limit was not read. The data
  show only that 5000 deep fails by default and 100000 deep succeeds once the limit is
  raised.
* **Four predictions were wrong:**
  * UERR03: `sys.exit(0)` returns cleanly in GenVM.
  * REC01: the `py_ecc` limit was not anticipated.
  * REC02: GenVM handled 100000-deep recursion once the limit was raised.
  * BIG02: GenVM allowed a 1 GiB allocation.
* **Unstable runs.** RET05 is flagged "Direct result differs between runs" only because
  the object's `repr` contains a memory address. HASH01–03 are unstable by nature.
* **Plugin not built.** The backlog's pip-installable `gltest-fidelity` plugin was not
  built. The drop-in test file and the case harness cover the same ground.

## Reproduce

```bash
# scratch environments (paths overridable with DMF_* variables, see harness/run_direct.py)
python3 -m venv /tmp/dmf/venv29 && /tmp/dmf/venv29/bin/pip install genlayer-test==0.29.2
python3 -m venv /tmp/dmf/venv   && /tmp/dmf/venv/bin/pip install <genlayer-testing-suite@aa8f27f> genlayer-py==0.19.2
python3 -m venv /tmp/dmf/venv302 && /tmp/dmf/venv302/bin/pip install genlayer-test==0.30.2
# arm A needs genvm-universal-v0.2.16.tar.xz in $DMF_A_HOME/.cache/gltest-direct/
# arms B/C need GENVM_PREBUILT_DIR with runners py-genlayer/1z/r6nqk5…, py-lib-genlayer-std/10/pqy9vk…, py-lib-cloudpickle/0w/5cxacz…

python3 cases/build.py                       # regenerates contracts/ and prereg.json (byte-identical)
python3 harness/run_direct.py A              # and B, C
/tmp/dmf/venv/bin/python harness/run_studionet.py      # key role "dmf-runner" in ~/.config/glkit/keys.json
python3 harness/compare.py                   # results/matrix.json, results/MATRIX.md
python3 reproducers/build_repro.py           # then the three commands in its docstring
python3 verify.py                            # independent check of everything above
```

## Files

| Path | What |
|---|---|
| `PREREG.md`, `prereg.json`, `prereg.sha256`, `PREREG_AMENDMENTS.md` | Pre-registration, frozen predictions, amendment 1 |
| `cases/cases.py`, `cases/build.py` | Case definitions and the contract generator |
| `contracts/v02/`, `contracts/v03/` | The 71 case contracts (studionet runner, v0.3 SDK layout) |
| `harness/` | `direct_case.py` and `run_direct.py` (Direct Mode), `run_studionet.py`, `normlib.py` (value normal form, readable and calldata decoding), `compare.py`, `classify.py` (documentation class per divergence) |
| `data/` | Raw logs: `direct_{A,B,C}.jsonl`, `studionet.jsonl` (receipts, tx hashes, dumps), `repro_*.jsonl`, `studionet_attempt1_header_rejected.jsonl` |
| `results/` | `matrix.json`, `MATRIX.md`, pytest output of the drop-in file under two genlayer-test versions |
| `reproducers/` | `build_repro.py`, `repro.json`, 21 minimal contracts (v02 and v03), `test_known_divergences.py` |
| `docs_patch/direct-runner.md.patch` | Proposed "Known divergences from GenVM" section |
| `verify.py` | Stdlib-only independent re-derivation and hash checks |
| `MANIFEST.sha256` | sha256 of every file above |

Sources pinned: genlayer-testing-suite `aa8f27f`, genlayer-docs `264e880`, genvm `abb71bf`;
genlayer-test 0.29.2 and 0.30.2 from PyPI; genlayer-py 0.19.2.
