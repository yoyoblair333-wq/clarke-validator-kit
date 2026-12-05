# glsourcify pre-registration

Committed together with [SPEC.md](SPEC.md), the control files in [cases/](cases/) and the expected verdicts in [cases/expected.json](cases/expected.json), **before the tool was run on any of them**. Results are reported against this file as written. Any later change is logged under "Deviations" in the README with its reason.

## Pinned sources

| Repository | Commit | Used for |
|:--|:--|:--|
| genlayerlabs/genvm | `abb71bf891695b737e6a4f5211f4740a3b25543d` | code formats (`executor/src/runners/parse.rs`, `ustar.rs`), Python version |
| genlayerlabs/genlayer-studio | `c94072951e483510329670aa427fba3fa6944f45` | `gen_getContractCode`, `sim_upgradeContractCode` |
| genlayerlabs/genlayer-py | `38dc2bec7d739f546f25a9b9d31959dc5c61b435` | calldata format; wheel 0.19.2 (sha256 `f614fe2396ae43f7ed6cbb67e7a5d98ff319a8d71db09f7bdd274593e6ac26d6`) sends the live transactions |
| genlayerlabs/genlayer-docs | `264e880c4b432e29166db62d8d6d6266b65ebfd5` | `gl.nondet.web`, equivalence principle |
| genlayerlabs/genlayer-js | `1b7f50a3a3f2963ea857941b0fb386081dd5c326` | corpus only |

## Pilot (excluded from scoring)

One feasibility transaction was run on Studionet before this file was written, to learn whether the idea can work at all: a throwaway contract (`0xf8aB917788448d7d19546DeA4a0868E79bA3e71c`, deploy tx `0x4bb049d1260f5f28ae1e1c42a0aefcf09d9111aad19a6d0e2caab09805605a8d`) fetched `gen_getContractCode` for another contract from inside `gl.nondet.web.post`, ran `tokenize` and `hashlib` inside GenVM and agreed by `strict_eq` (tx `0xc9a72e2c0f11237fb9282c470112002b6d51f4397db5e86d4ac7ca8f984ba862`, `MAJORITY_AGREE`). The SHA-256 it returned equals the local file's. Read-only RPC checks also showed that `gen_getContractCode` returns the deployed file byte-for-byte and that the deploy transaction carries `data.contract_code` and `data.calldata`.

## Deviation from the backlog entry, declared up front

Backlog item 21 described reading Sourcify's API for EVM addresses, with a 30-address gold set. This build answers the brief it was given instead: the same question for **GenLayer Intelligent Contracts**, whose code is stored on chain as source. The Sourcify gold set is not built. That is listed as a limitation, not scored.

## Success criteria

### S1. Control cases (offline)

The 49 cases in `cases/expected.json`. A case passes when `source_match` equals the expected value, every expected reason is a prefix of some reported reason, and every expected warning is reported. **Pass: 49 / 49.**

### S2. Soundness and completeness on a real corpus (offline)

Corpus: every `.py` file in the five pinned repositories whose first line starts with `# {` or `# v` and that compiles under CPython 3.13. For each file, with a fixed seed per file:

- **20 layout mutants**, each one of: `\r\n` line endings; re-indentation of logical lines to width 1, 2, 3 or 8 spaces or to tabs; a comment line inserted after a random logical line; trailing spaces after random logical lines; blank lines after random logical lines; final newline removed.
- **20 token mutants**, each one of: a `NAME` gets `_x` appended; a `NUMBER` changes; one character is added inside a `STRING`; an `OP` is swapped with another operator of the same arity from a fixed list; one logical line is deleted. Mutants that no longer compile are dropped and counted.

The independent oracle says two files are the same program when their headers (section 4.2 step 2) are equal and `ast.dump(ast.parse(x), include_attributes=False)` is equal.

- **S2a soundness:** the number of pairs where glsourcify says `EXACT` or `EQUIVALENT` and the oracle says different. **Pass: 0.**
- **S2b completeness:** among layout mutants that the oracle calls the same and whose original is not refused, the share glsourcify calls `EQUIVALENT`. **Pass: at least 99%.** Mutants whose original is refused (for example `INTROSPECTION`) are counted and listed, not scored.
- **S2c:** token mutants that change the AST are all `NO_MATCH`. This is S2a restated for that class and is reported separately.

### S3. Same digest on every Python version (offline)

