# Bug Report draft (not filed): unit tests cannot import `backend` when the checkout folder name is a Python identifier

**Repository:** genlayerlabs/genlayer-studio, tag `v0.123.6` (`41c7366`)
**Severity:** low (test infrastructure; product code is not affected)
**Class:** test bug (the suite depends on CI-only state that is not documented)

## Summary

`pytest tests/unit` (the command in `.github/workflows/unit-tests-pr.yml:64` and `CONTRIBUTING.md:65`) only works when the repository is checked out into a folder whose name is **not** a valid Python identifier, such as the default `genlayer-studio`. Cloned into `studio`, `src`, `gls` or any other identifier, 94 of 97 unit test modules fail at collection with `ModuleNotFoundError: No module named 'backend'`.

## Cause

The repository root contains an empty `__init__.py`, and so do `tests/` and `tests/unit/`. pytest's default `prepend` import mode walks up through folders with `__init__.py` and inserts the first folder above the package chain into `sys.path`. It stops early at a folder whose name is not an identifier (`_pytest/pathlib.py`, `resolve_package_path`). So:

- folder `genlayer-studio`: the walk stops at the repository root, the root goes on `sys.path`, `import backend` works;
- folder `studio`: the walk continues to the parent folder, the parent goes on `sys.path`, the tests are imported as `studio.tests.unit...`, and `import backend` fails.

## Reproduction

`bug_reports/BR1_repro.sh <studio checkout> <path to pytest>` clones the checkout locally under two names and runs one test file in each:

```
studio: E   ModuleNotFoundError: No module named 'backend'
studio: 1 warning, 1 error in 0.16s
genlayer-studio: 1 passed, 1 warning in 0.42s
```

Full-suite evidence from a checkout at `/tmp/w71/src`: 18 passed, 1 skipped, 94 collection errors (`data/unit/a1_checkout_named_src.log`). The same commit in a folder named `genlayer-studio`: 1,952 passed, 7 skipped, 0 failed (`data/unit/run1.xml`).

## Suggested fix (any one)

1. Delete the root `__init__.py` (check nothing imports the repository as a package first), or
2. add `pythonpath = ../..` to `tests/unit/pytest.ini` (pytest ≥ 7), or
3. run the unit suite as `python -m pytest tests/unit ...` in CI and in `CONTRIBUTING.md` (this puts the working folder on `sys.path`).

Option 2 is the smallest change and keeps CI unchanged. Checked: a clone in a folder named `studio` with that one line added passes the full unit suite, 1,959 passed (Lua installed, so the 7 Lua tests ran too; `data/supplementary/br1_fix_option2_full_unit.*`). Options 1 and 3 were checked on `tests/unit/test_types.py` only.
