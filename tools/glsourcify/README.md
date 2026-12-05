# glsourcify: is this GenLayer contract's source what it claims to be?

**In plain English:** GenLayer Intelligent Contracts are stored on chain as Python source, so anyone can read the code at an address. What nobody could check until now is whether that code is the file someone *says* it is: the file in a GitHub repository, the file an auditor signed off, or the file an explorer shows. `glsourcify` answers that with a fixed rule. It reads the code at the address and gives one of three answers: **EXACT** (the same bytes), **EQUIVALENT** (the same program, laid out differently, for example with other line endings, indentation or comments) or **NO_MATCH**, with the reason. It also checks the constructor arguments and whether the code has been replaced since it was deployed. Every answer has a reproducible digest. The same rule runs inside an Intelligent Contract, where each validator fetches the code itself and the validators must agree exactly, so a contract can refuse to deal with code that is not what it claims.

Independently verified: the rule was written down and committed before the tool ran (`SPEC.md`, `PREREG.md`, commit `0a88f18`), it is tested against an independent oracle on 4,833 mutated real contracts, and `python3 -I verify.py` re-proves every result in this folder from the recorded data, offline, with the standard library only (40/40 checks).

## Results

| Pre-registered check ([PREREG.md](PREREG.md)) | Result |
|:--|:--|
| S1: 49 control cases (whitespace, comments, imports, version pins, look-alike Unicode, invisible characters, zip and wasm code, and more) | **48 / 49.** The one miss, C03, is a wrong expectation: the case put trailing spaces inside the module docstring, which changes the program. The independent AST oracle agrees with the tool. A corrected case (C03b, post-hoc) passes. |
| S2a: soundness on 154 real contracts from GenLayer's own repositories (4,833 mutants) | **0** cases where the tool said "same program" and the oracle said different |
| S2b: layout-only edits recognised as the same program | **3,030 / 3,030** (100%) |
| S2c: edits that change the program (renamed names, changed numbers, strings or operators, deleted lines) | **1,764 / 1,764** reported `NO_MATCH` |
| S3: same digest on Python 3.11, 3.12 and 3.13 | **211 / 217** files identical; **0** differ where no version refused the file. The other 6 differ only in a refusal (5 upstream files use syntax that 3.11 cannot compile; one control is refused as `SYNTAX` on 3.11 and `TOKENIZE` on 3.12+). |
| S4: standard-library calldata decoder against genlayer-py's encoder | **5,000 / 5,000** values round-trip; 5 / 5 malformed inputs rejected |
| S5: live on Studionet (run 2) | **all pre-registered outcomes met**; 14 / 14 `attest` / `claim` transactions reached consensus (`MAJORITY_AGREE`); 10 / 10 on-chain records equal the command-line verdict, and the empty address is recorded as `NOT_FOUND` |
| S6: `verify.py` | **40 / 40** checks pass on Python 3.11, 3.12 and 3.13, including 7 negative controls that must fail and do |

### What was found along the way

1. **Studio lets a deployer replace a contract's code after deployment.** `sim_upgradeContractCode` takes a deployer signature and runs as a leader-only transaction (no validator vote). On Studionet the code at `0x728AcC0Fb820Ec2B5212542c4166C330A123C542` changed in tx `0xc8ade93b…acc6f`. So "verified" is only true at the moment of reading. glsourcify reports `deploy_code: CHANGED` when the current code is not the code in the deploy transaction, and the registry contract stores a fresh, dated record each time.
2. **`gen_getContractCode` is case-sensitive on the address.** A lower-case address returns "Contract … not found", the same error as an empty address. A verifier that normalises addresses to lower case (a common habit) will wrongly report that no contract exists. This is how live run 1's bounty failed (deviation D3). glsourcify now sends the EIP-55 checksum form.
3. **A matching schema is not evidence of matching source.** For the live demo contract, `gen_getContractSchemaForCode` gives the same schema as the deployed contract for the look-alike-Unicode claim (C19) and the weakened-comparison claim (C28), even though both are different programs. Only a source comparison catches them.
4. **The runner line is part of the program.** GenVM reads every `#` line at the top of the file as the version and runner JSON (`executor/src/runners/parse.rs`). A one-character change in the `Depends` hash, or a comment added directly under it, changes what runs. glsourcify compares that header verbatim. The claim with the `py-genlayer:test` pin (C11) could not even be executed by the node (`gen_getContractSchemaForCode` failed).

## How the rule works (short version)

Full definitions are in [SPEC.md](SPEC.md).

