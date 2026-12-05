# Draft issue for genlayer-testing-suite (not opened)

**Title:** Direct Mode: warn when a contract imports a module that GenVM's Python does not have

**Problem.** Direct Mode runs the contract in the test machine's CPython. GenVM runs it in its own
CPython 3.13.1 build for `wasm32-wasi`, which lacks some modules. A test can pass and the deploy
then fail at import. Measured on 5 December 2026 for runner `py-genlayer:1jb45aa8…`: 31 module
names imported in a genlayer-test 0.29.2 Direct Mode test and failed on Studionet. 27 of them are
standard library (`sqlite3`, `ssl`, `mmap`, `fcntl`, `resource`, `pwd`, `grp`, `termios`, `pty`,
`tty`, `curses`, `readline`, `syslog` and their C modules); 4 are third-party packages that arrive
with the dependencies of genlayer-test (`requests`, `pydantic`, `typing_extensions`, `eth_abi`).
The reverse also happens: `numpy` and `PIL` are bundled in GenVM but are usually absent from a
test environment.

**Proposal.**

1. Ship a per-runner list of importable module names (the study publishes one,
   `genvm-python-support.json`, built from the runner's own interpreter and checked against
   Studionet byte for byte).
2. In `deploy_contract()`, after loading the contract module, compare the modules the contract
   pulled into `sys.modules` (the set added during the load, plus names imported later inside
   methods, through an import hook installed for the test) with that list for the contract's
   runner hash, and emit one `UserWarning` per missing name, for example:
   `GenVMImportWarning: 'sqlite3' imports here but not in GenVM (py-genlayer:1jb45aa8…): No module named '_sqlite3'`.
3. Optionally, a strict mode (`GLTEST_STRICT_IMPORTS=1`) that raises instead of warning.

**Why a list and not a check against the runner tree.** A static check of the runner's files
misses modules that CPython creates at run time (`os.path`, `collections.abc`) and modules that
are present but fail at import (`numpy.random` lacks `_philox`; `numpy.testing` raises
`AttributeError`). In the study, a static rule matched Studionet for 207 of 319 names; running
the runner's own interpreter matched all 319.

**Also worth a warning.** Two Pillow calls stop GenVM's interpreter outright (decoding WebP,
encoding GIF: `wasm trap: indirect call type mismatch`), so they cannot be caught in the contract.
Direct Mode cannot reproduce a trap, but it could warn when a contract calls `Image.open` or
`Image.save(..., "GIF")`.
