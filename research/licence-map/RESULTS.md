# Results: a licence map of the GenLayer stack a builder touches

> **Not legal advice.** This file records which licence text sits nearest to each piece of code, what package metadata says, and where the two differ. It draws no conclusion about what anyone may or may not do. Open points are listed as questions for GenLayer Labs, each with its source file and line, and none is answered here.

**Plain-English headline.** The tools a builder installs (CLI, JS and Python clients, the testing suite, the linter, the boilerplate) all carry an MIT licence file, and their npm and PyPI metadata says MIT too. The code a contract actually runs on is different. The `genlayer` Python module that every Python contract imports, the Rust contract SDK and the rest of GenVM sit under a file titled "Business Source License 1.1". That file's terms are not the standard SPDX BUSL-1.1 text, and the copy inside the `genlayer` module directory names a different Licensor and a different Change Date from the GenVM root. Mechanical checks found 8 inconsistencies of the pre-registered kinds (H1 predicted at least 3). No repository passes `reuse lint`: 2 of 5,328 tracked files carry an SPDX tag. Two repositories have no licence file at all. Twelve questions for Labs follow.

All counts below are re-derived by `verify.py` from the committed data (27/27 checks pass).

## 1. The map

Pinned commits are in `PREREGISTRATION.md`. "Nearest licence file" means the first licence file found walking up from a path to the repository root.