- **EXACT:** SHA-256 of the code at the address equals SHA-256 of the claimed file.
- **EQUIVALENT:** both files have the same canonical form. The canonical form keeps the header lines verbatim, then lists Python's tokens one per line. It drops comments, blank lines and line breaks inside brackets, and it records indentation as structure only. Every name, number, operator and string (including docstrings and f-strings) is kept exactly. Two files with the same canonical form have the same Python syntax tree, apart from line numbers; that is what S2 tests.
- **Refusals:** files with invisible or bidirectional Unicode, a byte-order mark, lone carriage returns, form feeds, non-UTF-8 bytes, syntax errors, or code that may read its own text (`__file__`, `inspect`, `open`, …) get no canonical form. They can still be an EXACT match, but never EQUIVALENT.
- **Constructor:** the deploy transaction's calldata is decoded with a standard-library decoder and compared with the claimed arguments as typed JSON. `"1000"` is not `1000`, and an address passed as a string is compared as a string.
- **Zip contracts:** compared as a map of entry names to contents, ignoring timestamps and order. **Wasm:** exact bytes only.

The tool is deliberately strict in one direction: it never calls two different programs the same, and it accepts some false "no match" results instead (quote style, redundant parentheses, `1000` versus `1_000`, spacing inside f-strings or inside the header JSON). These are listed in SPEC.md section 9 and tested as controls.

## Use it

Command line (Python 3.11+, standard library only):

```bash
cd tools/glsourcify
python3 -m glsourcify verify --address 0x728AcC0Fb820Ec2B5212542c4166C330A123C542 \
    --source contracts/demo_target_v2.py \
    --deploy-tx 0xfb8662d29585659aeda24acbc5ac6974c7123aa6dd30fab201bd0f52c3ff3bbe \
    --constructor '["0xb06A8c88cbAeA65CcfeD297cA96c99F76A72E901", "glsourcify demo", 1000]'
python3 -m glsourcify compare onchain.py claimed.py     # offline
python3 -m glsourcify digest contract.py                # canonical digest to publish next to an audit
python3 -m glsourcify canon contract.py                 # see exactly what is compared
```

Exit status is 0 when verified, 1 when not, 2 on a network error. The output for the command above is in [data/live/cli_example.txt](data/live/cli_example.txt) (`EXACT`, constructor `MATCH`, `deploy_code: CHANGED`, 0.73 s).

`--rpc` defaults to Studionet. A Clarke node's own RPC can be passed instead, **but that mode is untested here**: the Clarke RPC is not reachable from the build machine, and it is not known whether Clarke nodes serve `gen_getContractCode`.

In an Intelligent Contract: copy the block between the `BEGIN`/`END glsourcify canon` markers (as [contracts/source_registry.py](contracts/source_registry.py) does) and call `gs_compare(code, claimed)` or `gs_canon(code)` inside a non-deterministic block, then agree with `gl.eq_principle.strict_eq`.

### The example contracts

| Contract | What it shows |
|:--|:--|
| [contracts/source_registry.py](contracts/source_registry.py) | `attest(address, claimed_source)`: validators fetch the code, compare and store an appealable record. This is the "check a governance proposal's target" use: attest the target before voting. |
| [contracts/patch_bounty.py](contracts/patch_bounty.py) | A bounty that is marked paid only when the code live at the target has a stated canonical digest. Live: not paid against the original code, paid after the patched code went live. Bookkeeping only; no funds move. |
| [contracts/demo_target.py](contracts/demo_target.py), [demo_target_v2.py](contracts/demo_target_v2.py) | The contract that was checked, and its patched version. |

## How GenLayer and explorers could adopt it

1. **Explorers** (the Studio explorer, and any Clarke explorer): add a "Source" tab with a box for a repository URL and commit, or a pasted file. Show EXACT / EQUIVALENT / NO_MATCH, the reasons, `deploy_code`, and the `verdict_sha256`. Show `INVISIBLE_ONCHAIN` and `NON_ASCII_IDENTIFIER` warnings as banners and render such code with the characters escaped.
2. **Auditors and project teams:** publish the `canon_sha256` of the audited file next to the report. Anyone can then check a deployment with one command, and a contract can pin the digest, as the bounty does.
3. **GenLayer Studio:** record upgrade transactions (`type 3`) visibly on the contract page, and consider letting a contract be marked "upgrades disabled", so that "verified" can mean "verified and cannot change". Consider accepting any letter case in `gen_getContractCode`, or returning an error that says the address must be checksummed.
4. **genlayer-py / genlayer-js:** a `verify_source(address, source)` helper could wrap the same rule; the canonicaliser is about 240 lines of standard-library Python.
5. **Governance tooling:** before a vote on a proposal that targets an Intelligent Contract, attest the target's code in a registry like the one here, so voters see an on-chain record, not a screenshot.

## Live demonstrations (Studionet, chain id 61999, run 2)

