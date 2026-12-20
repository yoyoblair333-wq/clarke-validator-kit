# Licence map of the GenLayer stack builders touch

Not legal advice. This is a factual map of which licence file sits where, read from public repositories at pinned commits, plus questions for the maintainers. It states no conclusion about what anyone may or may not do.

## Pinned sources (all github.com/genlayerlabs)

genvm abb71bf, genlayer-js 1b7f50a, genlayer-py 49d0ef7, genlayer-cli 3396474, genlayer-testing-suite 9964377, genvm-linter 75f024c, genlayer-project-boilerplate e685f1f, genlayer-studio c940729, genlayer-docs 264e880, genlayer-consensus-governance 7267ca9, research 9ffae92. Registry metadata read 20 Dec 2026: npm genlayer 0.40.5 (MIT), npm genlayer-js 2.2.1 (MIT), PyPI genlayer-py 0.19.2, genlayer-test 0.30.2 and genvm-linter 0.11.0 (all MIT), crates.io genlayer_sdk 0.0.2 ("non-standard").

## The map

| Layer | Licence file | Source |
|---|---|---|
| SDKs, CLI, testing suite, linter, Studio, boilerplate | MIT | each repo's LICENSE |
| GenVM executor, Rust SDK (`sdk-rs`), calldata crate | BSL 1.1, Apache-2.0 after the Change Date | genvm LICENSE, sdk-rs/LICENSE.txt, calldata/LICENSE.txt |
| Python standard library contracts import (`genlayer-py-std`) | BSL 1.1, different text (F1) | genvm runners/genlayer-py-std/LICENSE |
| Vendored in the runners | onnx Apache-2.0; protobuf, word-piece tokenizer, Berkeley softfloat under their own files | genvm runners/... |
| Docs | text CC-BY-4.0, code snippets MIT | genlayer-docs LICENSES/ and README |
| governance contracts, research | no licence file (F3) | repo roots |

## Findings

- **F1. Two BSL texts, not one.** Three of the four BSL files in genvm are byte-identical (Licensor GenLayer Labs Corp., Change Date "Four years from the date the Licensed Work is published"). The fourth, `runners/genlayer-py-std/LICENSE`, names YeagerAI Corp. as Licensor, gives the Change Date as "The earlier of: 2028-11-25 or if specified, the date in the 'change-date' record on genlayer.com/license", and lists a different contact address. The text that says the Change Date "may vary for each version" is in both. This is the library every Python contract imports.
- **F2. Seven holder strings in twelve licence files.** 2024 GenLayer Labs; 2024 GenLayer Labs Corp.; 2024-present GenLayer Labs; GenLayer Labs Corp.; 2024 YeagerAI; 2024-present YeagerAI LLC; YeagerAI Corp.
- **F3. Two repositories have no licence file:** genlayer-consensus-governance (65 source files) and research (1).
- **F4. SPDX headers are nearly absent in GenVM:** 2 of 643 source files carry one, and both are vendored onnx files marked Apache-2.0.
- **F5. Studio:** 33 of 611 source files carry an SPDX header; 32 say MIT and one (`hardhat/contracts/GhostContract.sol`) says UNLICENSED, inside an MIT repository.
- **F6. The boilerplate's package metadata is silent.** Its LICENSE is MIT, but `package.json` and `pyproject.toml` declare no licence field.
- **F7. The Rust SDK's registry entry reads "non-standard"** on crates.io, while its repo file is BSL 1.1.
- **F8. The CLI's project template ships its own LICENSE** (`templates/default/LICENSE`, MIT, 2024 YeagerAI), so a scaffolded project starts with an MIT file next to contracts that depend on the BSL runtime library.
- **F9. The docs repo's NOTICE file only points to the README.** The licence texts are under `LICENSES/` (MIT.txt, CC-BY-4.0.txt).

## Questions for the maintainers (questions, not answers)

1. Is the YeagerAI Corp. text in `genlayer-py-std` intended, or should it match the other BSL files? Which Change Date applies to it?
2. How does "Four years from the date the Licensed Work is published" apply per release, and where is the publication date recorded?
3. What is the `change-date` record on genlayer.com/license?
4. How should a contract author read the relation between MIT-licensed boilerplate and the BSL library it imports?
5. Should the two repositories without a licence file get one, and should the Rust SDK's crate metadata carry an SPDX expression or a license-file entry?

## Re-run

```
git clone each repo at the pinned commit into one folder ROOT
python3 -I scan.py ROOT      # writes results.json
python3 -I verify.py ROOT    # 23 checks: pins, F1 to F8, two sanity checks
```

The two sanity checks only confirm that an altered licence text hashes differently and that an empty repo lists no licence file; they are not a test of legal meaning. `scan.py` reads files only and uses no network. The registry values above were read by hand on the date given.