| layer | repo @ commit | nearest licence file (line) | what that file is | manifest licence field (line) | published metadata |
|---|---|---|---|---|---|
| CLI | genlayer-cli @ `3396474` | `LICENSE:1` | MIT, "Copyright (c) 2024-present YeagerAI LLC" (`:3`) | `package.json` `"license": "MIT"` | npm `genlayer` 0.40.3: MIT |
| CLI project template | genlayer-cli @ `3396474` | `templates/default/LICENSE:1` | MIT, "Copyright (c) 2024 YeagerAI" (`:3`) | `templates/default/package.json`: no field | (copied by `genlayer new`, `src/commands/scaffold/new.ts:28`) |
| JS client | genlayer-js @ `1b7f50a` | `LICENSE:1` | MIT | `package.json:41` `"license": "MIT"` | npm `genlayer-js` 2.2.0: MIT |
| Python client | genlayer-py @ `38dc2be` | `LICENSE:1` | MIT | `pyproject.toml` `license = "MIT"` | PyPI `genlayer-py` 0.19.2: `license_expression` MIT |
| Testing suite | genlayer-testing-suite @ `aa8f27f` | `LICENSE:1` | MIT | `pyproject.toml` `license = "MIT"` | PyPI `genlayer-test` 0.30.2: MIT |
| Linter | genvm-linter @ `82ce635` | `LICENSE:1` | MIT | `pyproject.toml` `license = "MIT"` + MIT classifier | PyPI `genvm-linter` 0.11.0: MIT |
| Boilerplate | genlayer-project-boilerplate @ `e685f1f` | `LICENSE:1` | MIT, "Copyright (c) 2024 YeagerAI" (`:3`) | `package.json`, `pyproject.toml`: no field; `frontend/package.json:14` `"ISC"` | not published |
| Network configs | genlayer-networks @ `f1f0c92` | `LICENSE:1` | MIT | none | not published |
| Fee simulator | genlayer-fee-distribution-simulator @ `101c31e` | `LICENSE:1` | MIT | none | not published |
| Docs | genlayer-docs @ `a171ba9` | `LICENSES/CC-BY-4.0.txt`, `LICENSES/MIT.txt` | README `:151` text and diagrams CC-BY-4.0; `:153` code snippets and examples MIT | `package.json:34` `"license": "MIT"` | not published |
| Governance UI | genlayer-consensus-governance @ `7267ca9` | **none** | | `package.json`: no field (`"private": true`, `:3`) | not published |
| Research site | research @ `9ffae92` | **none** | | none | not published |
| GenVM | genvm @ `abb71bf` | `LICENSE:1` | "Business Source License 1.1"; Licensor GenLayer Labs Corp. (`:6`); Change Date "Four years from the date the Licensed Work is published" (`:15`); Change License Apache-2.0 (`:16`) | `executor/Cargo.toml`: no field | |
| `genlayer` Python module (imported by every Python contract) | genvm @ `abb71bf` | `runners/genlayer-py-std/LICENSE:1` | "Business Source License 1.1"; **Licensor YeagerAI Corp.** (`:6`); **Change Date "The earlier of: 2028-11-25 or if specified, the date in the 'change-date' record on genlayer.com/license"** (`:15`); Change License Apache-2.0 (`:16`) | `pyproject.toml` (`genvm-sdk-python`): no field | not on PyPI |
| Rust contract SDK | genvm @ `abb71bf` | `executor/crates/sdk-rs/LICENSE.txt:1` | byte-identical to `genvm/LICENSE` | `Cargo.toml:8` `license-file = "LICENSE.txt"` | crates.io `genlayer_sdk` 0.0.2: **"non-standard"** |
| Calldata codec | genvm @ `abb71bf` | `executor/crates/calldata/LICENSE.txt:1` | byte-identical to `genvm/LICENSE` | `Cargo.toml:8` `license-file = "LICENSE.txt"`; `calldata-derive/Cargo.toml:7` points at the same file | crates.io `genlayer_calldata` 0.0.2: **"non-standard"**; `genlayer_calldata_derive`, `genvm-common`: not published |
| Vendored in the runners | genvm @ `abb71bf` | `runners/genlayer-py-std/src-emb/onnx/LICENSE.txt` | Apache-2.0 (two files also tagged `SPDX-License-Identifier: Apache-2.0`, `mapping.py:3`, `serialization.py:3`) | | |
| | | `runners/py-libs/pure-py/google/protobuf/LICENSE` | BSD-3-Clause | | |
| | | `runners/py-libs/pure-py/word_piece_tokenizer/LICENSE.txt` | CC0-1.0 (read by hand; the stdlib fingerprints do not include CC0) | | |
| | | `runners/softfloat/berkeley-softfloat-3/COPYING.txt` | BSD-3-Clause (a BSD-3-Clause notice is also inline in 114 files under `runners/softfloat/`) | | |
| | | none (inline notice only) | cloudpickle: BSD-3-Clause notice in `runners/py-libs/pure-py/cloudpickle/cloudpickle.py:22–27` | | |
| | | none (inline notice only) | `runners/genlayer-py-std/src/genlayer/types/keccak.py:1–16`: Apache Software Foundation header that refers to "the NOTICE file" (`:2`); no NOTICE file exists in genvm | | |
| | | none in the repo | CPython is fetched at build time from `github.com/python/cpython` (`runners/cpython/default.nix:23–24`); no PSF licence text is in the tree | | |

Published versions differ from the pinned manifests for every package (for example `genlayer-js` 1.1.8 at the pinned commit, 2.2.0 on npm). The licence value is the same on both sides for all five MIT packages.

### Diagram

