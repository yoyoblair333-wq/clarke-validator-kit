# glnetdiff: pre-registered specification

Written and committed on 5 Dec 2026 **before any glnetdiff code existed or ran.** The commit
that adds this file is the pre-registration. Later changes to this file are listed in the
"Amendments" section at the end, each with its reason; nothing above that section is edited
after the pre-registration commit.

Inputs are pinned in `sources.lock.json` (genlayer-networks `f1f0c92`, genlayer-py `38dc2be`,
genlayer-js `v2` @ `87ddb68` and `feat/testnet-clarke` @ `544b460`,
genlayer-consensus-governance `7267ca9`, genlayer-docs `264e880`).

## 1. What a "network book" is

For one deployment `D` (a folder of genlayer-networks, for example `clarke`), glnetdiff builds
one normalized record from these sources, each tagged with repository, commit and file path:

| Part | Source | Normalized form |
| --- | --- | --- |
| Index entry | `index.json`, entry with `name == D` | the fields `network`, `set`, `book`, `abi`, `addressManager`, `consensusCommit` |
| Release commit | `D/COMMIT` | 40-hex string |
| Book | `D/testnet_deployments.json`, key `[network][set]` | map `key -> address`, address lower-cased for comparison, original spelling kept |
| ABI artifacts | every `D/abi/**/*.json` | map `contractName -> {sourceName, entries, runtime_code_hash}` |
| README parameters | `D/README.md`, the two-column table under `## Parameters` | map `parameter -> value` (whitespace collapsed) |
| README key addresses | `D/README.md`, the table under `## Key addresses` | map `label -> address` |
| README commitment | `D/README.md`, text "manifest commitment `0x…`" | 32-byte hex |

### 1.1 ABI entry identity (the "semantic" in semantic diff)

- **Kinds:** `function`, `event`, `error`, `constructor`, `fallback`, `receive`.
- **Canonical type:** a `tuple` input or output is expanded to `(t1,t2,…)` recursively, keeping
  any array suffix (`tuple[]` becomes `(…)[]`). `internalType` is ignored.
- **Identity key:** `kind:name(canonical input types)`. For a function this is the selector
  preimage; for an event, the topic-0 preimage; for an error, the error selector preimage.
  `constructor`, `fallback` and `receive` have the identity `kind` (constructor plus its input types).
- **Attributes compared under one identity:** function `stateMutability` and canonical output
  types; event `anonymous` flag and the per-input `indexed` vector.
- **Cosmetic only (counted, never a semantic change, never drift):** parameter names, output
  names, `internalType`, entry order inside the ABI array, key order and whitespace in JSON,
  address letter case (EIP-55 checksum case).
- **Runtime code hash:** sha256 of `deployedBytecode` after stripping the trailing CBOR metadata
  (the last two bytes give its length). Reported as informational `artifact.code_changed`; it is
  not part of the API diff, because unlinked library placeholders and compiler settings can move
  it without an interface change.

## 2. Pre-registered change categories (deployment A to deployment B)

| Code | Category | Meaning |
| --- | --- | --- |
| B1 | `book.key_added` | key in B's book, not in A's |
| B2 | `book.key_removed` | key in A's book, not in B's |
| B3 | `book.key_repointed` | key in both, address differs (case-insensitive) |
| B4 | `book.key_unchanged` | key in both, same address (counted and listed in JSON, not in the Markdown changelog) |
| B5 | `book.alias_added` / `book.alias_removed` | a set of two or more keys sharing one address exists in one book and not the other |
| X1 | `artifact.added` | contractName only in B |
| X2 | `artifact.removed` | contractName only in A |
| X3 | `artifact.moved` | same contractName, different sourceName |
| X4 | `artifact.code_changed` | informational, see 1.1 |
| E1 | `entry.added` | identity key only in B's artifact |
| E2 | `entry.removed` | identity key only in A's artifact |
| E3 | `entry.signature_changed` | within one artifact and one kind and name, exactly one identity removed and exactly one added: reported as one change instead of E1 + E2. With more than one on either side (overloads), they stay E1/E2. |
| E4 | `function.mutability_changed` | same identity, different `stateMutability` |
| E5 | `function.outputs_changed` | same identity, different canonical output types |
| E6 | `event.indexing_changed` | same identity, different `indexed` vector or `anonymous` flag |
| P1 | `param.added` / `param.removed` / `param.changed` | README parameter table row |
| I1 | `index.changed` | an index field (1, first row) differs; `book`/`abi`/name-bearing fields that only differ by the deployment folder name are not reported |

Every reported item carries, for each side that has it, `{repo, commit, path}` and, where one
exists, a JSON pointer or line number.

## 3. Pre-registered cross-source consistency checks

Each finding is `DRIFT` (glnetdiff exits non-zero) or `NOTE` (informational, exit status
unaffected). Findings are stated neutrally: what each source says, and where.

**Deployment mapping (fixed here):** `testnet_clarke` (genlayer-py) and `testnetClarke`
(genlayer-js) map to `clarke`. `testnet_bradbury` and `testnetBradbury` map to
`bradbury-phase-3` (genlayer-docs `networks.mdx` names Bradbury Phase 3 as the Bradbury
deployment). The governance proof-of-concept maps to `clarke`, the only book with a governance stack.

**Preset role to book key (fixed here):** `consensusMain -> ConsensusMain`,
`consensusData -> ConsensusData`, `staking -> Staking`, `feeManager -> FeeManager`,
`roundsStorage -> RoundsStorage`, `appeals -> Appeals`.

