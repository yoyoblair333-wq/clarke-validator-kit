# What licence does a GenLayer contract inherit? A licence map of the stack builders touch

> **Not legal advice.** This study records which licence text sits nearest to each piece of code and what package metadata says. It does not say what anyone may or may not do. Open points are written as questions for GenLayer Labs, with their source file and line, and are left unanswered.

**Headline, in plain English.** Everything a builder installs (the CLI, the JS and Python clients, the testing suite, the linter and the boilerplate) carries an MIT licence file, and npm and PyPI agree. The code a contract runs on does not: the `genlayer` module that every Python contract imports, the Rust contract SDK and GenVM itself sit under a file titled "Business Source License 1.1". Its terms are not the standard SPDX BUSL-1.1 text. The copy inside the `genlayer` module's own directory also names a different Licensor (YeagerAI Corp.) and a different Change Date (2028-11-25, or a record on genlayer.com/license) from the GenVM root (GenLayer Labs Corp., four years from publication).

Key numbers (12 repositories at pinned commits, 5,328 tracked files):

- **8 inconsistencies** of the pre-registered kinds (hypothesis: at least 3). These are 1 manifest-vs-LICENSE (boilerplate `frontend/package.json` says ISC), 2 registry-vs-LICENSE (crates.io shows `genlayer_sdk` and `genlayer_calldata` as "non-standard"), and 5 MIT repositories that ship 57 files importing the BSL-covered `genlayer` module (39 of them contract files).
- **0 of 12 repositories pass `reuse lint`.** 2 of 5,328 files carry an SPDX tag, both in vendored onnx code.
- **2 repositories have no licence file:** genlayer-consensus-governance and research.
- **4 third-party licence files** inside GenVM's runners (onnx Apache-2.0, protobuf BSD-3-Clause, word-piece tokenizer CC0-1.0, softfloat BSD-3-Clause). Two more components have only inline notices (cloudpickle) or none in the tree (CPython, fetched at build). One Apache header points to a NOTICE file that does not exist.
- **12 questions for Labs**, in `RESULTS.md` section 5 and `data/questions.json`.
- `verify.py`: **27/27** checks pass, standard library only.

`RESULTS.md` has the full map (table plus diagram), the inconsistency list, the coverage table, the cross-checks, the questions, and the limitations and deviations.

## How the study was run

1. **Pre-registration first** (commit `6387b25`, pushed before any scan). `PREREGISTRATION.md` and `prereg.json` freeze the 12 repositories and commits, 18 manifests, 10 registry packages, the tools, the six inconsistency types I1–I6, hypothesis H1 and two negative controls. The scan scripts and fixtures were committed in the same commit, and their SHA-256 values are in `PREREGISTRATION.sha256`.
2. **Negative controls.** A planted wrong SPDX header must be flagged, and a clean REUSE tree must pass. Both passed with both methods.
3. **Method A:** `reuse` 6.3.0, `reuse lint --json`, on each shallow clone (`data/reuse/`).
4. **Method B:** `scripts/scan_spdx.py`, standard library only. It reads every licence file and SPDX tag over `git ls-files`, finds the nearest licence file for each tag, and flags `genlayer` importers (`data/scan/`).
5. **Manifests and registries:** `scripts/manifests.py` and `scripts/registry.py` (npm, PyPI and crates.io JSON APIs, raw responses gzipped in `data/registry/raw/`).
6. **Every root and sub-tree licence file was also read by hand.** All 20 licence texts are committed in `data/licence-texts/` so they can be re-checked offline.
7. `scripts/build_results.py` combines everything into `data/findings.json`.
8. **Independent verification.** `verify.py` shares no code with `scripts/`. It re-checks the pre-registration hashes and the controls, re-classifies the 20 licence texts with its own rules, and recomputes every count in this README and in `RESULTS.md`. A final pass from a clean checkout, plus a recount from the clones with `git grep` and `git ls-files`, is in `data/independent_recount.txt`.

## Reproduce

```
python3 verify.py                      # offline, stdlib only: 27/27

# full re-run (needs network and about 300 MB of disk)
python3 -m venv /tmp/v && /tmp/v/bin/pip install reuse==6.3.0
# clone each repo in prereg.json at its commit into <clones>/<repo>, then:
python3 -I scripts/scan_spdx.py <clones>/<repo> <repo> data/scan/<repo>.json
/tmp/v/bin/reuse --root <clones>/<repo> lint --json > data/reuse/<repo>.json
python3 -I scripts/manifests.py <clones> prereg.json data/manifests.json
python3 -I scripts/registry.py prereg.json data/registry
python3 -I scripts/classify_imports.py <clones> data/scan data/i5_kinds.json
python3 -I scripts/inline_notices.py <clones> prereg.json data/inline_notices.json
python3 -I scripts/universe_diff.py <clones> data/reuse data/universe_diff.json
python3 -I scripts/busl_compare.py data/reference/BUSL-1.1.spdx.txt data/licence-texts/genvm__LICENSE data/licence-texts/genvm__runners__genlayer-py-std__LICENSE > data/busl_compare.json
python3 -I scripts/questions.py <clones> data/questions.json
python3 -I scripts/build_results.py
```

## Layout

| path | contents |
|---|---|
| `PREREGISTRATION.md`, `prereg.json`, `PREREGISTRATION.sha256` | the frozen plan |
| `fixtures/` | negative-control trees (planted wrong header; clean REUSE) |
| `scripts/` | scanners, registry and manifest readers, result builder |
| `data/scan/`, `data/reuse/` | raw method B and method A output per repository |
| `data/controls/` | negative-control outputs |
| `data/manifests.json`, `data/registry/` | manifest fields; registry summaries and raw responses |
| `data/licence-texts/`, `data/reference/` | the 20 licence files as scanned; the SPDX BUSL-1.1 reference text |
| `data/findings.json`, `data/questions.json` | combined results; the questions with verbatim source lines |
| `data/i5_kinds.json`, `data/inline_notices.json`, `data/universe_diff.json`, `data/busl_compare.json` | supporting analyses (added after pre-registration, labelled in `RESULTS.md`) |
| `data/patch_check/`, `pr/` | drafted REUSE patches (not opened upstream) and their `reuse lint` results |
| `verify.py`, `verify_results.json` | independent re-derivation |
| `MANIFEST.sha256` | hashes of every file in this folder |

Budget: 0 transactions on any network.