```mermaid
flowchart TB
  subgraph MIT["MIT licence files"]
    CLI["genlayer-cli<br/>npm genlayer: MIT"]
    TPL["templates/default<br/>LICENSE: MIT, (c) 2024 YeagerAI"]
    BP["boilerplate<br/>LICENSE: MIT, (c) 2024 YeagerAI<br/>frontend/package.json: ISC"]
    JS["genlayer-js: MIT"]
    PY["genlayer-py: MIT"]
    GT["genlayer-testing-suite (gltest): MIT"]
    LN["genvm-linter: MIT"]
  end
  subgraph BSL["Files titled Business Source License 1.1 (genvm @ abb71bf)"]
    ROOT["genvm/LICENSE<br/>Licensor: GenLayer Labs Corp.<br/>Change Date: 4 years from publication"]
    STD["runners/genlayer-py-std/LICENSE<br/>(the `genlayer` module)<br/>Licensor: YeagerAI Corp.<br/>Change Date: 2028-11-25 or record on genlayer.com/license"]
    RS["sdk-rs, calldata LICENSE.txt<br/>= genvm/LICENSE<br/>crates.io: non-standard"]
  end
  subgraph V["Third-party notices inside the runners"]
    ONNX["onnx: Apache-2.0"]
    PB["protobuf: BSD-3-Clause"]
    WP["word_piece_tokenizer: CC0-1.0"]
    SF["berkeley-softfloat-3: BSD-3-Clause"]
    CP["cloudpickle: BSD-3-Clause, inline only"]
    KC["keccak.py: ASF header, cites a NOTICE file not in repo"]
    PYC["CPython: fetched at build, no PSF text in tree"]
  end
  NONE["No licence file:<br/>genlayer-consensus-governance, research"]
  DOCS["genlayer-docs<br/>text CC-BY-4.0, code MIT"]
  CLI -- "genlayer new copies" --> TPL
  TPL -- "contract: from genlayer import *" --> STD
  BP -- "contracts/*.py: from genlayer import *" --> STD
  GT -- "downloads runner bundles (sdk_loader.py:4,21,27)" --> STD
  LN -- "imports downloaded genlayer (validate/sdk_loader.py:160)" --> STD
  PY -. "tests/e2e/contracts import genlayer" .-> STD
  STD --- ROOT
  ROOT --- RS
  STD --- ONNX
  ROOT --- PB & WP & SF & CP & KC & PYC
```

## 2. Inconsistencies (pre-registered types)

| type | count | items |
|---|---:|---|
| **I1** manifest field vs root licence file | **1** | `genlayer-project-boilerplate/frontend/package.json:14` `"license": "ISC"`; root `LICENSE` is MIT |
| **I2** published metadata vs licence file / manifest | **2** | crates.io `genlayer_sdk` and `genlayer_calldata`: "non-standard"; nearest licence file is BUSL-1.1-titled. crates.io shows "non-standard" for any crate whose Cargo.toml uses `license-file` instead of an SPDX `license` expression (`Cargo.toml:8`), so this records the absence of a machine-readable identifier rather than a contradiction. |
| **I3** SPDX tag vs nearest licence file | **0** | only 2 tags exist in the 12 repositories, both Apache-2.0 under the onnx Apache-2.0 licence file |
| **I4** no root licence file | **2** | genlayer-consensus-governance, research |
| **I5** MIT repo ships files that import `genlayer` (whose nearest licence file is BUSL-1.1) | **5 repos, 57 files** | genlayer-cli 1, genlayer-py 15, genlayer-testing-suite 31, genvm-linter 6, genlayer-project-boilerplate 4. By kind: 39 contract files (py-genlayer header on a `#` line within the first 10 lines), 15 runtime imports (for example `gltest/direct/vm.py`, `glsim/engine.py`, `genvm_linter/stubs.py`), 3 header strings in linter code. genlayer-docs (root CC-BY-4.0 + MIT) has one header string in `scripts/lint-code-examples.py:193` and is not counted. |
| **I6** licence file whose class differs from its repo root | **4** | all in genvm: onnx (Apache-2.0), protobuf (BSD-3-Clause), word_piece_tokenizer (CC0-1.0), berkeley-softfloat-3 (BSD-3-Clause) |

**H1 (at least 3 inconsistencies of types I1, I2, I5): supported, 8 = 1 + 2 + 5.** Without the two crates.io "non-standard" entries the count is 6, so the outcome does not depend on how those are read.

Not counted as inconsistencies, but recorded:

