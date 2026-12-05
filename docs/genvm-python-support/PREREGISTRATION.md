# Pre-registration: which Python works inside GenVM

Backlog item 58. Written and committed on 5 December 2026, before any measurement listed in
section 6. The SHA-256 of this file and of every frozen input is in `PREREGISTRATION.sha256`.
`prereg.json` holds the same rules in machine-readable form.

## 1. Question

Contracts are written in Python and usually tested in CPython (genlayer-test Direct Mode). They
then run in GenVM's own CPython build, compiled to WebAssembly, with its own file tree. Which
standard library modules import there, which do not, and where do the ones that import behave
differently from CPython? The answer is to be written down as a docs page, a machine-readable
list, and a short proposal for Direct Mode.

## 2. What is pinned

| Item | Pin |
|---|---|
| GenVM runners bundle `genvm-runners-all.tar.xz` (v0.3.0-rc7) | sha256 `e218a1854214681560351051f76fe2b878545cf3409455ef372d57014a88ca67` |
| GenVM executor bundle `executor.tar.xz` (v0.3.0-rc7), read for `data/latest.json` only | sha256 `2ed7d6b0c71ef7295a488bab7a2da50fc758fc81349a1ac8da7a77070b31c75a` |
| Runner named in the probe header (the one studionet accepts) | `py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6` → `py-lib-genlayer-std:11rhn002…`, `py-lib-cloudpickle:1dlk6mnf…`, `cpython:1bk9g3zg…` |
| Head runner (inventory only) | `py-genlayer:1zr6nqk5…` → `py-lib-genlayer-std:10pqy9vk…`, `cpython:0csbyhki…` |
| CPython reference | CPython 3.13.18 (Linux x86-64) in a venv with numpy 2.2.0 and Pillow 11.3.0, the closest releases to the bundled `numpy 2.2.0.dev0` and `Pillow 11.3.0.dev0` dev builds |
| Direct Mode | genlayer-test 0.29.2 from PyPI (the release that loads the `1jb45aa8` runner layout), CPython 3.13.18, runner resolved from the same rc7 bundle, no numpy or Pillow installed |
| Offline WASI host | wasmtime-py 51.0.0 |
| Studionet client | genlayer-py 0.19.2 |
| Docs the patch targets | genlayer-docs `main` @ `a171ba9e26f3210f72cc38c4e4e29db06c4fd519` |
| Probe contract | `contracts/py_support_probe.py`, built by `scripts/build_probe.py` from `scripts/probe_template.py` |

## 3. The probe

One contract, `contracts/py_support_probe.py`, with three view methods and no write method:

- `imports()` runs `importlib.import_module(name)` for each of the 319 names in `NAMES`, in order,
  in one process, and returns `{name: "ok" | "<ExceptionType>: <message>"}` (message cut at 200
  characters). Any `BaseException` counts as a failure.
- `imports_range(lo, hi)` does the same for `NAMES[lo:hi]`. It is a fallback only (section 6).
- `behaviour()` runs the 25 behaviour probes B01–B25 and an environment record M00. Each probe
  writes named fields. A field is the value as a string (`repr` unless already a string), or
  `"!<ExceptionType>: <message>"` if that step raised.

Everything between the `# --- probe core begin ---` and `# --- probe core end ---` markers is
plain Python with no GenLayer dependency. The same text, unchanged, is what runs in all four
environments (section 4).

`NAMES` = the 290 names in CPython 3.13's `sys.stdlib_module_names` (sorted), then 29 extras:
10 numpy names (`numpy`, `.linalg`, `.fft`, `.random`, `.polynomial`, `.ma`, `.lib`, `.strings`,
`.testing`, `.typing`), 11 Pillow names (`PIL`, `.Image`, `.ImageDraw`, `.ImageFont`,
`.ImageFilter`, `.ImageOps`, `.PngImagePlugin`, `.JpegImagePlugin`, `.WebPImagePlugin`,
`.GifImagePlugin`, `.features`), the runner's own `genlayer` and `cloudpickle`, five third-party
names builders reach for (`tzdata`, `requests`, `pydantic`, `typing_extensions`, `eth_abi`), and
the made-up name `zz_genvm_no_such_module_58`.