For every corpus file and every control file, `canon_sha256` (or the refusal set) is computed under CPython 3.11, 3.12 and 3.13. **Pass: identical on all three for every file that no version refuses.** Files that one version refuses and another does not (expected: newer syntax that 3.11 cannot compile) are listed. 3.13 is the reference.

### S4. Calldata decoder (offline)

5,000 random values (seeded; nested lists and maps up to depth 4, integers from −2^300 to 2^300, strings with non-ASCII text, bytes, null, booleans, addresses) are encoded with genlayer-py 0.19.2 and decoded with glsourcify's standard-library decoder. **Pass: 5,000 / 5,000 round-trip equal.**

### S5. Live on Studionet

L1. Deploy `contracts/demo_target.py` with constructor arguments `[<deployer address as a checksummed hex string>, "glsourcify demo", 1000]`.

L2. The CLI on the live address, with the deploy transaction:

| Claim | Expected `source_match` | Expected reason |
|:--|:--|:--|
| `demo_target.py` (C01) | `EXACT` | |
| C02 (CRLF) | `EQUIVALENT` | |
| C11 (pin changed) | `NO_MATCH` | `HEADER_DIFFERS` |
| C19 (Cyrillic a) | `NO_MATCH` | `BODY_DIFFERS` |
| C28 (`>` → `>=`) | `NO_MATCH` | `BODY_DIFFERS` |

and `deploy_code = SAME` for all five. Constructor claims against the same deploy transaction:

| Id | Claimed constructor | Expected |
|:--|:--|:--|
| K1 | `[owner, "glsourcify demo", 1000]` (as deployed) | `MATCH` |
| K2 | `["glsourcify demo", owner, 1000]` (swapped) | `NO_MATCH` |
| K3 | `[owner, "glsourcify demo", "1000"]` (string for int) | `NO_MATCH` |
| K4 | `[{"$address": owner}, "glsourcify demo", 1000]` (typed address; deployed as a string) | `NO_MATCH` |
| K5 | `[owner, "glsourcify demo", 1000, 0]` (extra argument) | `NO_MATCH` |
| K6 | `{"kwargs": {"owner": owner, "label": "glsourcify demo", "limit": 1000}}` | `NO_MATCH` |
| K7 | `[owner lowercased, "glsourcify demo", 1000]` (a string, so case counts) | `NO_MATCH` |
| K8 | `[owner, "glsourcify demo", 1001]` | `NO_MATCH` |

L3. Deploy `contracts/source_registry.py`. Call `attest(address, claimed_source)` twice each for C01, C02, C11, C19 and C28 against the live demo address (10 transactions), and once for an address with no contract (expected `NOT_FOUND`). **Pass:** every transaction reaches consensus (`MAJORITY_AGREE`, status `ACCEPTED` or `FINALIZED`); every stored record equals the CLI's tuple for the same claim (same `source_match`, on-chain SHA-256, both canonical digests and reasons); the two runs of each claim are identical.

L4. Deploy `contracts/patch_bounty.py` pinned to the canonical digest of `contracts/demo_target_v2.py` for the demo address. `claim()` before the upgrade: **not paid** (`NO_MATCH`). Then the deployer replaces the code with `demo_target_v2.py` through `sim_upgradeContractCode` (deployer-signed). After that: CLI with `demo_target.py` → `NO_MATCH`, `deploy_code = CHANGED`; CLI with `demo_target_v2.py` → `EXACT`, `deploy_code = CHANGED`; `claim()` → **paid** (bookkeeping only, no funds move). If Studionet refuses the upgrade, L4's upgrade half is reported as not run, with the error.

**Consensus pass for S5 overall:** at least 95% of all `attest` and `claim` transactions reach consensus, and 0 records disagree with the CLI.

### S6. verify.py

`python3 -I verify.py` (standard library only) re-runs S1 from the files, checks the embedded canonicaliser in each contract is byte-identical to `glsourcify/canon.py`, recomputes the digests in the live records from the recorded code, checks S2–S5 summaries against their data files, checks `MANIFEST.sha256`, and runs negative controls that must fail (a tampered record, a tampered expected verdict, a tampered manifest line). **Pass: every check passes and every negative control is caught.**

## Not scored (reported only)

- Whether `gen_getContractSchemaForCode(claimed)` equals `gen_getContractSchema(address)` for each live claim. It is computed by one node, so it is corroboration, not proof.
- Wall time per check.