- **Two different BSL parameter blocks inside one repository.** `genvm/runners/genlayer-py-std/LICENSE` differs from `genvm/LICENSE` in exactly three parameter lines: Licensor (`:6`), Licensed Work (`:7`) and Change Date (`:15`). The rest of the text is identical.
- **The GenVM text compared with the SPDX BUSL-1.1 reference** (`data/busl_compare.json`, reference downloaded with `reuse download BUSL-1.1`). Of the 18 reference paragraphs, the grant paragraph ("The Licensor hereby grants you the right to copy, modify, create derivative works, redistribute, and make non-production use…"), the Change-Date-effect paragraph ("Effective on the Change Date, or the fourth anniversary…") and the covenant "4. Not to modify this License in any other way" are absent. Neither GenVM file has an "Additional Use Grant" parameter. In their place are an MIT-style permission paragraph inside the parameter block (`:9–14`), ecosystem-only use conditions (`:22–24`) and a forks-and-derivatives clause (`:37–41`). Because of the paragraph at `:9–14` and the Change License at `:16`, a fingerprint scanner also sees MIT and Apache-2.0 in all four BSL files (method B did; see section 4).
- **8 of 18 manifests have no licence field**: `genlayer-cli/templates/default/package.json`, `templates/default/app/package.json`, boilerplate `package.json` and `pyproject.toml`, governance `package.json`, genvm `executor/Cargo.toml`, `executor/crates/common/Cargo.toml`, `runners/genlayer-py-std/pyproject.toml`.
- **3 of 10 listed packages are not published**: PyPI `genvm-sdk-python`, crates.io `genlayer_calldata_derive` and `genvm-common`.

## 3. SPDX / REUSE coverage

| repo | tracked files needing a tag (method B) | REUSE files (method A) | files with an in-file SPDX tag (B / A) | `reuse lint` |
|---|---:|---:|---:|---|
| genlayer-cli | 314 | 309 | 0 / 0 | fails |
| genlayer-js | 160 | 160 | 0 / 0 | fails |
| genlayer-py | 203 | 191 | 0 / 0 | fails |
| genlayer-testing-suite | 186 | 180 | 0 / 0 | fails |
| genvm-linter | 67 | 66 | 0 / 0 | fails |
| genlayer-project-boilerplate | 72 | 66 | 0 / 0 | fails |
| genlayer-networks | 918 | 918 | 0 / 0 | fails |
| genlayer-fee-distribution-simulator | 210 | 197 | 0 / 0 | fails |
| genlayer-docs | 514 | 514 | 0 / 0 | fails |
| genlayer-consensus-governance | 93 | 93 | 0 / 0 | fails |
| research | 41 | 40 | 0 / 0 | fails |
| genvm | 2,550 | 2,531 | 2 / 2 | fails (Apache-2.0 used without `LICENSES/Apache-2.0.txt`) |
| **total** | **5,328** | **5,265** | **2 / 2** | **0 / 12 compliant** |

genlayer-docs is the only repository with a `LICENSES/` directory, but no file in it carries an SPDX tag and there is no `REUSE.toml`, so `reuse lint` cannot connect files to those texts.

## 4. Cross-checks

- **Negative controls passed before any result was read.** NC1 (`fixtures/planted-wrong`): method B flagged the MIT-tagged file under a BUSL-1.1 licence file as I3 and the made-up `NotARealLicence-9` as having no licence text; `reuse lint` failed with `NotARealLicence-9` among missing licences and the untagged file among files missing licensing information. NC2 (`fixtures/clean-reuse`): `reuse lint` exit 0; method B 2/2 tagged, no I3.
- **SPDX tags, method A vs B:** identical file sets in 12/12 repositories.
- **File universes:** the 64 files counted by method B and not by `reuse` are all zero-byte files, which `reuse` skips (`data/universe_diff.json`). The one file counted by `reuse` and not by method B is `genlayer-docs/NOTICE`, which method B treats as a licence-type file by name. It is a one-line pointer ("See README → License section.").
- **Licence classes, second classifier:** `verify.py` re-classifies all 20 committed licence texts with its own rules (title line first, then a different phrase set) and agrees with the mapped class of 20/20.
- **Where method B needed a hand reading.** Method B's fingerprints matched BUSL-1.1, MIT and Apache-2.0 on all four BSL files. Reading them by hand shows the MIT match comes from the permission paragraph at `:9` and the Apache match from the Change License at `:16`. The map therefore lists them as BUSL-1.1-titled. Method B left `word_piece_tokenizer/LICENSE.txt` unclassified; by hand it is the CC0 1.0 Universal deed.
- **Independent recount (final pass).** From a clean checkout of this folder, `verify.py` was run again, and the key counts were recounted from the clones with `git grep` and `git ls-files` (no shared code). The output is in `data/independent_recount.txt`.