The 25 behaviour probes: B01 `decimal`, B02 `fractions`, B03 `json` float formatting, B04 `re`,
B05 `hashlib` (including `algorithms_available`), B06 `zoneinfo` (`ZoneInfo("Europe/Paris")`),
B07 `datetime` (`now(tz)`, parsing, formatting), B08 `locale`, B09 `statistics`, B10 `struct`,
B11 `zlib`, B12 `lzma`, B13 `bz2`, B14 `csv`, B15 `xml.etree` and `xml.dom.minidom`, B16 `numpy`
(including `numpy.linalg`), B17 Pillow (PNG decode, encode/decode round trips), B18 `sqlite3`,
B19 `ssl`, B20 `uuid`, B21 `random`/`os.urandom`/`time`, B22 `asyncio` and threads, B23 `sys`
limits and `hash`, B24 `math` and float formatting, B25 file system and temporary files.

### Field classes (frozen)

- **Volatile** (may change between two runs in the same environment): every field whose name ends
  in `_value`: B07 `now_utc_value`, B20 `uuid4_value`, B21 `unseeded_random_value`,
  `urandom_value`, `time_value`, B23 `hash_str_value`, `set_order_value`. They are recorded and
  reported, but left out of the repeat control and of the "differs from CPython" count.
- **Environment** (describe the host, so differ by construction): all of M00; B25 `cwd`,
  `listdir_root`, `std_exists`, `environ_keys`; B08 `setlocale_default`, `getlocale`,
  `preferred_encoding`. Reported, not counted as behaviour differences.
- **Compared**: every other field.

## 4. Environments (columns)

| Column | What runs | How |
|---|---|---|
| **CPython** | probe core in CPython 3.13.18 + numpy 2.2.0 + Pillow 11.3.0 | `scripts/run_local.py cpython`, fresh process per method, `-I -B`, empty working directory |
| **Direct** | the contract, through genlayer-test 0.29.2 Direct Mode | `scripts/run_local.py direct`: `VMContext()`, `deploy_contract()`, `c.imports()` / `c.behaviour()`, fresh process per method |
| **WASI** (offline second method) | probe core in the runner's own `cpython.det.wasm` (from `cpython:1bk9g3zg…`) linked to `softfloat:08g85lmb…`, with the `/py` tree and environment variables its `runner.json` files describe | `scripts/run_wasi.py` under wasmtime 51.0.0. The five `genlayer_sdk` host imports are stubs that trap. This is the same interpreter binary and file tree, but not GenVM's host. |
| **Studionet** | the deployed contract, in GenVM | `scripts/run_studionet.py`, view reads |

Each method runs twice in each environment, each run in a fresh process or VM.

## 5. Static inventory and static prediction (layer a)

`scripts/inventory.py` reads the bundle without executing anything and records, for both cpython
runners: tar entries; top-level names under `py/std/` and `py/libs/`; the `PyInit_*` functions in
`cpython.wasm` and `cpython.det.wasm`, read from the wasm `name` section by a parser in the
script; presence of a fixed watch list of C modules; time zone data files; numpy and Pillow
versions; and the `runner.json` dependency chains.

**Static prediction rule** (frozen, for the `1jb45aa8` search path `/py/std`, then `/py/libs`):
a name is predicted importable if it is a built-in (`PyInit_<name>` in `cpython.det.wasm`, or one
of `sys`, `builtins`, `marshal`, `_warnings`); or if a source file exists for it and for every
package above it, and every module-level `import` / `from … import` statement that is not nested
in `try`, `if`, `def`, `class` or `with` is, recursively, predicted importable. Cycles count as
importable. Everything else is predicted not importable. The rule is not tuned after the runs:
any bug fix to `inventory.py` is recorded as a deviation with its effect on the counts.

## 6. Studionet plan and budget

| # | Request | Purpose |
|---|---|---|
| Q1 | `fund_account(prober)` | faucet, so the deploy fee can be paid |
| Q2 | deploy `contracts/py_support_probe.py` (fees from `client.estimate_transaction_fees()`) | the one transaction |
| Q3 | read `imports()` | import matrix |
| Q4 | read `behaviour()` | behaviour table and M00 |
| Q5 | read `imports()` again | repeat control |
| Q6 | read `behaviour()` again | repeat control |

Planned: 6 requests, 1 transaction. Hard cap: 8 requests. Receipt polling and fee estimation
calls are counted and reported separately. One `imports()` read replaces the backlog's batching:
the whole matrix is about 15 KB, and earlier kit studies returned 1 MiB from a studionet view.

