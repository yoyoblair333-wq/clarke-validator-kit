# Results: which Python works inside GenVM

Item 58. Measured 5 December 2026. Runner `py-genlayer:1jb45aa8…` (CPython runner `cpython:1bk9g3zg…`, CPython 3.13.1, wasm32-wasi), GenVM v0.3.0-rc7 runner bundle sha256 `e218a185…`. Every number here is re-derived by `verify.py` (38/38).

## 1. Static inventory (layer a)

| Item | Value |
|---|---|
| Tar entries, `cpython:1bk9g3zg…` (and `0csbyhki…`) | 2010 (same listing in both runners) |
| Top-level entries under `py/std/` | 186 (185 module or package names plus `site-packages`) |
| `py/libs/` | `PIL`, `numpy` |
| `PyInit_*` functions in the wasm `name` section | 86, identical in `cpython.wasm` and `cpython.det.wasm` and in both runners |
| Watched C modules absent (18 of 46) | `_curses`, `_dbm`, `_gdbm`, `_hashlib`, `_multiprocessing`, `_posixsubprocess`, `_sqlite3`, `_ssl`, `_tkinter`, `_uuid`, `fcntl`, `grp`, `mmap`, `pwd`, `readline`, `resource`, `syslog`, `termios` |
| Time zone data files | 0 |
| Versions | CPython 3.13.1, numpy 2.2.0.dev0, Pillow 11.3.0.dev0 |

The backlog pre-check said 187 top-level names and 85 `PyInit_*` symbols differing only in `_genlayer_wasi`. Read from the wasm `name` section, both files have the same 86 functions, `_genlayer_wasi` included; the `py/std/` count is 186 entries including `site-packages`.

## 2. Import matrix (layer b)

| Column | Standard library names that import (of 290) | All names (of 319) |
|---|---|---|
| CPython 3.13.18 + numpy 2.2.0 + Pillow 11.3.0 | 275 | 296 |
| Direct Mode (genlayer-test 0.29.2) | 275 | 280 |
| Runner's interpreter offline (wasmtime) | 250 | 271 |
| Studionet | 250 | 271 |

Full matrix: `data/matrix.json` (one row per name: the four raw values, the Studionet failure class, the static prediction).

### H1: the 27 standard library names that import in CPython and fail on Studionet

| Name | Studionet error | Class |
|---|---|---|
| `_apple_support` | `ModuleNotFoundError: No module named '_apple_support'` | not shipped |
| `_curses` | `ModuleNotFoundError: No module named '_curses'` | not shipped |
| `_curses_panel` | `ModuleNotFoundError: No module named '_curses_panel'` | not shipped |
| `_hashlib` | `ModuleNotFoundError: No module named '_hashlib'` | not shipped |
| `_interpchannels` | `ModuleNotFoundError: No module named '_interpchannels'` | not shipped |
| `_interpqueues` | `ModuleNotFoundError: No module named '_interpqueues'` | not shipped |
| `_interpreters` | `ModuleNotFoundError: No module named '_interpreters'` | not shipped |
| `_ios_support` | `ImportError: ObjC runtime library couldn't be loaded` | other: ImportError |
| `_multiprocessing` | `ModuleNotFoundError: No module named '_multiprocessing'` | not shipped |
| `_posixshmem` | `ModuleNotFoundError: No module named '_posixshmem'` | not shipped |
| `_posixsubprocess` | `ModuleNotFoundError: No module named '_posixsubprocess'` | not shipped |
| `_sqlite3` | `ModuleNotFoundError: No module named '_sqlite3'` | not shipped |
| `_ssl` | `ModuleNotFoundError: No module named '_ssl'` | not shipped |
| `_uuid` | `ModuleNotFoundError: No module named '_uuid'` | not shipped |
| `curses` | `ModuleNotFoundError: No module named '_curses'` | missing dependency _curses |
| `fcntl` | `ModuleNotFoundError: No module named 'fcntl'` | not shipped |
| `grp` | `ModuleNotFoundError: No module named 'grp'` | not shipped |
| `mmap` | `ModuleNotFoundError: No module named 'mmap'` | not shipped |
| `pty` | `ModuleNotFoundError: No module named 'termios'` | missing dependency termios |
| `pwd` | `ModuleNotFoundError: No module named 'pwd'` | not shipped |
| `readline` | `ModuleNotFoundError: No module named 'readline'` | not shipped |
| `resource` | `ModuleNotFoundError: No module named 'resource'` | not shipped |
| `sqlite3` | `ModuleNotFoundError: No module named '_sqlite3'` | missing dependency _sqlite3 |
| `ssl` | `ModuleNotFoundError: No module named '_ssl'` | missing dependency _ssl |
| `syslog` | `ModuleNotFoundError: No module named 'syslog'` | not shipped |
| `termios` | `ModuleNotFoundError: No module named 'termios'` | not shipped |
| `tty` | `ModuleNotFoundError: No module named 'termios'` | missing dependency termios |