## 5. Questions for GenLayer Labs

Each question quotes its source at the pinned commit. The verbatim lines are in `data/questions.json`.

1. **Q1. Change Date per release.** `genvm/LICENSE:15` "Change Date: Four years from the date the Licensed Work is published"; `:49–51` "This License applies separately for each version of the Licensed Work, and the Change Date may vary for each version". For a given GenVM release (for example `v0.6.0-rc16`, the runner version gltest falls back to at `gltest/direct/sdk_loader.py:29`), which date does Labs regard as its publication date?
2. **Q2. What the Change Date does.** `genvm/LICENSE:15–16` name a Change Date and Change License, and `:33–35` say the work "will eventually be made available under an Open Source License, as stated in this License". No sentence states what happens on the Change Date (the SPDX paragraph "Effective on the Change Date…" is not present). How does Labs intend the Change Date to operate?
3. **Q3. Which file governs the `genlayer` module?** `genvm/runners/genlayer-py-std/LICENSE:6–7` name YeagerAI Corp. as Licensor, and `:15` sets the Change Date as "The earlier of: 2028-11-25 or if specified, the date in the 'change-date' record on genlayer.com/license". `genvm/LICENSE:6–7,15` name GenLayer Labs Corp. and four years from publication. Which file does Labs intend to govern `runners/genlayer-py-std/`, and where is the 'change-date' record published? (genlayer.com was not reachable from the environment used here.)
4. **Q4. Contract source that imports `genlayer`.** `genlayer-project-boilerplate/contracts/football_bets.py:1` is the py-genlayer header and `:5` is `from genlayer import *`, in a repository whose `LICENSE:1` is MIT. `genvm/LICENSE:38–39` speak of "forks or derivative works of the Software", and `:48–49` say "derivative works of the Licensed Work, are subject to this License". How does Labs intend those lines to apply to contract source that imports the module but copies none of its files?
5. **Q5. Compiled Rust contracts.** `genvm/executor/crates/sdk-rs/Cargo.toml:6` describes the crate as "Genlayer SDK for building smart contracts in rust", and `:8` points its licence at `LICENSE.txt` (`:1` "Business Source License 1.1"). How does Labs intend that licence to apply to a compiled contract that depends on `genlayer_sdk`, as distinct from the crate's source?
6. **Q6. Which identifier should tools record?** `genvm/LICENSE:1` is titled "Business Source License 1.1", but the text differs from the SPDX BUSL-1.1 reference (`:9–11` MIT-style permission paragraph, `:22–24` ecosystem-only conditions, no Additional Use Grant). crates.io shows "non-standard" for both published crates (`sdk-rs/Cargo.toml:8`, `calldata/Cargo.toml:8`). Would Labs like tools and package metadata to record `BUSL-1.1` or a `LicenseRef-` identifier?
7. **Q7. Licence files in runner bundles.** The MIT-licensed `gltest` downloads runner bundles from genvm-manager releases (`gltest/direct/sdk_loader.py:4,21,27`). Do those bundles carry the GenVM licence file and the third-party notices for their contents? (They were not downloaded for this study.)
8. **Q8. The missing NOTICE file.** `genvm/runners/genlayer-py-std/src/genlayer/types/keccak.py:1–2,5` is an Apache Software Foundation header that refers to "the NOTICE file distributed with this work". No NOTICE file exists in genvm at `abb71bf`. Is there one that should go with it?
9. **Q9. Notices for components without a licence file.** cloudpickle's BSD-3-Clause notice is inline only (`runners/py-libs/pure-py/cloudpickle/cloudpickle.py:22,27`). CPython is fetched at build time (`runners/cpython/default.nix:23–24`), so no PSF licence text is in the repository. Are these notices collected anywhere for the distributed runner artefacts?
10. **Q10. Repositories with no licence.** genlayer-consensus-governance (`package.json:2–4`, `"private": true`, no `"license"` field) and genlayerlabs/research (`README.md:1,3`, the built research site) have no licence file and no SPDX tags. What terms, if any, does Labs intend for them?
11. **Q11. The LICENSE `genlayer new` copies.** `genlayer-cli/src/commands/scaffold/new.ts:13,28` copies `templates/default` into the builder's new project, including `templates/default/LICENSE:3` "Copyright (c) 2024 YeagerAI". `genlayer-project-boilerplate/LICENSE:3` has the same line. Is that LICENSE meant to stay in builders' projects as copied?
12. **Q12. The ISC field.** `genlayer-project-boilerplate/frontend/package.json:14` declares `"license": "ISC"`, while the repository's `LICENSE:1` is MIT. Is the ISC field intended?