Fallback (only if needed): if Q3 fails, Q5 becomes `imports_range(0, 160)` and the remaining
budget goes to `imports_range(160, 319)`; the imports repeat control is then reported as not run.
If Q4 fails, Q6 is not sent and the behaviour table is reported from the offline WASI column only,
marked as such. No other changes. The throw-away key uses the role `genvm-python-support` in
`~/.config/glkit/keys.json` and is never printed or committed.

## 7. Outcome definitions

- **Imports** in a column: the value is exactly `"ok"`.
- **Failure class** for a non-`ok` value, from the message:
  - `not shipped`: `No module named 'X'` where `X` is the name itself or its top-level package;
  - `missing dependency X`: `No module named 'X'` for any other `X`;
  - `other`: any other exception at import time.
- **Behaves like CPython**: a Compared field whose Studionet string equals the CPython string
  exactly. "Imports" and "behaves like CPython" are separate columns, as the backlog asks.

## 8. Hypotheses and judging rules

- **H1.** At least 20 of the 290 standard library names import in CPython but not on Studionet,
  and `sqlite3` and `ssl` are among them. *Supported* if both parts hold; *partly supported* if
  only the count holds; *not supported* otherwise.
- **H2.** `zoneinfo.ZoneInfo("Europe/Paris")` fails on Studionet because no time zone database is
  shipped. *Supported* if B06 `paris_offset` on Studionet is an error whose type is
  `ZoneInfoNotFoundError` **and** the inventory finds no time zone data files. *Refuted* if it
  returns an offset. Any other error: *not supported as stated*, with the actual error reported.
- **H3.** Every name that imports on Studionet also imports in the offline WASI column (the
  rc7 `1bk9g3zg…` runner). *Supported* if there are 0 exceptions among the 319 names. The reverse
  direction (imports offline, fails on Studionet) is reported too, as is the agreement of the
  static prediction with Studionet (secondary, not judged).

Secondary outcomes reported without a threshold: the number of names that import in Direct
Mode but fail on Studionet (the "find out on deploy" list); the number of Compared behaviour
fields that differ between Studionet and CPython, and between Studionet and WASI; whether the
volatile clock fields agree with the docs statement at `features/transaction-context.mdx:57`.

## 9. Controls

- **NC1.** `json` imports in all four columns; `genlayer` imports in Direct and on Studionet.
  (In the WASI column `genlayer` is recorded but not judged: there is no GenVM host, and its
  import may call one. In CPython it is not on the path.)
- **NC2.** `zz_genvm_no_such_module_58` fails with `ModuleNotFoundError` in all four columns.
- **NC3.** Repeat runs are identical: Studionet Q3 = Q5 and Q4 = Q6, and WASI run 1 = run 2,
  byte for byte after removing the Volatile fields. The raw byte comparison is reported as well.
- **X1** (inventory cross-check). The Studionet M00 `builtin_module_names` equals the static
  `PyInit_*` set of `cpython.det.wasm` plus the four core built-ins.
- **X2.** The Studionet M00 `version` starts with the version string found statically in
  `cpython.det.wasm`.

If NC1 or NC2 fails in a column, that column's import results are reported but not used for H1–H3.

## 10. Deliverables

`data/` raw outputs per column and the inventory; `data/matrix.json` (import matrix with failure
classes and static prediction); `data/behaviour.json`; `genvm-python-support.json`
(machine-readable list for genvm-lint and gltest); `docs_patch/` (a "Python inside GenVM" page for
genlayer-docs `a171ba9`, as a patch); `gltest-proposal.md` (issue draft: Direct Mode warns on
imports GenVM lacks; not opened); `README.md`, `RESULTS.md`, `verify.py` (stdlib only,
re-derives every number), `MANIFEST.sha256`.

## 11. Before this file

Done before this commit, and disclosed here: unpacking the bundle; listing the runner tars and
their `runner.json` files; one boot of `cpython.wasm` under wasmtime with
`print(sys.version, sys.path, sys.builtin_module_names)` to find the environment variables the
runner needs; one Direct Mode boot of a two-line contract returning `sys.version`; and one CPython
run of `behaviour()` to catch errors in the probe code (only probe-code exceptions were looked
for; that output was discarded). The backlog's own pre-check (5 December) had already counted
2,010 entries, 187 top-level `py/std` names and 85 `PyInit_*` symbols. No import matrix, no
static prediction and nothing on Studionet had been run.