**Effective deployed ABI of book key K (fixed here):** the artifact whose contractName is `K`;
else `K` without a trailing `Implementation`; else an artifact named after another key with the
same address. Exception: `Staking` is the union of artifacts `Staking`, `IGenLayerStaking` and
every artifact whose sourceName is under `contracts/staking/` (the facets).
Governance POC files map by file name to the artifact of the same contractName, with
`ValidatorWallet -> ValidatorWalletBlueprint` and `Staking` as above.

| Code | Check | Level |
| --- | --- | --- |
| C1 | SDK preset contract address equals the mapped book key's address | DRIFT if not; the finding also names every (deployment, key) that does hold the preset address |
| C2 | every SDK preset ABI entry exists in the effective deployed ABI with the same identity, mutability, outputs and indexing | DRIFT per missing or differing entry |
| C3 | SDK preset chain id, RPC URL and explorer URL equal the genlayer-docs `networks.mdx` values for that network (URLs compared without a trailing slash) | DRIFT |
| C4 | genlayer-docs AddressManager (`networks.mdx` table and verify sentence, `setup-guide.mdx` `consensusaddress`) and `chainid` equal the book / chain id 4221 | DRIFT |
| C5 | genlayer-docs protocol manifest: `registry` equals the book's AddressManager; every entry `key -> addr` matches the book (key present with a different address = DRIFT; address absent from the whole book = DRIFT; key absent but address present under another key = NOTE); `commitment` equals the README commitment | as stated |
| C6 | README key-address table equals the book (labels split on ` / `, parenthetical text dropped) | DRIFT on different address; NOTE when the label is not a book key |
| C7 | `index.json` `addressManager` equals the book's `AddressManager`; `consensusCommit` equals `COMMIT` | DRIFT |
| C8 | governance POC vendored ABIs are subsets of the Clarke effective ABI (as C2); its default `addressManager` in `src/config/chain.ts` is checked against every book | DRIFT for non-subset entries; NOTE naming which deployment the default AddressManager belongs to |
| C9 | text claims that Clarke "runs" or is a deployment "of the Bradbury Phase 3 contracts" / shares their ABIs (regex `Bradbury Phase 3 contracts`), found in preset source comments and docs: for each preset role, compare the Phase 3 and Clarke effective ABIs and state for which roles the claim holds | NOTE |
| C10 | every address literal in the inputs above has a valid EIP-55 checksum when it is mixed-case | NOTE |
| C11 | book key whose effective ABI cannot be resolved | NOTE |

## 4. Pre-registered success tests

1. **Planted changes (golden fixture).** A hand-built pair of fixture deployments with exactly
   20 planted changes: entry added (function, event, error), entry removed (function, event,
   error), signature changed (2), mutability changed, outputs changed, event indexing changed,
   artifact added, artifact removed, book key added, book key removed, book key re-pointed (2),
   README parameter changed, plus one non-subset narrow preset ABI entry and one preset address
   mismatch. Pass: 20 of 20 reported with the right category, 0 false positives. The fixture also
   contains cosmetic-only edits (parameter rename, entry reorder, address case change, JSON
   reformatting, `internalType` change) that must produce **zero** reports.
2. **Negative controls.** Each of at least 8 single mutations applied to a copy of the real
   Clarke book makes the matching check fire exactly once; the unmutated copy produces none of
   those findings.
3. **Real pair spot check.** On `bradbury-phase-3 -> clarke`, 30 reported changes drawn with
   `random.Random(19)` from the full list are re-checked by an independent reader in `verify.py`
   that reads the raw JSON directly and shares no code with the normalizer. Pass: 30 of 30.
4. **Runtime.** The full real run finishes in under 10 s on the sandbox.

## 5. Expectations recorded before the first run

From directory listings and the backlog pre-checks only (no tool output):

- ABI artifact counts are 89 (Phase 3) and 108 (Clarke). X1 should include the governance stack;
  X2 should include `MockOrbitInflationEscrow` (README: test only, Phase 3).
- B1 should include `*ProxyAdmin` keys and the governance keys.
- C9 is expected to fire on the genlayer-py and genlayer-js Clarke preset comments and on
  `networks.mdx`; no expectation is recorded on which roles the claim holds for.
- No expectation is recorded for C1, C2, C5, C8.

## 6. Live mode (optional, not run here)

`glnetdiff live --rpc URL --deployment clarke` reads `eth_chainId`, the AddressManager's
`manifestCommitment()` and `getAddress(key)` for each manifest key, and `eth_getCode` for every
book address, and reports any difference from the book. The chain RPC is not reachable from the
build sandbox, so live mode is **untested here**; it is offered for an operator to run on a
validator host.

## Amendments

(none yet)

### A1 (5 Dec 2026, after the first real run): report context only

Findings from C2 and C8 for a missing ABI entry now also list which other artifacts of the same
deployment contain that entry (for example `Queues`). The address lookup used by C1, C5, C6 and
C8 now covers every book listed in `index.json`, as section 3 already required for C8 ("checked
against every book"); the first draft looked only in the two compared books. No check, level or
category changed.

### A2 (5 Dec 2026): fixture construction error, tool unchanged

The first run of the planted fixture reported 20 of 20 planted changes plus one extra item,
`index.changed consensusCommit`. The cause was the fixture generator: it gave the two fixture
deployments different release commits, which is a real index change that had not been planted
on purpose. The generator now gives both the same commit. The tool was not changed.

### A3 (5 Dec 2026): supplementary check, not pre-registered

Besides the pre-registered 30-item sample, `verify.py` also re-checks **every** reported change
(274) with the independent reader. Its first run flagged one item (`param.changed Governance`);
the fault was in the independent reader, which read the `Governance` row of the README's
key-address table instead of the parameter table. The reader now reads only the `## Parameters`
section; 274 of 274 then agree. The pre-registered 30-item sample contained no `param.*` item
and passed before and after the fix.