21 are not shipped, 5 fail because a C module they need is missing (`curses`, `pty`, `tty`, `sqlite3`, `ssl`), 1 fails with another error (`_ios_support`: `ImportError`). The other 13 standard library names that fail on Studionet also fail in the CPython build used for comparison: `_dbm`, `_gdbm`, `_overlapped`, `_scproxy`, `_tkinter`, `_winapi`, `_wmi`, `msvcrt`, `nt`, `tkinter`, `turtle`, `winreg`, `winsound`.

### Extras (29 names)

| Name | CPython | Direct Mode | Offline runner | Studionet |
|---|---|---|---|---|
| `numpy` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.linalg` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.fft` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.random` | ok | `ModuleNotFoundError: No module named 'numpy'` | `ModuleNotFoundError: No module named '_philox'` | `ModuleNotFoundError: No module named '_philox'` |
| `numpy.polynomial` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.ma` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.lib` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.strings` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `numpy.testing` | ok | `ModuleNotFoundError: No module named 'numpy'` | `AttributeError: module 'numpy.linalg._umath_linalg' has no attribute '` | `AttributeError: module 'numpy.linalg._umath_linalg' has no attribute '` |
| `numpy.typing` | ok | `ModuleNotFoundError: No module named 'numpy'` | ok | ok |
| `PIL` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.Image` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.ImageDraw` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.ImageFont` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.ImageFilter` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.ImageOps` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.PngImagePlugin` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.JpegImagePlugin` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.WebPImagePlugin` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.GifImagePlugin` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `PIL.features` | ok | `ModuleNotFoundError: No module named 'PIL'` | ok | ok |
| `genlayer` | `ModuleNotFoundError: No module named 'genlayer'` | ok | ok | ok |
| `cloudpickle` | `ModuleNotFoundError: No module named 'cloudpickle'` | `ModuleNotFoundError: No module named 'cloudpickle'` | ok | ok |
| `tzdata` | `ModuleNotFoundError: No module named 'tzdata'` | `ModuleNotFoundError: No module named 'tzdata'` | `ModuleNotFoundError: No module named 'tzdata'` | `ModuleNotFoundError: No module named 'tzdata'` |
| `requests` | `ModuleNotFoundError: No module named 'requests'` | ok | `ModuleNotFoundError: No module named 'requests'` | `ModuleNotFoundError: No module named 'requests'` |
| `pydantic` | `ModuleNotFoundError: No module named 'pydantic'` | ok | `ModuleNotFoundError: No module named 'pydantic'` | `ModuleNotFoundError: No module named 'pydantic'` |
| `typing_extensions` | `ModuleNotFoundError: No module named 'typing_extensions'` | ok | `ModuleNotFoundError: No module named 'typing_extensions'` | `ModuleNotFoundError: No module named 'typing_extensions'` |
| `eth_abi` | `ModuleNotFoundError: No module named 'eth_abi'` | ok | `ModuleNotFoundError: No module named 'eth_abi'` | `ModuleNotFoundError: No module named 'eth_abi'` |
| `zz_genvm_no_such_module_58` | `ModuleNotFoundError: No module named 'zz_genvm_no_such_module_58'` | `ModuleNotFoundError: No module named 'zz_genvm_no_such_module_58'` | `ModuleNotFoundError: No module named 'zz_genvm_no_such_module_58'` | `ModuleNotFoundError: No module named 'zz_genvm_no_such_module_58'` |

### Direct Mode against Studionet

- Import in a Direct Mode test and fail on Studionet: **31** (27 standard library, plus `requests`, `pydantic`, `typing_extensions`, `eth_abi`).
- Import on Studionet and fail in Direct Mode: 22 (`idlelib`, `turtledemo`, `numpy`, `numpy.linalg`, `numpy.fft`, `numpy.polynomial`, `numpy.ma`, `numpy.lib`, `numpy.strings`, `numpy.typing`, `PIL`, `PIL.Image`, `PIL.ImageDraw`, `PIL.ImageFont`, `PIL.ImageFilter`, `PIL.ImageOps`, `PIL.PngImagePlugin`, `PIL.JpegImagePlugin`, `PIL.WebPImagePlugin`, `PIL.GifImagePlugin`, `PIL.features`, `cloudpickle`).

### H3 and the static prediction

- Names that import on Studionet but not offline: 0. Reverse: 0. The offline output file is byte-identical to the Studionet read.
- Before the D4 harness fix, the offline run had 1 exception (`cloudpickle`), caused by the harness, not the runner.
- Frozen static rule: agrees with Studionet for **207 of 319** names (111 predicted not importable but import, 1 the reverse). Most misses come from `os.path` and `collections.abc`, which CPython 3.13 creates at run time, so every module that imports `os` was predicted to fail.
- Exploratory amended rule (D5): **314 of 319**. Remaining misses: `doctest`, `pdb`, `rlcompleter` (need `__main__` at run time) and `_ios_support`, `numpy.testing` (present but fail at import).

## 3. Behaviour (layer c)

Source: the v2 probe in every offline column (D3). Studionet `behaviour()` failed (section 5). 26 probes, 149 fields: 127 compared, 7 volatile, 13 environment, 2 not run (the two steps that crash, D3).

**94 of 127** compared values are identical between the runner's interpreter and CPython; **33** differ:

| Field | Runner's interpreter | CPython |
|---|---|---|
| B05_hashlib.algorithms_available | `['blake2b', 'blake2s', 'md5', 'sha1', 'sha224', 'sha256', 'sha384', 'sha3_224', 'sha3_2...` | `['blake2b', 'blake2s', 'md5', 'md5-sha1', 'ripemd160', 'sha1', 'sha224', 'sha256', 'sha...` |
| B05_hashlib.new_ripemd160 | `!ValueError: unsupported hash type ripemd160` | `8eb208f7e05d987a9b044a8e98c6b087f15a0bfc` |
| B05_hashlib.pbkdf2 | `!AttributeError: module 'hashlib' has no attribute 'pbkdf2_hmac'` | `0a38253555ce37f5c72a6b703f996814ebf241f203af146e93dcdeb031c5567e` |
| B05_hashlib.scrypt | `!AttributeError: module 'hashlib' has no attribute 'scrypt'` | `086be1ce38ba574b6133f2c1cfafecb7f2406cc739054fb368b2cb0f556daf00279f0990c0bee16fdc6f2f0...` |
| B06_zoneinfo.available_count | `0` | `599` |
| B06_zoneinfo.paris_offset | `!ZoneInfoNotFoundError: 'No time zone found with key Europe/Paris'` | `2:00:00` |
| B06_zoneinfo.tzpath | `[]` | `['/usr/share/zoneinfo', '/usr/lib/zoneinfo', '/usr/share/lib/zoneinfo', '/etc/zoneinfo']` |
| B06_zoneinfo.utc_key | `!ZoneInfoNotFoundError: 'No time zone found with key UTC'` | `UTC` |
| B07_datetime.astimezone_naive | `datetime.timedelta(0)` | `datetime.timedelta(days=-1, seconds=57600)` |
| B08_locale.setlocale_de | `de_DE.UTF-8` | `!Error: unsupported locale setting` |
| B10_struct.calcsize_P | `4` | `8` |
| B10_struct.calcsize_l | `4` | `8` |
| B10_struct.calcsize_native_n | `4` | `8` |
| B11_zlib.zlib_version | `1.3.1` | `1.3` |
| B15_xml.expat_version | `expat_2.6.4` | `expat_2.9.0` |
| B16_numpy.rng42 | `!ModuleNotFoundError: No module named '_philox'` | `[0.7739560485559633, 0.4388784397520523, 0.8585979199113825]` |
| B16_numpy.version | `2.2.0.dev0` | `2.2.0` |
| B17_pil.codecs | `{'jpg': False, 'jpg_2000': True, 'zlib': True, 'libtiff': False}` | `{'jpg': True, 'jpg_2000': True, 'zlib': True, 'libtiff': True}` |
| B17_pil.jpeg_roundtrip | `!OSError: encoder jpeg not available` | `['JPEG', [4, 4]]` |
| B17_pil.modules | `{'pil': True, 'tkinter': False, 'freetype2': False, 'littlecms2': False, 'webp': True, ...` | `{'pil': True, 'tkinter': False, 'freetype2': True, 'littlecms2': True, 'webp': True, 'a...` |
| B17_pil.version | `11.3.0.dev0` | `11.3.0` |
| B18_sqlite3.import | `!ModuleNotFoundError: No module named '_sqlite3'` | `sqlite3` |
| B18_sqlite3.memory_db | `!ModuleNotFoundError: No module named '_sqlite3'` | `3.53.1` |
| B19_ssl.import | `!ModuleNotFoundError: No module named '_ssl'` | `ssl` |
| B19_ssl.openssl_version | `!ModuleNotFoundError: No module named '_ssl'` | `OpenSSL 3.5.9 29 Sep 2026` |
| B20_uuid.c_backend | `False` | `True` |
| B22_asyncio_threads.gather | `!OSError: [Errno 58] Not supported` | `[2, 4]` |
| B22_asyncio_threads.run | `!OSError: [Errno 58] Not supported` | `42` |
| B22_asyncio_threads.thread_start | `!RuntimeError: can't start new thread` | `started` |
| B23_sys.maxsize | `2147483647` | `9223372036854775807` |
| B23_sys.platform | `wasi` | `linux` |
| B25_filesystem.temporary_file | `!FileNotFoundError: [Errno 44] No usable temporary directory found in ['/tmp', '/var/tm...` | `ok` |
| B25_filesystem.write_tmp | `!FileNotFoundError: [Errno 44] No such file or directory: '/tmp/genvm58_probe.txt'` | `written and removed` |

Grouped: missing functionality 22 (hashlib 4, zoneinfo 4, sqlite3 2, ssl 2, asyncio and threads 3, Pillow 3, numpy random 1, uuid C backend 1, temporary files and writes 2); 32-bit or platform values 7 (`sys.maxsize`, `sys.platform`, `struct` `P`/`l`/`n`, naive `astimezone()` gives UTC, `setlocale` accepts any locale name); library version strings 4 (zlib 1.3.1 vs 1.3, expat 2.6.4 vs 2.9.0, the numpy and Pillow dev builds).

Identical, bit for bit: `decimal`, `fractions`, `json` float formatting, `re`, `statistics`, every `math` result tested (hex of `sqrt`, `exp`, `sin`, `log`, `lgamma`, `1.1**100`), `numpy.linalg` (`solve`, `inv`, `det`, `eigvalsh`, `svd`), `numpy.fft`, the compressed bytes of `zlib`, `lzma` and `bz2`, `csv`, `xml.etree`, `xml.dom.minidom`, seeded `random.Random`, `uuid3`, `uuid5`, PNG decode and encode, GIF decode, WebP encode.

Direct Mode differs from CPython in 18 compared fields: the numpy and Pillow fields (neither is installed with genlayer-test) and `sys.getrecursionlimit()` (100000 in Direct Mode, 1000 in CPython and in the runner).

### H2

`ZoneInfo("Europe/Paris")` → `ZoneInfoNotFoundError: 'No time zone found with key Europe/Paris'`; `ZoneInfo("UTC")` → `ZoneInfoNotFoundError: 'No time zone found with key UTC'`; `available_timezones()` → 0 names; tz data files in the bundle: 0. **Supported** (offline runner column, the pre-registered fallback).

## 4. Two calls that crash the interpreter

The first offline `behaviour()` run stopped in both repeats with `wasm trap: indirect call type mismatch`. `scripts/diagnose_wasi.py` (D2) located it:

| Call (fresh instance each) | Result |
|---|---|
| gif_decode | ok: `['GIF', 'P', [4, 4]]` |
| gif_encode | trap: `wasm trap: indirect call type mismatch` |
| png_encode_control | ok: `77` |
| webp_decode | trap: `wasm trap: indirect call type mismatch` |
| webp_encode | ok: `54` |

A trap ends the WebAssembly instance, so `try`/`except` in the contract cannot catch it and the whole call fails. Decoding a WebP image and encoding a GIF are the two triggers found; JPEG has no codec at all (a catchable `OSError`).

## 5. Controls and cross-checks

| Control | Result |
|---|---|
| NC1 `json` everywhere, `genlayer` in Direct Mode and on Studionet | pass |
| NC2 made-up name fails with `ModuleNotFoundError` in all four columns | pass |
| NC3 Studionet `imports()` read twice | byte-identical |
| NC3 Studionet `behaviour()` read twice | not run: both reads failed (`execution failed`); a third read on the v2 contract failed the same way |
| NC3 offline runner | imports byte-identical; behaviour identical apart from the 7 volatile fields |
| X1 built-in modules at run time vs static `PyInit_*` + 4 core | equal (90 names; offline runner column, D7) |
| X2 `sys.version` vs static string | `3.13.1 (main, Jan_24_2024, 00:42:42) [Cl…` starts with `3.13.1` (offline runner column, D7) |

## 6. Studionet requests

**8 requests** (plan 6, cap 8): 1 faucet call, **2 transactions**, 5 view reads; **25 JSON-RPC** calls in total: eth_estimateGas 2, eth_getTransactionByHash 5, eth_getTransactionCount 2, eth_getTransactionReceipt 2, eth_sendRawTransaction 2, gen_call 5, sim_fundAccount 1, sim_getConsensusContract 4, sim_getFeeConfig 2.

| Step | Time (UTC) | Outcome |
|---|---|---|
| Q1_fund | 2026-12-05T19:06:44Z | ok |
| Q2_deploy | 2026-12-05T19:06:44Z | tx `0x48ea269ef335c203c8ad5b451e5298f4af40ab852b71e3b6e3a16e3affc9ebff`, MAJORITY_AGREE, SUCCESS |
| Q3_imports | 2026-12-05T19:06:54Z | value sha256 `189a4e7bb8f82d5316a892d5ebf22f175a3e46d9e500f0c23890836941be0b99` |
| Q4_behaviour | 2026-12-05T19:06:55Z | GenLayerError: gen_call failed (code=-32000): execution failed |
| Q5_imports_repeat | 2026-12-05T19:06:56Z | value sha256 `189a4e7bb8f82d5316a892d5ebf22f175a3e46d9e500f0c23890836941be0b99` |
| Q6_behaviour_repeat | 2026-12-05T19:06:57Z | GenLayerError: gen_call failed (code=-32000): execution failed |
| Q7_deploy_v2 | 2026-12-05T19:12:53Z | tx `0xf130eddd7bdf2edf101eb9abfa9648c51d0d58c6dcc11ba34948cc9bad17993c`, MAJORITY_AGREE, SUCCESS |
| Q8_behaviour_v2 | 2026-12-05T19:12:59Z | GenLayerError: gen_call failed (code=-32000): execution failed |

## 7. Deviations from the pre-registration

- **D1.** Q6 (behaviour repeat) was sent although Q4 had failed. Section 6 said Q6 is not sent in that case; run_studionet.py did not implement that branch. *Effect:* 1 request spent on a read that failed the same way as Q4 (identical error text). Within the cap of 8.
- **D2.** Not pre-registered diagnostic: the offline WASI behaviour() run stopped with a wasm trap in both runs, so scripts/diagnose_wasi.py announced each step before running it, skipped the failing step, and repeated until a run finished; then split the two failing Pillow round trips into encode and decode in fresh instances, with a PNG encode as a control. *Effect:* Found the two steps that stop the interpreter: decoding WebP and encoding GIF (wasm trap: indirect call type mismatch). GIF decode, WebP encode and PNG encode do not trap.
- **D3.** A v2 contract (scripts/build_probe_v2.py: only B17 changed, the two trapping round trips replaced by the two halves that do not trap) was deployed (Q7) and behaviour() read once (Q8), bringing studionet to 8 requests (planned 6, cap 8) and 2 transactions (planned 1). The offline columns (CPython, Direct, WASI) were run with v2 as well; the behaviour table uses v2 in every column. *Effect:* Q8 failed with the same bare 'execution failed' as Q4 and Q6, so the studionet failure is not only the two Pillow steps. No studionet behaviour values exist; the behaviour table and H2 use the WASI column, as section 6 allowed. v2 imports() output equals v1 in all three offline columns.
- **D4.** Harness bug: run_wasi.py and inventory.py put the whole py-lib-cloudpickle tar under /py/libs, but its runner.json maps only src/ there (MapFile file 'src/'). The pre-registration table repeated the same misreading. Fixed in both scripts (exact edits in data/script_deviations.json) and the WASI runs repeated. *Effect:* Before the fix, cloudpickle failed offline and H3 had 1 exception; after it, 0, and the offline import matrix is byte-identical to studionet's. The pre-fix outputs are kept in data/wasi_before_D4/ and data/v2/wasi_before_D4/.
- **D5.** Exploratory, not the frozen rule: an amended static prediction that resolves the two module names CPython 3.13 creates at run time (os.path, collections.abc) and counts the frozen importlib aliases as built-ins. Written after seeing the frozen rule's misses. *Effect:* Agreement with studionet 314/319 (frozen rule 207/319). Reported separately and not used for any hypothesis.
- **D6.** inventory.py looked for the CPython version string in cpython.det.wasm with a pattern that did not match; a second pattern (NUL-delimited '3.13.N') was added. *Effect:* Static version 3.13.1 found, used for X2.
- **D7.** X1 and X2 were to use the studionet M00 record, which does not exist because behaviour() failed on studionet. They are reported from the WASI column instead. *Effect:* X1 and X2 cross-check the static inventory against the runner's interpreter, not against GenVM.
- **D8.** Wording only: the verb in the PREREGISTRATION.md table row that says how the probe contract file is made was changed after the pre-registration commit (to 'built by'). *Effect:* None on any rule or number. The exact edit is in data/script_deviations.json, and verify.py reverses it before checking the pre-registered hash.

## 8. Limitations

- The behaviour values come from the runner's interpreter under wasmtime's WASI, not under GenVM's host. Clocks, randomness, file access and the event loop are host functions, so their GenVM values may differ; the sandbox study in this kit (`research/adversarial/genvm-sandbox`) recorded on Studionet that threads, sockets and `/tmp` writes are refused, which matches what was seen offline.
- Which step makes `behaviour()` fail on Studionet is not known. It is not only the two Pillow calls (the v2 contract without them failed too). Finding it needs a redeploy and one read per probe, about 27 more requests.
- One runner (`1jb45aa8…`, the one Studionet accepts). The head runner `1zr6nqk5…` uses `cpython:0csbyhki…`, whose static inventory is identical, but its imports were not run.
- The CPython reference is 3.13.18, the runner is 3.13.1. Error messages and library versions can differ between patch releases.
- The docs patch was not built with the docs site's own build.
