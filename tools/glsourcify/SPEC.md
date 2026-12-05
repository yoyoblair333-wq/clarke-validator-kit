# glsourcify specification, version 1 (pre-registered)

Written and committed before the tool was run on any test case. If the code and this file disagree, this file is the reference and the disagreement is a bug.

## 1. The question

A GenLayer Intelligent Contract is deployed as source, not as compiled bytecode. The bytes a deployer sends in a deploy transaction are stored at the contract address, and the node returns them unchanged through `gen_getContractCode` (base64). So, unlike an EVM chain, there is no compiler step to reproduce. The real questions are:

1. **Verified:** is the code at this address the code someone claims it is (a file in a repository at a commit, an audited file, a file shown in an explorer)?
2. **Matches:** if the bytes are not identical, are the two still the same program?
3. **Same deployment:** were the constructor arguments the ones claimed, and is the code still the code that was deployed?

## 2. Inputs

- `onchain`: the bytes returned by `gen_getContractCode(address)` (base64-decoded). On Studio this is the code in the contract's **accepted** state (genlayer-studio `c940729`, `backend/database_handler/contract_snapshot.py`, `extract_deployed_code_b64`).
- `claimed`: the bytes of the claimed source.
- optional `deploy_tx`: a transaction hash the claimant says deployed the contract.
- optional `constructor`: the claimed constructor arguments as typed JSON (section 6).

## 3. Reference interpreter

The reference is CPython 3.13, the interpreter GenVM ships (genvm `abb71bf`, `runners/cpython/default.nix`). The tool also runs on 3.11 and 3.12; PREREG.md tests whether digests agree across the three.

## 3a. Kinds of code

GenVM accepts three code formats (genvm `abb71bf`, `executor/src/runners/parse.rs`), tried in this order. glsourcify classifies the same way:

| Kind | Rule | Canonical form available? |
|:--|:--|:--|
| `zip` | bytes start with `PK\x03\x04` and Python's `zipfile` opens them | yes (section 5) |
| `wasm` | bytes start with `\x00asm` | no, exact match only (refusal code `WASM`) |
| `text` | anything else | yes for Python runner text (section 4) |

## 4. Canonical form of a text contract (`glsourcify-canon/1`)

### 4.1 Refusals

The canonical form is refused (the file can then only match byte-for-byte) when any of these holds. Each refusal has a code.

| Code | Condition | Why |
|:--|:--|:--|
| `NOT_UTF8` | strict UTF-8 decoding fails | GenVM rejects non-UTF-8 text (`not_utf8_text`) |
| `BOM` | text starts with U+FEFF | GenVM then finds no runner comment; deploys differ in behaviour |
| `NUL` | text contains U+0000 | not valid Python source |
| `LONE_CR` | a `\r` not followed by `\n` | Python and GenVM's header reader split lines differently |
| `FORMFEED_VT` | text contains `\f` or `\v` | form feed resets Python's indentation column |
| `INVISIBLE` | text contains any of: U+200B–U+200F, U+202A–U+202E, U+2060–U+2064, U+2066–U+2069, U+061C, U+180E, U+00AD, U+FEFF (after position 0), U+2028, U+2029 | bidirectional and invisible characters can make code display differently from what runs ("Trojan Source") |
| `NO_PY_HEADER` | the text does not start with `#` | GenVM needs a runner comment; `//` and `--` headers are not Python |
| `TOKENIZE` | Python's `tokenize` raises, or yields `ERRORTOKEN` | |
| `SYNTAX` | `compile(text, "<contract>", "exec", dont_inherit=True)` raises | for example inconsistent tabs (`TabError`) |
| `INTROSPECTION` | a `NAME` token outside f-strings, or any word inside an f-string literal, is one of: `__file__`, `__loader__`, `__spec__`, `__code__`, `__traceback__`, `inspect`, `getsource`, `getsourcelines`, `linecache`, `traceback`, `_getframe`, `f_lineno`, `f_code`, `co_firstlineno`, `co_lines`, `co_positions`, `co_linetable`, `co_lnotab`, `tb_lineno`, `open`, `importlib`, `pkgutil`, `get_data` | the program might read its own text or line numbers, so layout could change behaviour. This is a tripwire, not a proof (section 9). |

### 4.2 Steps