Deployer `0xb06A8c88cbAeA65CcfeD297cA96c99F76A72E901` (a test key). Every hash below is in [data/live/live_run.json](data/live/live_run.json), together with the raw code bytes read from the chain, so `verify.py` can recompute each verdict.

| Step | Transaction | Outcome |
|:--|:--|:--|
| L1 deploy `demo_target.py` → `0x728AcC0Fb820Ec2B5212542c4166C330A123C542` | `0xfb8662d29585659aeda24acbc5ac6974c7123aa6dd30fab201bd0f52c3ff3bbe` | accepted |
| L2 command line: C01 / C02 / C11 / C19 / C28 | (reads) | EXACT / EQUIVALENT / NO_MATCH header / NO_MATCH body / NO_MATCH body; `deploy_code: SAME` for all |
| L2 constructor claims K1–K8 | (reads) | K1 `MATCH`; K2–K8 (swapped, `"1000"`, typed address, extra argument, keyword arguments, lower-case owner string, 1001) `NO_MATCH` |
| L3 deploy `source_registry.py` → `0x252fc6Fb3D0a1942C71243f3814C14bFC7ae8953` | `0x28825dc51817fd42b16a87c54e14a1511c8063b43395432b5166dc9a10d63d73` | accepted |
| L3 attest C01, first / second | `0xae90ae18b112477b95ed67af65ba31c11e058818eba16510582a2149e283a52a` / `0xf862b948669bc9837304d50e6ed125f158d51f5210c3497112902de151a36a8e` | EXACT, both |
| L3 attest C02 | `0x3c8f5fdd5c49ca9d2bcb8be9bad2cb11f09a35d094da5a2c81cc841430174269` / `0x0e5e6dcdda322c10519e422699f6a343c14ba70fc5c45dfe5006f4a96be7ebe3` | EQUIVALENT, both |
| L3 attest C11 | `0xc73246c79f61b8b229a8c1fd43de9413f770b3a53e398939c09a8a80336ab0ff` / `0x43b5194639d946c948b84d5fcbbef8419e4210a43110d0f660004dde668f7bcc` | NO_MATCH `HEADER_DIFFERS`, both |
| L3 attest C19 | `0x45c628c75e95b10049dd8b9ac57b62e108078de1ea4fe8856e8e035d2f146e29` / `0x13b910dc78fef93109efe9727a817bb88613bf470cef867e3c577708d1cde4e6` | NO_MATCH `BODY_DIFFERS`, both |
| L3 attest C28 | `0x913dfbb93c1db160938470086f7924ab41e4b2ad574d11d4d8bd602d5c0b2c36` / `0xd18b69cd65c03a2e4baa477a3bec63661e61254413ab599ef81d96e775aabc56` | NO_MATCH `BODY_DIFFERS`, both |
| L3 attest an address with no contract (`0x…dEaD`) | `0x5baa4448c9b5e6f781fafb34be510f4f9d9d3d4973d57c513aea31b12ca7ca46` | NOT_FOUND |
| L4 deploy `patch_bounty.py` (pinned to the canonical digest of `demo_target_v2.py`, `9411e19d…94a7`) → `0x53CcDBc039B273d51211a59B3cDf7EAB262666FA` | `0xc8b1d5a98de835e55e0ff3cf2b5b9d76ca0a6156c98da1f392acc4b40adb7776` | accepted |
| L4 `claim()` before the upgrade | `0xe3b75c211b6690f6a2ed0c46791b118303e7b32dbadac67dddffcc77edf2ad76` | not paid (on-chain digest is v1's) |
| L4 deployer-signed `sim_upgradeContractCode` to v2 | `0xc8ade93b9cca0918a7358cfc31ac56e8e808a19cd50f8a221d6eef49bdaacc6f` | finalized, leader-only |
| L4 command line after the upgrade | (reads) | v1: NO_MATCH, `deploy_code: CHANGED`; v2: EXACT, `deploy_code: CHANGED` |
| L4 `claim()` after the upgrade | `0x5812abc845127bb2f76945c471b6cd88c17636f9abcfb7d62fd5a4534e964a24` | paid |
| Extra (not pre-registered): attest C01 again after the upgrade | `0xe8f73637850561db81db5651a52f337fbcfa132afb373c0b28c9b39aeca53222` | NO_MATCH `BODY_DIFFERS` |

Run 1 (the first attempt, [data/live/run1_live_run.json](data/live/run1_live_run.json), 18 transactions, all accepted or finalized) met every L1–L3 expectation as well. Its L4 failed: the bounty contract lower-cased the target address, so every validator got "not found" and the bounty never paid. See deviation D3.

## Deviations from the pre-registration

- **D1 (before the first run).** The `INTROSPECTION` rule was extended to words inside f-strings so all Python versions agree (SPEC amendment A1, commit `6e403aa`). In the same commit the case generator's literal Unicode characters were replaced with `\u` escapes; the generated case files are byte-identical.
- **D2 (after the first graded run).** C03's expectation was wrong (see Results). It is kept and scored as a miss. C03b was added afterwards, clearly marked post-hoc, in `cases/posthoc_expected.json`.
- **D3 (after live run 1).** The tool and both contracts now send addresses in checksum form (SPEC amendment A2). Run 1's data and the code it actually deployed are kept in [data/live/](data/live/) (`run1_deployed/`). Live run 2 is the scored run; it used the committed contracts unchanged.
- **D4 (declared up front in PREREG.md).** Backlog item 21 described a Sourcify-based checker for EVM addresses with a 30-address gold set. This build answers the question for GenLayer Intelligent Contracts instead; no Sourcify work was done.

## Limitations

- **One node, one moment.** The command line trusts the RPC it is pointed at, and reads the contract's *accepted* state; a later appeal could change it. Studio's `gen_getContractCode` takes no block or state argument, so a verdict cannot be pinned to a past state. The Intelligent Contract version spreads trust across the validators, but on Studionet they all ask the same Studio endpoint.
- **EQUIVALENT is "same syntax tree apart from line numbers".** A contract that prints a traceback, or reads its own source or line numbers in a way the `INTROSPECTION` word list does not catch (for example `getattr` with a built string), can behave differently between two EQUIVALENT files. When byte identity matters, require EXACT.
- **No Unicode folding.** Python folds some identifiers (NFKC), so a fullwidth letter and its ASCII form are the same name to Python. glsourcify calls them different, on purpose.
- **Refusal labels depend on the Python version.** On 3.11 a file may be refused as `SYNTAX` where 3.12+ says `TOKENIZE`, which changes the reason text and the `verdict_sha256`, not the match result. CPython 3.13, which GenVM ships, is the reference.
- **Zip contracts are tested offline only.** Live deploys were single-file. Python's zip reader and GenVM's Rust zip reader may disagree on hostile archives; zips with leading bytes are refused, but other parser differences were not studied.
- **The deploy transaction must be supplied.** Studio's RPC has no "which transaction created this address" lookup in the pinned code, so glsourcify cannot find it alone.
- **Clarke is untested.** It is not known whether Clarke nodes expose `gen_getContractCode`, or whether a production chain allows code upgrades the way Studio does.
- **Pinned sources are older than today.** genvm `abb71bf` (25 Jun 2026) and genlayer-studio `c940729` (23 Jul 2026) were the newest commits fetched. The live Studionet behaviour matched them in every respect tested.
- **The control cases are written by the same team that wrote the tool.** S2's mutation fuzz with an independent oracle is the check against that bias; the 49 hand-written cases are illustrations, not proof.

## Reproduce

```bash
python3 -I verify.py                                   # everything below, from recorded data, offline
python3 -I scripts/make_cases.py                       # regenerate the 49 control files (byte-identical)
python3 -I scripts/run_controls.py                     # S1
# S2/S3 need the five repos at the pinned commits in PREREG.md, in one directory:
python3.13 -I scripts/corpus_fuzz.py --repos DIR --out data/corpus_fuzz_py3.13.json
python3.11 -I scripts/crossversion.py --repos DIR --out data/crossversion_py3.11.json   # and 3.12, 3.13, then --compare
# S4 and the live run need genlayer-py 0.19.2 (wheel sha256 in PREREG.md) in a venv:
venv/bin/python -I scripts/calldata_diff.py --out data/calldata_diff.json
venv/bin/python -I scripts/keccak_check.py
venv/bin/python -I scripts/live_demo.py --out data/live/live_run.json   # new test key role "glsourcify-deployer"
python3 -I scripts/build_contracts.py                  # re-copy the canonicaliser into the contracts
python3 -I scripts/make_manifest.py
```

## Files

| Path | What |
|:--|:--|
| `SPEC.md`, `PREREG.md` | the rule and the success criteria, committed before the tool ran |
| `glsourcify/` | the library and command line (`canon.py`, `calldata.py`, `keccak.py`, `core.py`, `__main__.py`) |
| `contracts/` | the registry, the bounty, and the demo contract with its patched version |
| `cases/` | the 49 pre-registered control files and expected verdicts, plus the post-hoc C03b |
| `scripts/` | case generator, S1–S5 runners, contract builder, manifest writer |
| `data/` | every recorded result; `data/live/` holds both live runs, their console logs and the run-1 deployed code. Corpus files are identified by repository and the first 16 hex digits of their SHA-256. |
| `verify.py` | re-proves all of the above |
| `MANIFEST.sha256` | SHA-256 of every file in the folder |
