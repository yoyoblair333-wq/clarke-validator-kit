# Pre-registration: GenLayer JSON-RPC as OpenRPC

Written on 5 Dec 2026 before any schema was written and before any studionet call.

## Frozen inputs

| Input | Pin |
|---|---|
| Node reference | `genlayerlabs/genlayer-docs` at `a171ba9e26f3210f72cc38c4e4e29db06c4fd519`, `pages/api-references/genlayer-node.mdx` (3,138 lines, 50 fenced `json` blocks) |
| Studio method registry | `genlayerlabs/genlayer-studio` tag `v0.123.6` (`2d782770d8380fbfa7cb035c07d39228bd2c3bfe`), `backend/protocol_rpc/rpc_methods.py` (71 `@rpc.method` registrations) |
| genlayer-js | tag `v2.2.0` (`87ddb682946f09e8824774d293e1c12796012ce7`), `src/` |
| genlayer-py | `38dc2bec7d739f546f25a9b9d31959dc5c61b435` (main on 5 Dec), `genlayer_py/` |

## Frozen method lists

- **Node document:** the 14 `gen_*` headings under "GenLayer Methods" (`gen_call`, `gen_getContractSchema`, `gen_getContractState`, `gen_getContractCode`, `gen_getTransactionReceipt`, `gen_getTransactionStatus`, `gen_getTransactionLifecycle`, `gen_syncing`, `gen_estimateGas`, `gen_getLogs`, `gen_getTransactionData`, `gen_protocolVersion`, `gen_subscribe`, `gen_unsubscribe`) and the 3 headings under "Debug Methods" (`gen_dbg_ping`, `gen_dbg_trie`, `gen_dbg_traceTransaction`). The ops HTTP endpoints (`GET /balance`, `GET /health`) are not JSON-RPC; their 7 JSON blocks are checked against response schemas kept in an `x-ops-endpoints` extension so that all 50 blocks are checked.
- **Studio document:** every registered `gen_*` (10) and `sim_*` (34) method, plus the Ethereum-compatible methods Studio registers itself (17 `eth_*`, `net_version`, `ping`), because the SDKs call them. The 6 `admin_*` methods and `dev_getPoolStatus` are listed as operator-only in `x-operator-only-methods` and not specified.

## Schema dialect

OpenRPC 1.3.2 documents; every schema is JSON Schema 2020-12. Shared definitions (addresses, 32-byte hashes, hex quantities, hex data, base64, status vocabularies) live in `shared.schema.json`, referenced from both documents.

Rules applied by the generator, decided now:

1. A node parameter or result object is built from the bullet list or table printed next to it. Fields marked `required` or not marked at all are required; fields marked `optional`, `(optional)`, "validator mode only" or "present only when" are optional.
2. Node request objects are closed (`additionalProperties: false`): the reference lists the fields a caller may send. Node result objects are closed where the reference lists their fields, and open where it describes a free-form object (GenVM log entries, event payloads, `kwparams`, `details`).
3. A field described as "hex-encoded with `0x` prefix" or "`0x`-prefixed" must match `^0x[0-9a-fA-F]*$`; a field described only as "hex" or "hex string" accepts an optional `0x`.
4. Studio parameter schemas come from the Python annotations of the registered handler (parameters with a FastAPI `Depends` default are not user parameters; parameters with a default are optional). Studio result schemas come from the return annotation, refined by the code that builds the value and by the saved studionet responses; Studio result objects are open (`additionalProperties` allowed), because they are taken from code and samples, not from a closed list.

## Frozen studionet calls (read-only, 0 transactions)

30 calls to `https://studio.genlayer.com/api`, all reads: `ping`, `eth_chainId`, `net_version`, `eth_blockNumber`, `eth_gasPrice`, `eth_maxPriorityFeePerGas`, `eth_syncing`, `eth_getBalance`, `eth_getTransactionCount`, `eth_getCode`, `eth_getBlockByNumber`, `sim_getFeeConfig`, `sim_getFinalityWindowTime`, `sim_countValidators`, `gen_getContractCode`, `gen_getContractSchema`, `gen_getContractNonce`, `gen_getContractSchemaForCode`, `gen_call` (type `read`, `get_job_count`), `gen_getTransactionStatus` (string form and object form), `gen_getTransactionStatusDetails`, `gen_getTransactionLifecycle`, `gen_estimateLatestAppealCharge`, `gen_getStudioTransactionByHash`, `eth_getTransactionByHash`, `sim_lintContract`, and three node methods Studio does not register (`gen_dbg_traceTransaction`, `gen_getTransactionReceipt`, `gen_syncing`) to record its answer. No `sim_fundAccount`, no `eth_sendRawTransaction`, no `sim_call`, no other write. The contract and transaction read are public objects this kit created earlier (`contracts/translation-escrow`).

## Checks

- **C1 docs examples:** each of the 50 `json` blocks is parsed and checked: requests against the method's params (by position), responses against its result or its declared errors, the notification against the subscription schema, ops responses against the ops schemas. A block that is not strict JSON is a failure and is then checked again after removing comments and trailing commas.
- **C2 SDK calls:** every `method` string genlayer-js v2.2.0 and genlayer-py pass to a JSON-RPC request is listed with its file and line; each must exist in the document of the network the SDK sends it to, and the params the SDK builds must fit that method's schema. Wallet methods (`wallet_*`, `personal_sign`, `eth_requestAccounts`, `eth_accounts`, `eth_sendTransaction`, `eth_signTransaction`) go to the user's wallet, not to a GenLayer endpoint, and are listed but not checked.
- **C3 studionet:** each saved response validates against the Studio document (result schema, or declared error code).

## Negative controls

- NC1: a docs example with one field renamed must fail validation.
- NC2: a response with an extra unknown field must pass where the schema allows additional properties and fail where it does not.
- NC3: the generator run twice on the same inputs gives byte-identical output.

## Hypotheses

- **H1:** at least 2 methods the SDKs call are in no published API reference (pre-check: `gen_getContractSchemaForCode`, `gen_estimateLatestAppealCharge`). "Published API reference" means any page under `pages/api-references/` of the pinned docs commit.
- **H2:** at least 3 of the 50 docs examples do not validate against the parameter and result lists written next to them.