1. Decode as UTF-8 (strict). Replace every `\r\n` with `\n`. (CPython's `compile` makes the same replacement inside string literals, and GenVM's header reader uses Rust's `str::lines`, which drops a `\r` before `\n`.)
2. **Header.** Split on `\n`. The header is the longest run of lines from the top that start with `#`. This is exactly the text GenVM reads as the version line and runner JSON (`code_to_archive_from_text`). Header lines are kept **verbatim**: a header that differs in any character, including spaces inside the JSON, does not match.
3. **Body.** Tokenize the whole text with `tokenize.generate_tokens`. Drop `COMMENT`, `NL`, `ENCODING` and `ENDMARKER`. Emit one line per remaining token:
   - `NEWLINE` → `N`; `INDENT` → `I`; `DEDENT` → `D` (the whitespace of an indent is not kept, only the structure)
   - `NAME` → `n ` + JSON string of the token text (no Unicode normalisation)
   - `NUMBER` → `u ` + JSON string of the token text
   - `OP` → `o ` + JSON string of the token text
   - `STRING` → `s ` + JSON string of the token text, after `\r\n` → `\n`
   - An f-string (Python 3.12+: from `FSTRING_START` to its matching `FSTRING_END`, nesting counted; Python 3.11: one `STRING` token) → `s ` + JSON string of its exact source slice. So f-strings compare verbatim on every Python version.
   JSON strings use `json.dumps(x, ensure_ascii=True)`.
4. The canonical document is:
   ```
   glsourcify-canon/1
   kind text
   header <number of header lines>
   h <JSON string of header line>      (one per header line)
   body
   <token lines>
   ```
   Each line ends with `\n`. `canon_sha256` is the SHA-256 of this document in UTF-8.

### 4.3 What the canonical form ignores, and what it keeps

Ignored (layout): comments after the header, blank lines, trailing spaces, line breaks inside brackets, `\` continuations, the width and characters of indentation (spaces, tabs) where Python accepts it, `\r\n` versus `\n`, and a missing final newline.

Kept exactly: the header, every name, number, operator and string literal (including docstrings, quote style, prefixes and f-string contents), statement boundaries and block structure.

Claim of soundness: two text files that both pass section 4.1 and have equal canonical documents produce the same Python abstract syntax tree, apart from source positions (line and column numbers), and the same GenVM header. This is tested against an independent oracle (`ast.dump(..., include_attributes=False)` plus the header) in PREREG.md, not assumed.

## 5. Canonical form of a zip contract

GenVM reads a zip as a map from entry name to stored bytes, refuses compressed entries and refuses duplicate names (genvm `abb71bf`, `executor/src/runners/ustar.rs`, `from_zip`). Refusals: `ZIP_BAD` (Python cannot open it), `ZIP_COMPRESSED`, `ZIP_DUPLICATE`. A zip with bytes in front of its first entry does not start with `PK\x03\x04`, so it is classed as `text`; ordinary zip headers contain NUL bytes (the high byte of the two-byte version field is 0), so its text form is refused with `NUL` and it can only match byte-for-byte. (GenVM's zip reader might accept such a file as a zip; refusing it closes that parser gap.) Otherwise the canonical document is `glsourcify-canon/1`, `kind zip`, `entries <n>`, then one line `f <JSON name> <sha256 of entry bytes>` per entry in sorted name order. Timestamps, entry order, comments and other zip metadata are ignored. Entry contents compare byte-for-byte.

## 6. Constructor arguments

The deploy transaction's `data.calldata` (base64) is GenLayer calldata (genlayer-py `38dc2be`, `genlayer_py/abi/calldata/`). glsourcify decodes it with its own standard-library decoder into typed JSON:

- null, true, false, integers and strings are plain JSON;
- bytes are `{"$bytes": "<lowercase hex>"}`;
- addresses are `{"$address": "0x<lowercase hex>"}`;
- arrays are lists; maps are objects.

The deploy calldata is a map with `args` (list) and optionally `kwargs` (map). A missing `args` is read as `[]` and a missing `kwargs` as `{}`. The claimed constructor is the same typed JSON. They match when their canonical JSON (`sort_keys=True`, `separators=(",", ":")`, addresses lowercased) is equal. Types are strict: `"100"` is not `100`, and an address is not its hex string.

## 7. The deploy-transaction check

When `deploy_tx` is given, glsourcify reads it with `eth_getTransactionByHash` and requires `type == 1` (deploy) and `to_address` equal to the address (case-insensitive). It reports:

- `deploy_code`: `SAME` if the SHA-256 of the deploy transaction's `data.contract_code` equals that of the current code, `CHANGED` otherwise. Studio lets a deployer replace a contract's code later (`sim_upgradeContractCode`, a signed, leader-only transaction), so `CHANGED` is possible on Studionet.
- `constructor`: `MATCH`, `NO_MATCH` or `NOT_CHECKED`.

## 8. The verdict

```
source_match = EXACT       if sha256(onchain) == sha256(claimed)
             = EQUIVALENT  else if both canonical forms exist and canon_sha256 values are equal
             = NO_MATCH    otherwise
             (NOT_FOUND    if the node reports no contract code at the address)
verified     = source_match in {EXACT, EQUIVALENT} and constructor != NO_MATCH
```

A `NO_MATCH` carries reasons, in this fixed order: `KIND_DIFFERS`, `REFUSED_ONCHAIN:<codes>`, `REFUSED_CLAIMED:<codes>` (codes sorted and joined with `,`), `HEADER_DIFFERS`, `BODY_DIFFERS`, `ENTRIES_DIFFER`. Warnings never change the verdict: `NON_ASCII_IDENTIFIER` (a `NAME` token outside ASCII, in either file) and `INVISIBLE_ONCHAIN` (an `INVISIBLE` character in the on-chain code, reported even on an `EXACT` match so a viewer can escape it).

The verdict is a JSON object with fixed keys. `verdict_sha256` is the SHA-256 of its canonical JSON (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=True`), with the `verdict_sha256` field itself left out. It contains no timestamps, so anyone who reads the same code and the same claim gets the same digest.

