# Which Python works inside GenVM

**In plain English:** GenLayer contracts are written in Python and usually tested on an ordinary
computer, but on the network they run on a different Python: CPython 3.13.1 compiled to
32-bit WebAssembly, with its own set of files. This study lists exactly what that Python has.
**250 of 290** standard library modules import inside GenVM. **27** that import on a normal
Linux Python do not, among them `sqlite3`, `ssl`, `mmap` and `resource`. A local test in Direct
Mode would not have caught **31** of the failing imports. Some modules import and then fail
when used: `zoneinfo` has no time zone data at all (even `ZoneInfo("UTC")` fails),
`numpy.random` cannot be imported, Pillow has no JPEG codec, and two Pillow calls (opening a
WebP image, saving a GIF) crash the interpreter so the whole contract call fails. Most of what
contracts actually use (decimal, json, math, statistics, numpy.linalg, compression, csv, xml)
gives bit-identical results to CPython.

Independently verified: `python3 verify.py` (standard library only) re-derives every number on
this page from the raw outputs and prints **38/38**.

## What was measured

| Layer | How | Result |
|---|---|---|
| (a) Static inventory | `scripts/inventory.py` reads the GenVM v0.3.0-rc7 runner bundle without running anything | 2,010 tar entries; 186 top-level entries under `py/std/`; 86 `PyInit_*` functions (the built-in C modules, including numpy's, Pillow's and `_genlayer_wasi`), the same in `cpython.wasm` and `cpython.det.wasm` and in both cpython runners; 18 of 46 watched C modules absent; no time zone data; numpy 2.2.0.dev0 and Pillow 11.3.0.dev0 bundled |
| (b) Import matrix | one view-only probe contract tries `import` for 319 names (CPython 3.13's 290 `sys.stdlib_module_names` plus 29 extras) in four places | CPython 275 / Direct Mode 275 / offline runner 250 / Studionet 250 standard library names import |
| (c) Behaviour | 25 behaviour probes (149 fields) | 94 of 127 compared values identical to CPython; 33 differ (listed in RESULTS.md) |

The four columns are: CPython 3.13.18 with numpy 2.2.0 and Pillow 11.3.0; genlayer-test 0.29.2
Direct Mode; **the runner's own `cpython.det.wasm` run offline under wasmtime** with the file tree
its `runner.json` files describe (the independent second method); and Studionet.

## Hypotheses (pre-registered)

| | Hypothesis | Verdict |
|---|---|---|
| H1 | At least 20 standard library modules import in CPython but fail in GenVM, including `sqlite3` and `ssl` | **Supported**: 27, both included |
| H2 | `ZoneInfo("Europe/Paris")` fails because no tz database is shipped | **Supported** (judged on the offline runner column, the pre-registered fallback, because `behaviour()` failed on Studionet): `ZoneInfoNotFoundError`, 0 tz files in the bundle |
| H3 | Every module that imports on Studionet also imports in the rc7 runner offline | **Supported**: 0 exceptions in 319 names, and the offline import output is byte-identical to Studionet's |

The static file inventory alone predicted Studionet for 207 of 319 names under the frozen rule
(it cannot see modules that CPython creates at run time, such as `os.path` and
`collections.abc`); an exploratory amended rule reached 314 of 319. Running the runner's
interpreter offline matched all 319.

## Controls

- NC1: `json` imports in all four columns, `genlayer` in Direct Mode and on Studionet. Pass.
- NC2: a made-up module name fails with `ModuleNotFoundError` in all four columns. Pass.
- NC3: Studionet `imports()` read twice: byte-identical. Offline runner: imports byte-identical
  across runs, behaviour identical apart from the 7 pre-declared clock and random fields. Pass.
- X1, X2: the runner's built-in module list equals the static `PyInit_*` set plus 4 core
  built-ins (90 names); `sys.version` starts with the static `3.13.1`. Pass (offline runner column).

## What did not work

`behaviour()` failed on Studionet in all three reads (two on the first contract, one on a second
contract with the two crashing Pillow steps removed) with only `execution failed` and no message.
The failing step inside GenVM was not identified within the request budget. The behaviour table
therefore comes from the runner's own interpreter offline, which is the same binary and the same
files but not GenVM's host. Clock, randomness and file-system values inside GenVM may differ from
it; the import matrix does not depend on this, because it was measured on Studionet directly.

## Studionet use

8 requests (pre-registered plan 6, cap 8): 1 faucet call, 2 transactions (two deploys, both
`MAJORITY_AGREE`), 5 view reads; 25 JSON-RPC calls in total including fee estimation and receipt
polling. Both deploy fees came from `client.estimate_transaction_fees()`.

| Step | Transaction / result |
|---|---|
| Deploy v1 | `0x48ea269ef335c203c8ad5b451e5298f4af40ab852b71e3b6e3a16e3affc9ebff` at `0xA2c681F64E4eF0A8c808c172E665b1682975247D` |
| Deploy v2 | `0xf130eddd7bdf2edf101eb9abfa9648c51d0d58c6dcc11ba34948cc9bad17993c` at `0x14F691026056796f570D8D5E80905a2C0651ac1A` |

## Deliverables

| File | What |
|---|---|
| `docs_patch/python-support.mdx`, `docs_patch/genlayer-docs-a171ba9.patch` | "Python inside GenVM" page for genlayer-docs `a171ba9` (adds `features/python-support.mdx` and its `_meta.json` entry); built from the data by `scripts/build_docs_page.py` |
| `genvm-python-support.json` | Machine-readable list for genvm-lint and gltest: per module, GenVM status, CPython status, error; the two calls that crash the interpreter; behaviours that fail at use |
| `gltest-proposal.md` | Draft issue: Direct Mode warns when a contract imports a module GenVM lacks (not opened) |
| `RESULTS.md` | Full tables, failure classes, behaviour differences, deviations |

## How it was run

1. Pre-registration first: `PREREGISTRATION.md`, `prereg.json`, the probe contract and all run
   scripts were committed and pushed (commit `3e42e95`) before any measurement. Their hashes are
   in `PREREGISTRATION.sha256`.
2. `scripts/inventory.py` (static inventory and static prediction), `scripts/run_local.py`
   (CPython and Direct Mode), `scripts/run_wasi.py` (offline runner), `scripts/run_studionet.py`.
3. After Studionet `behaviour()` failed: `scripts/diagnose_wasi.py` (finds the steps that stop the
   interpreter offline), `scripts/build_probe_v2.py`, `scripts/run_v2.py`,
   `scripts/run_studionet_v2.py`. All deviations are listed in `data/deviations.json` and in
   RESULTS.md section 7.
4. `scripts/redact_host.py` removes two host-only fields (environment variable names, checkout
   path) from the CPython and Direct Mode outputs; neither is ever compared.
5. `scripts/analyse.py` builds `data/matrix.json`, `data/behaviour.json`, `data/results.json` and
   `genvm-python-support.json`; `scripts/build_docs_page.py` builds the page and the patch.

## Reproduce

```bash
# inputs: GenVM v0.3.0-rc7 genvm-runners-all.tar.xz (sha256 e218a185...)
python3.13 -I scripts/build_probe.py && python3 -I scripts/build_probe_v2.py
python3 -I scripts/inventory.py genvm-runners-all.tar.xz contracts/py_support_probe.py data/inventory.json
python3 -I scripts/run_local.py cpython <py3.13 venv with numpy==2.2.0 pillow==11.3.0>/bin/python data/cpython
PSUP_DIRECT_HOME=<home with .cache/gltest-direct/genvm-universal-v0.3.0-rc7.tar.xz = the runners bundle> \
  python3 -I scripts/run_local.py direct <py3.13 venv with genlayer-test==0.29.2>/bin/python data/direct
<venv with wasmtime==51.0.0>/bin/python -I scripts/run_wasi.py genvm-runners-all.tar.xz <scratch> data/wasi
<venv with genlayer-py==0.19.2>/bin/python scripts/run_studionet.py data/studionet   # key role genvm-python-support
python3 -I scripts/analyse.py && python3 -I scripts/build_docs_page.py
python3 verify.py
```
