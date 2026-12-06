# GenLayer JSON-RPC as OpenRPC

Machine-readable specs of the two GenLayer JSON-RPC surfaces, checked against the docs' own examples, both SDKs, and a live studionet:

| File | What it is |
|---|---|
| `genlayer-node.openrpc.json` | OpenRPC 1.3.2: the 14 `gen_*` and 3 `gen_dbg_*` methods of the [GenLayer Node API reference](https://github.com/genlayerlabs/genlayer-docs/blob/a171ba9e26f3210f72cc38c4e4e29db06c4fd519/pages/api-references/genlayer-node.mdx), with params, results, errors, the `gen_subscription` notification, the docs examples, and the ops `GET /balance` and `GET /health` responses (`x-ops-endpoints`). |
| `genlayer-studio.openrpc.json` | OpenRPC 1.3.2: the 64 methods Studio `v0.123.6` registers for builders (10 `gen_*`, 35 `sim_*`, 17 `eth_*`, `net_version`, `ping`). The 6 `admin_*` methods and `dev_getPoolStatus` are listed in `x-operator-only-methods`, not specified. |
| `shared.schema.json` | JSON Schema 2020-12 definitions both documents reference: address, 32-byte hash, hex data, hex quantity, base64, decimal string, and the status vocabularies (ABI transaction status, Studio status, vote type, result, resolution action and source, log status, health state). |
| `generate.py` | Builds all of the above. |
| `verify.py` | Re-checks everything offline from the committed files. |
| `PREREG.md` | Method lists, rules, studionet calls, and hypotheses, frozen before any schema was written. |
| `data/` | Inputs: extracted reference text and registry (`extract/`), the 50 docs JSON blocks, the SDK call table, 30 saved studionet exchanges. |
| `results/check-results.json` | Every check result, row by row. |

The node is closed source, so node schemas are only as true as the reference; each node method carries `"x-schema-origin": "from the reference"`. Studio schemas carry `"from code and live responses"`. Every method links to its source line (`x-source`).

The docs page changes most weeks. The generator is the product: rerun it when the page moves.

## Regenerate

```sh
# clones at the pinned commits (blobless clones are enough; about 30 MB in all)
mkdir -p /tmp/src && cd /tmp/src
git clone --filter=blob:none https://github.com/genlayerlabs/genlayer-docs docs
git clone --filter=blob:none https://github.com/genlayerlabs/genlayer-studio studio
git clone --filter=blob:none https://github.com/genlayerlabs/genlayer-js js
git clone --filter=blob:none https://github.com/genlayerlabs/genlayer-py py
cd -   # back to resources/openrpc
python3 -I generate.py all --src /tmp/src     # extract from git, then build
python3 -I scripts/probe_studionet.py         # optional: refresh the 30 read-only studionet calls
python3 -I verify.py --write                  # record the new results
```

`generate.py extract` reads files with `git show <pinned commit>:<path>`, so the clones can sit on any branch. To follow a newer docs commit, change `PINS` in `generate.py`. `generate.py build` uses only `data/` and needs no network.

Every hand-made decision lives in one of four tables in `generate.py`: `NODE_RESULT_OVERRIDES` (9 results the reference gives as prose or a sketch), `NODE_FIELD_OVERRIDES` (vocabularies and formats written in prose next to a field), `STUDIO_PARAM_OVERRIDES` and `studio_results()` (what a `dict` or `str` annotation holds, read from `endpoints.py`). Everything else is parsed: method names from the headings, fields from the bullet lists and tables, types from the `(type, required)` notes, examples from the fenced `json` blocks. The build fails if an override matches nothing, or if the SDK call table and the SDK sources disagree.

## Verify

```sh
python3 -I verify.py
```

Standard library only. It passes from a clean `git archive` of this folder. Last run:

```
S   structure ............ PASS (node 17 methods, studio 64 methods, 35 refs resolved)
NC3 determinism .......... PASS
NC1 renamed field fails .. PASS
NC2 extra field closed/open PASS
X   independent check .... PASS 161/161 validations agree with jsonschema 4.26.0; OpenRPC meta-schema errors: 0 and 0
C1  docs examples ........ 41/50 validate
C2  SDK calls ............ 54/64 fit
C3  studionet responses .. 30/30 validate (0 transactions sent) PASS
H1  supported (8 gen_/sim_ methods the SDKs call are on no API reference page)
H2  supported (9 of 50 docs examples fail)
VERIFY PASS
```

- **S:** both documents have the OpenRPC 1.3.2 shape, unique method names, and every `$ref` resolves. The method lists equal the frozen lists in `PREREG.md`.
- **NC3:** `generate.py build` runs twice from the committed data. Both outputs are byte-identical, and equal to the committed files.
- **NC1 / NC2:** a renamed field fails. An extra field fails where the schema is closed (node result) and passes where it is open (a GenVM log entry, a Studio result).
- **X:** if the `jsonschema` package is installed, every validation is repeated with it (Draft 2020-12), and both documents are checked against the OpenRPC meta-schema (`@open-rpc/meta-schema` 1.14.9, Apache-2.0, in `data/third-party/`). Without the package this line says "skipped" and nothing else changes.
- **C1, C2, C3:** below. A failing C1 or C2 row is a finding, not a broken check. `verify.py` passes when every control passes, C3 is clean, and every row equals `results/check-results.json`.

## What disagrees

### The docs examples against the lists printed next to them (C1: 9 of 50 fail)

| Docs line | Method | What fails |
|---|---|---|
| 71, 190 | `gen_call` responses | No `syncedBlock`, which "Response Fields" lists. |
| 128, 168 | `gen_call` read and write requests | Send `"gas"`, which is not a `gen_call` parameter. |
| 190 | `gen_call` response with messages | `messages[].data` is cut short with `...`, so it is not hex. |
| 257 | `gen_getContractSchema` "Returns" | The block is tagged `json` but has `//` comments and a trailing comma. With those removed, it validates. |
| 292 | `gen_getContractSchema` response | `get_storage` has no `payable`, which the sketch above it shows on every method. Studio leaves it out too, on view methods. |
| 1617 | `gen_dbg_traceTransaction` response | `return_data` ends in `...`, so it is not hex. |
| 1965, 1986 | `GET /health` examples | Leave out `network`, `node_version`, `protocol_version` and `genvm_version`. They are listed as always present. |

### Node and Studio: same method name, different contract

| Method | Node (reference) | Studio v0.123.6 (code and studionet) |
|---|---|---|
| `gen_call` | `[{type, from, to, data, blockNumber?, status?, value?, leader_public_data?}]`. Returns an object: `data`, `leaderPublicData`, `status`, `stdout`, `stderr`, `logs`, `events`, `messages`, `nondetDisagreementCallNo`, `syncedBlock`. | Same request object, but Studio also reads `transaction_hash_variant`, `sim_config` and `fees`. Returns a bare hex string with no `0x` and no result-code byte (studionet call 19 returned `"49"`). |
| `gen_getContractSchema` | `[{code: <base64 source>}]` | `[<contract address>]`: the schema of a deployed contract. |
| `gen_getContractCode` | `[{address, blockNumber?, status?}]` | `[<address>]` |
| `gen_getTransactionStatus` | `[{txId}]` → `{status: "Finalized", statusCode: 7}` | `[<hash>]` → `"FINALIZED"`. `[{txId}]` → `{status: "FINALIZED", statusCode: 7}`. Same codes, different names: Studio's 11 upper-case names are not the 14 ABI names. |
| `gen_getTransactionLifecycle` | 12 fields, including `executionGeneration` | 11 fields. No `executionGeneration`. |

Only on the node: `gen_getContractState`, `gen_getTransactionReceipt`, `gen_getTransactionData`, `gen_getLogs`, `gen_syncing`, `gen_estimateGas`, `gen_protocolVersion`, `gen_subscribe`, `gen_unsubscribe`, and the 3 `gen_dbg_*` methods. Studionet answers `-32601 Method not found` for `gen_dbg_traceTransaction`, `gen_getTransactionReceipt` and `gen_syncing` (calls 28 to 30).

Only on Studio: `gen_getContractNonce`, `gen_getContractSchemaForCode`, `gen_getStudioTransactionByHash`, `gen_getTransactionStatusDetails`, `gen_estimateLatestAppealCharge`, and all `sim_*` methods.

### The SDKs against the documents (C2: 10 of 64 checked calls do not fit)

- **Both SDKs** put `transaction_hash_variant` into every `gen_call` (genlayer-js `src/contracts/actions.ts:258`, genlayer-py `genlayer_py/contracts/actions.py:126`), whatever the chain. The node reference has no such parameter; its selector is `status`.
- **genlayer-js** puts `fees` into `gen_call` when it simulates or estimates a write (`actions.ts:325`, `:607`). This is also not a node parameter. It then reads `genvm_result.fee_accounting` from the result, which the node reference does not list either.
- **Both SDKs** call `gen_dbg_traceTransaction` on any chain (genlayer-js `src/transactions/actions.ts:584`, genlayer-py `genlayer_py/transactions/actions.py:844`). Studio does not register it, and on a node it is off by default.
- **genlayer-py** calls `sim_call` and `sim_estimateTransactionFees` with no Studio check (`actions.py:647`, `:1028`, `:1041`). Neither method exists on a node.
- **genlayer-js** declares `sim_getTransactionsForAddress` with a second `filter` parameter (`src/types/clients.ts:43`). Studio registers one parameter, and its binder answers `Too many parameters provided` to two.
- From reading the code, not machine-checked: genlayer-py `read_contract` returns `"0x" + result` (`actions.py:130`). That works with Studio's string result, but not with the object a node returns.

### Methods the SDKs call that no API reference page mentions (H1)

`gen_estimateLatestAppealCharge`, `gen_getContractSchemaForCode`, `sim_cancelTransaction`, `sim_estimateTransactionFees`, `sim_fundAccount`, `sim_getConsensusContract`, `sim_getFeeConfig`, `sim_getTransactionsForAddress`. "Mentions" means anywhere under `pages/api-references/` at docs `a171ba9`. The SDKs also call `eth_getTransactionCount`, but that is a standard Ethereum method.

### Studio's own annotations against what it returns

`eth_getBalance` is annotated `int` but returns a hex string (`"0x0"` on studionet). `gen_getContractCode` is annotated `dict` but returns a base64 string. `sim_getFinalityWindowTime` is annotated `dict` but returns an integer (`30`). `sim_setFinalityWindowTime` is annotated `dict` but returns nothing. The Studio document uses what the code returns, and keeps each annotation in `x-python-annotation`.

### One more, from studionet

The reference's `gen_getContractSchema` example contract declares `py-genlayer:test`. Sent to studionet's `gen_getContractSchemaForCode` (call 18), GenVM v0.4.0-rc1 refuses it with "`:test` runner used in non-debug mode, this is not allowed".

## Deviations from the plan

- The plan counted 34 `sim_*` registrations. The registry has 35 (`sim_updateTransactionStatus` was not counted), so 71 in all.
- The Studio document also specifies the 17 `eth_*` methods, `net_version` and `ping` that Studio registers itself, because the SDKs call them. On the node, `eth_*` is proxied to the chain and stays outside the document.

## Sources

| Source | Pin |
|---|---|
| genlayer-docs | [`a171ba9e26f3210f72cc38c4e4e29db06c4fd519`](https://github.com/genlayerlabs/genlayer-docs/tree/a171ba9e26f3210f72cc38c4e4e29db06c4fd519): `pages/api-references/genlayer-node.mdx` (sha256 in `data/extract/node-reference.json`; text reused under the repository's CC-BY-4.0/MIT terms) |
| genlayer-studio | [`v0.123.6`](https://github.com/genlayerlabs/genlayer-studio/tree/v0.123.6) = `2d782770d8380fbfa7cb035c07d39228bd2c3bfe`: `backend/protocol_rpc/rpc_methods.py`, `endpoints.py`, `rpc_endpoint_manager.py`, `exceptions.py`, `backend/database_handler/models.py`, `transactions_processor.py` (MIT) |
| genlayer-js | [`v2.2.0`](https://github.com/genlayerlabs/genlayer-js/tree/v2.2.0) = `87ddb682946f09e8824774d293e1c12796012ce7`: `src/` |
| genlayer-py | [`38dc2bec7d739f546f25a9b9d31959dc5c61b435`](https://github.com/genlayerlabs/genlayer-py/tree/38dc2bec7d739f546f25a9b9d31959dc5c61b435): `genlayer_py/` |
| studionet | `https://studio.genlayer.com/api`, 30 read-only calls on 5 Dec 2026, 0 transactions (`data/studionet-responses.json`, each with its UTC time) |
| OpenRPC meta-schema | `@open-rpc/meta-schema` 1.14.9 (npm, Apache-2.0) |

## For the GenLayer docs team

These files are free to take into the docs repository (MIT for the tooling). Two direct uses: render a "try it" panel from `genlayer-node.openrpc.json`, and run `verify.py`'s C1 check in docs CI, so an example that drifts from its field list fails the build. The 9 C1 rows above are the current drift.