A consumer that needs byte identity (for example to show "this exact file") should require `EXACT`. `EQUIVALENT` says "same program, laid out differently".

## 9. Threat model

| Threat | Handled by |
|:--|:--|
| Layout-only edits hiding nothing (CRLF, indentation width, comments, blank lines) | canonical form → `EQUIVALENT` |
| Changed runner or version pin in the header | header compared verbatim → `NO_MATCH` |
| Look-alike Unicode in names or strings | no Unicode normalisation → `NO_MATCH`, plus `NON_ASCII_IDENTIFIER` |
| Bidirectional or invisible characters | `INVISIBLE` refusal; warning on exact match |
| Import changes (added, removed, reordered, star versus named) | token stream differs → `NO_MATCH` |
| Docstring or string-literal edits | strings kept verbatim → `NO_MATCH` |
| Swapped or retyped constructor arguments | typed calldata comparison → `constructor: NO_MATCH` |
| Code replaced after deployment | deploy-transaction check → `deploy_code: CHANGED` |
| Zip re-packing (timestamps, order) | entry map → `EQUIVALENT`; changed entry → `NO_MATCH` |
| A program that reads its own text or line numbers | `INTROSPECTION` tripwire; only `EXACT` is a full guarantee |
| A node that lies about the code | out of scope for the CLI (it trusts one RPC); the Intelligent Contract has each validator fetch independently and agree by strict equality |

Known, accepted false negatives (the tool says `NO_MATCH` though Python would treat the files the same): quote style, redundant parentheses, `1000` versus `1_000`, spacing inside f-strings, header JSON spacing, identifiers that differ only by NFKC normalisation, and `;` versus a new line.

## 10. Consensus use

The Intelligent Contract version (`contracts/source_registry.py`) runs sections 3–5 and 8 inside a non-deterministic block. Each validator fetches `gen_getContractCode` itself over `gl.nondet.web.post` and computes the result tuple `(source_match, onchain sha256, onchain canon_sha256, claimed canon_sha256, reasons)`. Validators agree by `gl.eq_principle.strict_eq` on that tuple. The canonicalisation code in the contract is a byte-for-byte copy of `glsourcify/canon.py` (checked by `verify.py`).

## Amendments after pre-registration

Each is also listed under "Deviations" in the README.

- **A1 (before the first run, commit `6e403aa`).** The `INTROSPECTION` rule also looks at every word inside an f-string literal, so Python 3.11 (one token per f-string) and 3.12+ (split f-strings) refuse the same files.
- **A2 (after live run 1).** Addresses are converted to EIP-55 checksum form before `gen_getContractCode` is called (the CLI with its own Keccak-256 in `glsourcify/keccak.py`; the contracts with `Address(x).as_hex`). Studio matches the address case-sensitively and reports a lower-case address as "not found". The verdict still records the address in lower case.
- **A3 (gap in section 7, filled in the code).** If `deploy_tx` is not a deploy (`type != 1`) of this address, `deploy_code` is `NOT_A_DEPLOY_OF_THIS_ADDRESS` and a claimed constructor is `NO_MATCH`.
