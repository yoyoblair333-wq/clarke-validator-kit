# Pre-registration: genlayer-py 0.19.2 -> 0.20.0rc1 migration guide

Written 5 Dec 2026, before the API diff was generated and before any snippet was written or run.

## What is being compared

| Side | PyPI file | SHA-256 of the wheel | Git commit |
|---|---|---|---|
| Last stable | `genlayer_py-0.19.2-py3-none-any.whl` | `f614fe2396ae43f7ed6cbb67e7a5d98ff319a8d71db09f7bdd274593e6ac26d6` | tag `v0.19.2` = `0a87db36f6e2e95535eb15b328991917d358715e` |
| Release candidate | `genlayer_py-0.20.0rc1-py3-none-any.whl` | `81d41c1b6446addf2da1fd6cf207b0346f58152c7ef4adca4b3ed851263e735c` | tag `v0.20.0-rc.1` = `187878a6b50c02bb377505fb1ce63d795769d2de` |
| Unreleased (informational only) | none | none | `main` = `38dc2bec7d739f546f25a9b9d31959dc5c61b435` |

Both venvs use the same `web3==8.0.0`, so differences come from genlayer-py alone.
Docs baseline: `genlayerlabs/genlayer-docs` @ `264e880c4b432e29166db62d8d6d6266b65ebfd5`.

## Facts already observed before writing this (so they are not "findings" of the checks)

1. Each PyPI wheel's `genlayer_py/` tree is byte-identical to `git archive` of its tag.
2. Commit ancestry. The six commits named as "breaking" in the backlog item are not all in this upgrade:
   - `bc04db8` (fees, wait-for-decided), `6bfa86a` (fee callKey sentinel) and `ef36623` (method key `"method"` -> `""`) are already ancestors of `v0.19.2`. Anyone on 0.19.2 already has them.
   - `adcc6be` (calldata revendor) and `b5bf548` (Asimov preset removed) are in `v0.20.0-rc.1` and not in `v0.19.2`.
   - `38dc2be` (client composes Web3 instead of subclassing `Eth`) is on `main` after the rc.1 tag. It is not in the published 0.20.0rc1 wheel.
   - The 0.20.0-rc.1 CHANGELOG on `main` lists exactly two "Breaking Changes" bullets (abi, chains).
   So the guide's main scope is the 0.19.2 -> 0.20.0rc1 wheel pair. Changes on `main` are reported in a separate "coming next" section, tested but not counted toward the pass score.

## Method (fixed now)

1. **API snapshot by import + `inspect`**, run inside each venv: every module under `genlayer_py`, every public name (no leading underscore; if a module defines `__all__`, that list too), with kind, signature (parameter names, kinds, defaults), class bases, and public members of each class.
2. **AST cross-check**: parse every `.py` file in each wheel and list module-level public `def`/`class`/assignments. Every AST name must also appear in the inspect snapshot of the same version (or be explained by a failed import, which itself is a finding).
3. **Diff and classify** each change mechanically:
   - BREAKING: a module, public name, class member or parameter removed; a parameter renamed; a parameter moved from positional-or-keyword to positional-only or keyword-only; a new required parameter; a default value changed; a return annotation changed.
   - ADDITIVE: new modules, names, members, optional parameters.
   - Behaviour changes that `inspect` cannot see (for example a return type that changes from `memoryview` to `bytes`) are found by running snippets, and are listed separately as BEHAVIOUR.
4. **Snippets**: for each BREAKING or BEHAVIOUR group, a `before` snippet in 0.19.2 style and an `after` snippet in 0.20 style. Any snippet that talks to the network runs on GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999) and records transaction hashes and results.
5. **Existing docs**: extract every Python code block that imports `genlayer_py` from the docs baseline and check, statically against both API snapshots, that each imported name exists and each keyword argument used is accepted.

## Pass criteria (scored; shipped as "pass" only at 100%)

- **P1 Coverage**: 100% of diff entries classed BREAKING are mentioned in the guide (checked by searching for each entry's identifier).
- **P2 Break is real**: every `before` snippet passes on 0.19.2, and on 0.20.0rc1 it either fails with the documented exception type or returns the documented different value.
- **P3 Fix works**: every `after` snippet passes on 0.20.0rc1.
- **P4 Live**: at least one studionet deploy, one write and one read succeed on each version, with tx hashes recorded.
- **P5 AST cross-check**: 0 AST public names missing from the inspect snapshot of the same version.
- **P6 Docs audit**: every existing docs snippet that would fail on 0.20.0rc1 is listed with its fix (a count of 0 is a valid result).
- **P7 Negative controls**: the checker must FAIL when (a) one break is deleted from the guide, (b) an `after` snippet is replaced by its `before`, (c) a recorded live result is altered without updating the MANIFEST hash.

## Reported but not scored

- Every `after` snippet run against `main` @ `38dc2be` (installed from git), to show what the next candidate may still change.
- Whether each `after` snippet also runs on 0.19.2 (a "write once, run on both" fix).
- The genlayer-docs site build (`npm run build`) is attempted only if dependencies install in this environment; if not, this is stated as a limitation.

## Known limits stated up front

- 0.20.0rc1 is a release candidate. `main` already differs from it. The guide can go stale.
- `inspect` sees names and signatures, not semantics. Behaviour changes are only found where a snippet exercises them.
- Studionet is a shared test service; a failed transaction caused by service load is retried and recorded, not hidden.
