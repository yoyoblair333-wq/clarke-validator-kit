# Pre-registration: which licence file applies to each layer a GenLayer contract touches

Written 5 Dec 2026, after cloning the twelve repositories below and before any licence scan was run on them. Up to this point only three things had been looked at in the clones: the commit each one sits on, the list of package manifests (file names and their `name` fields), and the crate names under `genvm/executor/crates/`. No licence file, SPDX tag or manifest licence field had been opened in this session. The scan scripts were written and tried only on the two fixture trees in `fixtures/`. The machine-readable form of everything below is `prereg.json`. SHA-256 of this file, `prereg.json`, the three scan scripts and the fixtures is in `PREREGISTRATION.sha256`.

**This study is not legal advice.** It records which licence file sits nearest to each piece of code and what package metadata says. It draws no conclusion about what anyone may or may not do with that code. Open points are written as questions for GenLayer Labs, never as answers.

## Repositories (pinned, shallow clones of `github.com/genlayerlabs/<repo>`)

| repo | commit | role in a builder's stack |
|---|---|---|
| genlayer-cli | `3396474b775d998ab3778ac7cfd1e2e197f8b47f` | CLI (`npm genlayer`) |
| genlayer-js | `1b7f50a3a3f2963ea857941b0fb386081dd5c326` | JS/TS client |
| genlayer-py | `38dc2bec7d739f546f25a9b9d31959dc5c61b435` | Python client |
| genlayer-testing-suite | `aa8f27fa87e76702a8b62aa6445b4b49320ca93c` | `gltest` testing suite |
| genvm-linter | `82ce63585773f7acc5ed5b084be3f8c03f1c8a7d` | contract linter |
| genlayer-project-boilerplate | `e685f1f12c4c357787d48390692a654baf576f03` | the template builders copy |
| genlayer-networks | `f1f0c92ab7503eb127c1b55d8e300359a08a9242` | network configs and ABIs |
| genlayer-fee-distribution-simulator | `101c31ea73c393ff1de546bdadf4addd520a56cd` | fee simulator |
| genlayer-docs | `a171ba9e26f3210f72cc38c4e4e29db06c4fd519` | documentation |
| genlayer-consensus-governance | `7267ca99752529753a4ddf503d0118563acee68d` | governance UI |
| research | `9ffae92cf4d102a8527a074eafbbd830af2ea721` | research papers |
| genvm | `abb71bf891695b737e6a4f5211f4740a3b25543d` | the execution environment, including `runners/genlayer-py-std` (the `genlayer` module contracts import) and `executor/crates/sdk-rs` (the Rust contract SDK) |

## Manifests and packages (frozen)

- **Manifests** (18): the `package.json`, `pyproject.toml` and `Cargo.toml` files listed in `prereg.json`. The licence fields of each are read verbatim with their line numbers.
- **Packages** (10): npm `genlayer`, `genlayer-js`; PyPI `genlayer-py`, `genlayer-test`, `genvm-linter`, `genvm-sdk-python`; crates.io `genlayer_sdk`, `genlayer_calldata`, `genlayer_calldata_derive`, `genvm-common`. A package that is not published is recorded as such, not as an error. The registry answer reflects the latest published version, which may differ from the pinned commit; both versions are recorded.

## Tools (frozen)

- **Method A:** `reuse` 6.3.0 from PyPI, `reuse --root <repo> lint --json`, run on each clone.
- **Method B:** `scripts/scan_spdx.py`, Python standard library only. File universe is `git ls-files`. It finds licence files by name (`LICENSE*`, `LICENCE*`, `COPYING*`, `NOTICE*`, `UNLICENSE*`, `LICENSES/*`), classes each by fixed text fingerprints (listed in the script), reads every `SPDX-License-Identifier:` tag with its line, and finds the nearest enclosing licence file for each tagged file.
- `scripts/manifests.py` and `scripts/registry.py` (stdlib) read manifest fields and published registry metadata.
- `scancode-toolkit` was considered and not used: its install does not fit the 6 GB scratch disk alongside the clones. `licensee` (Ruby) is not installed.
- Every licence file at a repo root and at each sub-tree in `prereg.json` is also read by hand, and its class from method B is checked against that reading.

## Inconsistency types (frozen)

| id | definition |
|---|---|
| I1 | The root licence file's class differs from a licence field in the same repo's manifest. |
| I2 | Published registry licence metadata differs from the repo's licence file or from its manifest field. |
| I3 | An in-file `SPDX-License-Identifier` names no licence that the nearest enclosing licence file is classed as. |
| I4 | A repo has no licence file at its root (no `LICENSE*`/`LICENCE*`/`COPYING*` and no root `LICENSES/` directory). |
| I5 | A repo whose root licence is MIT ships Python files that import the contract-side `genlayer` module, or carry a `"Depends": "py-genlayer` header, while that module's nearest licence file in genvm is classed BUSL-1.1. |
| I6 | A licence file inside a repo has a class different from the repo root's class (a vendored or sub-tree notice). |

"Differs" means the SPDX identifiers do not match after the field is read as written. A manifest field that points at a file (`license-file`) is compared through the class of that file. A missing field is recorded as missing; it is not counted as I1 or I2. Version skew between the pinned commit and the published version is reported next to every I2.

## Hypothesis

**H1.** At least three distinct inconsistencies of types I1, I2 and I5 exist (I1 and I2 counted once per package or manifest and field; I5 counted once per repo). I3, I4 and I6 are reported as counts without a prediction.

## Negative controls

- **NC1, planted wrong header** (`fixtures/planted-wrong`): an MIT root, a `sub/LICENSE` classed BUSL-1.1, a file in `sub/` tagged `MIT`, a file tagged with the made-up id `NotARealLicence-9`, and an untagged file. Method B must report I3 for the MIT-tagged file and report the made-up id as having no licence text. `reuse lint` must fail, with `NotARealLicence-9` among missing licences and the untagged file among files missing licensing information.
- **NC2, clean REUSE tree** (`fixtures/clean-reuse`): `reuse lint` must pass (exit 0). Method B must report 2/2 files tagged, no I3 and no id without licence text.

If either control fails, the corresponding method's results on the real repos are not reported.

## Cross-check rule

For each repo, the method B count of files with an in-file SPDX tag is compared with the number of files `reuse` reports with a `file-header` source. Every difference is listed file by file with its cause. The root licence class from method B is compared with the hand reading of the same file.

## Output rules

- Every statement in the map cites a file and line at the pinned commit.
- Interpretation is limited to "which licence file applies to this path". Anything beyond that goes into a separate list of questions for Labs, each with its source file and line.
- Drafted patches (licence fields, SPDX headers) only restate a licence the repo already declares in its own licence file. No patch chooses a licence for a repo that has none. Nothing is opened upstream.
- Budget: 0 transactions on any network.