## 6. Drafted patches (not opened)

`pr/<repo>.patch` exists for the eight repositories whose only root licence is MIT. Each patch adds a `REUSE.toml` that applies `MIT` to `**`, with the copyright line copied from that repository's own `LICENSE`, plus `LICENSES/MIT.txt`, a byte copy of that `LICENSE`. The boilerplate patch also changes `frontend/package.json:14` from ISC to MIT, which depends on the answer to Q12. Applied to a copy of each clone, all eight pass `reuse lint` (`data/patch_check/`). No patch is drafted for genvm, genlayer-docs, genlayer-consensus-governance or research, because each would need a choice that only Labs can make (Q3, Q6, Q10, and how mixed prose-and-code pages in docs should be marked). Nothing has been opened upstream.

## 7. Limitations and deviations

- **One-line script fix after pre-registration.** `scripts/registry.py` called `gzip.open(..., mtime=0)`, which Python 3.13 rejects. It was changed to `gzip.GzipFile(..., mtime=0)` before any registry data was written. `verify.py` check 01 confirms that reversing exactly this line restores the pre-registered hash.
- **Analysis added after pre-registration, labelled as such:** the I5 kind split (`scripts/classify_imports.py`), the inline-notice scan (`scripts/inline_notices.py`), the BUSL reference comparison (`scripts/busl_compare.py`), the file-universe explanation (`scripts/universe_diff.py`) and the drafted patches. None of them changes a pre-registered count. The I5 split is lexical: `genvm-linter/tests/test_bug_hunt_v011.py:10` is a `from genlayer import *` inside a string literal and is sorted as a runtime import. This does not change the repository count.
- **Hand readings:** the BUSL-1.1 mapping of the four multi-matched files, CC0-1.0 for `word_piece_tokenizer`, and "pointer" for `genlayer-docs/NOTICE`. Each is stated in `scripts/build_results.py`.
- **Scope:** only files tracked at the pinned commits. The genvm submodule `tools/git-third-party` was not cloned. Nix-fetched sources, `node_modules`, Cargo and PyPI dependencies, and the genvm-manager release bundles were not inspected. Registry metadata reflects the latest published version on 5 Dec 2026, not the pinned commit.
- **Tools:** `scancode-toolkit` was not used because it would not fit the scratch disk. The second method is a stdlib scanner, with a third, independent classifier in `verify.py`.
- **Not reached:** `genlayer.com/license` (the proxy refused the connection), so the 'change-date' record in Q3 was not seen.
- **Path placeholders.** In the committed JSON, 75 upstream path strings are replaced by `redacted-path-` plus the first 16 hex digits of the string's SHA-256. The same string maps to the same placeholder everywhere, so no count or set comparison changes. A re-run of the scripts on fresh clones prints the original paths, and the same mapping turns them into these placeholders.
- Budget: 0 transactions.
