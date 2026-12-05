# genlayer-py 0.20 Migration

`genlayer-py` 0.20.0rc1 (1 Dec 2026) changes the calldata layer and removes the Asimov preset. This page lists every change that can break code written for 0.19.2, with a before/after snippet for each. Every snippet was run against Studionet on both versions.

> **Warning.** 0.20.0rc1 is a release candidate. The `main` branch already contains further breaking changes (see [Coming after rc.1](#coming-after-rc1)). Re-check this page against the final 0.20.0 release notes.

## Versions

| | Version | Notes |
|:--|:--|:--|
| Last stable | `0.19.2` | Already has the `testnet_clarke` preset, consensus v0.6 fees, the `""` method key and the new fee callKey sentinel. |
| Release candidate | `0.20.0rc1` | Install with `pip install genlayer-py==0.20.0rc1` (pip skips release candidates unless pinned). |
| Unreleased | `main` @ `38dc2be` | Client composes `Web3`; slotted dataclasses. Not on PyPI yet. |

Upgrading from 0.19.2 does **not** involve the fee-estimation, fee-sentinel or `"method"` → `""` key changes: those commits shipped in the 0.19 line. If you are on 0.18 or older, upgrade to 0.19.2 first and follow the [Consensus v0.6 migration](/developers/consensus-v06-migration).

## Checklist

- [ ] [The Asimov testnet preset is gone](#the-asimov-testnet-preset-is-gone)
- [ ] [calldata.encode, decode and to_str take their first argument positionally](#calldataencode-decode-and-to_str-take-their-first-argument-positionally)
- [ ] [Decoded bytes are bytes, not memoryview](#decoded-bytes-are-bytes-not-memoryview)
- [ ] [bytearray and memoryview arguments are sent as bytes](#bytearray-and-memoryview-arguments-are-sent-as-bytes)
- [ ] [ContractMethod is a TypedDict](#contractmethod-is-a-typeddict)
- [ ] [Calldata errors have new classes and messages](#calldata-errors-have-new-classes-and-messages)
- [ ] [A missing account raises GenLayerError, not AttributeError](#a-missing-account-raises-genlayererror-not-attributeerror)
- [ ] [An RPC reply without result raises GenLayerError, not KeyError](#an-rpc-reply-without-result-raises-genlayererror-not-keyerror)

In the snippets, `client`, `account`, `address` (a deployed contract) and `chain` (a preset such as `studionet`) come from your own setup, as in [Create a client](/api-references/genlayer-py#create-a-client).

## The Asimov testnet preset is gone

**Affects:** Code that imports `testnet_asimov` from `genlayer_py` or `genlayer_py.chains`.

`genlayer_py.chains.testnet_asimov` (the module and the name) was removed. Use `testnet_bradbury` or `testnet_clarke`. Both are chain ID 4221 and differ only in their contract addresses, so pick the deployment you mean explicitly. `testnet_clarke` is already in 0.19.2, so you can switch before upgrading.

Before (runs on 0.19.2):

```python
from genlayer_py.chains import testnet_asimov
print({"chain_id": testnet_asimov.id, "name": testnet_asimov.name})
```

On 0.20.0rc1 this raises `ImportError: cannot import name 'testnet_asimov' from 'genlayer_py.chains'`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
from genlayer_py.chains import testnet_bradbury, testnet_clarke
assert testnet_bradbury.id == testnet_clarke.id == 4221
print({"bradbury": testnet_bradbury.name, "clarke": testnet_clarke.name,
        "clarke_consensus_main": testnet_clarke.consensus_main_contract["address"]})
```

API diff entries: `genlayer_py.chains`, `genlayer_py.chains.testnet_asimov`, `genlayer_py.testnet_asimov`.

## `calldata.encode`, `decode` and `to_str` take their first argument positionally

**Affects:** Code that calls `encode(x=...)`, `decode(mem0=...)` or `to_str(d=...)`.

The calldata module was replaced by the copy vendored from GenVM's `genlayer-py-std`. Its first parameters are positional-only. Pass the value positionally; that also works on 0.19.2. `encode` gains a keyword-only `default=` hook and `decode` a keyword-only `memview2bytes=`.

Before (runs on 0.19.2):

```python
from genlayer_py.abi import calldata
blob = calldata.encode(x={"n": 1})
value = calldata.decode(mem0=blob)
text = calldata.to_str(d=value)
print({"hex": blob.hex(), "text": text})
```

On 0.20.0rc1 this raises `TypeError: encode() got some positional-only arguments passed as keyword arguments: 'x'`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
from genlayer_py.abi import calldata
blob = calldata.encode({"n": 1})
value = calldata.decode(blob)
text = calldata.to_str(value)
print({"hex": blob.hex(), "text": text})
```

API diff entries: `genlayer_py.abi.calldata.decode`, `genlayer_py.abi.calldata.decoder.decode`, `genlayer_py.abi.calldata.encode`, `genlayer_py.abi.calldata.encoder.encode`, `genlayer_py.abi.calldata.string.to_str`, `genlayer_py.abi.calldata.to_str`.

## Decoded bytes are `bytes`, not `memoryview`

**Affects:** Code that reads a `bytes` value (from `read_contract`, a receipt or `calldata.decode`) and uses `memoryview` methods such as `.tobytes()` or `.cast()`.

Every bytes value that comes out of calldata decoding is now a plain `bytes` object. `bytes(result)` gives the same answer on both versions.

Before (runs on 0.19.2):

```python
result = client.read_contract(address=address, function_name="get_blob", args=[])
print({"type": type(result).__name__, "hex": result.tobytes().hex()})
```

On 0.20.0rc1 this raises `AttributeError: 'bytes' object has no attribute 'tobytes'`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
result = client.read_contract(address=address, function_name="get_blob", args=[])
print({"type": type(result).__name__, "hex": bytes(result).hex()})
```

## `bytearray` and `memoryview` arguments are sent as bytes

**Affects:** Code that passes a `bytearray` or `memoryview` as a contract argument.

0.19.2 encoded these as a list of integers, so a contract method typed `bytes` rejected them (the Studionet write listed under [How this page was checked](#how-this-page-was-checked) finished with an error on 0.19.2). 0.20 sends them as bytes. If any contract relied on receiving a list, convert explicitly; `bytes(buf)` or `list(buf)` mean the same thing on both versions.

Before (runs on 0.19.2):

```python
received = client.read_contract(address=address, function_name="type_of", args=[bytearray(b"\x00\x01\xff")])
assert received == "list", f"contract received {received}"
print({"contract_received": received})
```

On 0.20.0rc1 this raises `AssertionError: contract received bytes`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
buf = bytearray(b"\x00\x01\xff")
as_bytes = client.read_contract(address=address, function_name="type_of", args=[bytes(buf)])
as_list = client.read_contract(address=address, function_name="type_of", args=[list(buf)])
assert (as_bytes, as_list) == ("bytes", "list"), (as_bytes, as_list)
print({"bytes(buf)": as_bytes, "list(buf)": as_list})
```

## `ContractMethod` is a `TypedDict`

**Affects:** Code that uses `genlayer_py.types.contracts.ContractMethod` at runtime, for example in `isinstance()`.

`ContractMethod` now extends `ContractMethodBase` as a `TypedDict`, which matches what `get_contract_schema` actually returns (plain dicts). `isinstance()` against a `TypedDict` raises `TypeError`. Check the keys instead; type annotations need no change.

Before (runs on 0.19.2):

```python
from genlayer_py.types.contracts import ContractMethod
schema = client.get_contract_schema(address)
entry = schema["methods"]["get_blob"]
print({"isinstance": isinstance(entry, ContractMethod), "readonly": entry["readonly"]})
```

On 0.20.0rc1 this raises `TypeError: TypedDict does not support instance and class checks`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
schema = client.get_contract_schema(address)
entry = schema["methods"]["get_blob"]
is_method = isinstance(entry, dict) and "readonly" in entry and "ret" in entry
assert is_method and entry["readonly"] is True
print({"is_method": is_method, "readonly": entry["readonly"], "ret": entry["ret"]})
```

API diff entries: `genlayer_py.types.contracts.ContractMethod`.

## Calldata errors have new classes and messages

**Affects:** Code that matches the text of calldata errors, or catches `AssertionError` from `encode`.

Encoding errors are `EncodingError` (a `GenLayerError` and a `TypeError`); decoding errors are `DecodingError` (a `GenLayerError` and a `ValueError`). `except GenLayerError` still works. Messages changed, and encoding a class object now raises `EncodingError` instead of `AssertionError`.

Before (runs on 0.19.2):

```python
from genlayer_py.abi import calldata
from genlayer_py.exceptions import GenLayerError
try:
    calldata.encode(1.5)
    message = None
except GenLayerError as e:
    message = str(e)
assert message == "invalid type <class 'float'>", message
print({"message": message})
```

On 0.20.0rc1 this raises `AssertionError: not calldata encodable 1.5: float`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
from genlayer_py.abi import calldata
from genlayer_py.exceptions import GenLayerError
try:
    calldata.encode(1.5)
    caught = None
except GenLayerError as e:
    caught = type(e).__name__
assert caught is not None
print({"caught": caught})
```

## A missing account raises `GenLayerError`, not `AttributeError`

**Affects:** Code that catches `AttributeError` around `write_contract`, `deploy_contract` or `get_current_nonce` on a client created without an account.

These calls now check for an account first and raise `GenLayerError` with a clear message.

Before (runs on 0.19.2):

```python
from genlayer_py import create_client
bare = create_client(chain=chain)  # no account
try:
    bare.write_contract(address=address, function_name="set_blob", args=[b""])
    caught = None
except AttributeError as e:
    caught = f"AttributeError: {e}"
assert caught is not None
print({"caught": caught})
```

On 0.20.0rc1 this raises `GenLayerError: No account set. Configure the client with an account or pass an account to this function.`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
from genlayer_py import create_client
from genlayer_py.exceptions import GenLayerError
bare = create_client(chain=chain)  # no account
try:
    bare.write_contract(address=address, function_name="set_blob", args=[b""])
    caught = None
except (GenLayerError, AttributeError) as e:
    caught = type(e).__name__
assert caught is not None
print({"caught": caught})
```

## An RPC reply without `result` raises `GenLayerError`, not `KeyError`

**Affects:** Code that catches `KeyError` from client calls to detect a malformed RPC reply.

Twelve call sites now read the reply through `rpc_result()`, which raises `GenLayerError("RPC response has no result")`.

Before (runs on 0.19.2):

```python
from genlayer_py import create_client
c = create_client(chain=chain)
c.provider.make_request = lambda method, params: {"jsonrpc": "2.0", "id": 1}  # simulate a reply with no result
try:
    c.get_contract_schema(address)
    caught = None
except KeyError as e:
    caught = f"KeyError: {e}"
assert caught is not None
print({"caught": caught})
```

On 0.20.0rc1 this raises `GenLayerError: RPC response has no result`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
from genlayer_py import create_client
from genlayer_py.exceptions import GenLayerError
c = create_client(chain=chain)
c.provider.make_request = lambda method, params: {"jsonrpc": "2.0", "id": 1}  # simulate a reply with no result
try:
    c.get_contract_schema(address)
    caught = None
except (GenLayerError, KeyError) as e:
    caught = type(e).__name__
assert caught is not None
print({"caught": caught})
```

## Flagged by the API diff, but not breaking

- `genlayer_py.staking.OperatorPublicKey`: OperatorPublicKey is a type alias: typing.Tuple[int, int] became tuple[int, int]. The *args/**kwargs inspect reports for the old alias belong to typing internals, and calling the old alias raised TypeError ("Type Tuple cannot be instantiated"), so no working code can depend on it. Annotations using OperatorPublicKey are unaffected.
- `client.wait_for_decision`, `client.wait_for_finalization`, `client.wait_for_transaction_receipt`, `transactions.wait_for_decision`, `transactions.wait_for_finalization`, `transactions.wait_for_transaction_receipt`: On main the default changed from 3000 / 10 to None, and None is resolved at call time from genlayer_py.config.transaction_config (still 3000 ms / 10 retries). Effective behaviour is unchanged unless you edit transaction_config, which main now honours.

## Coming after rc.1

These changes are on `main` after the `v0.20.0-rc.1` tag and are not in the 0.20.0rc1 wheel. They were tested by installing `main` at commit `38dc2be`. The fixes below already work on 0.19.2 and 0.20.0rc1.

### The client no longer subclasses web3 `Eth`

**Affects:** Code that calls plain Ethereum methods on the client: `client.get_balance`, `client.block_number`, `client.get_transaction_count`, `client.contract`, `client.get_logs` and the rest of web3's `Eth`.

On `main` (commit `38dc2be`) `GenLayerClient` composes a `Web3` instance instead of inheriting from `Eth`, so 59 inherited members disappear from the client. `client.w3.eth.<method>` works on 0.19.2, 0.20.0rc1 and `main`, so you can switch now.

Before (runs on 0.19.2 and 0.20.0rc1):

```python
print({"balance_wei": int(client.get_balance(account.address)), "block": int(client.block_number)})
```

On `main` this raises `AttributeError: 'GenLayerClient' object has no attribute 'get_balance'`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
eth = client.w3.eth
print({"balance_wei": int(eth.get_balance(account.address)), "block": int(eth.block_number)})
```

API diff entries (60): `genlayer_py.client.genlayer_client`: `GenLayerClient`; `genlayer_py.client.genlayer_client.GenLayerClient`: `account`, `accounts`, `attach_methods`, `blob_base_fee`, `block_id_munger`, `block_number`, `call`, `call_munger`, `chain_id`, `codec`, `contract`, `create_access_list`, `create_access_list_munger`, `default_account`, `default_block`, `estimate_gas`, `estimate_gas_munger`, `fee_history`, `filter`, `filter_munger`, `gas_price`, `generate_gas_price`, `get_balance`, `get_block`, `get_block_munger`, `get_block_number`, `get_block_receipts`, `get_block_transaction_count`, `get_code`, `get_filter_changes`, `get_filter_logs`, `get_logs`, `get_proof`, `get_proof_munger`, `get_raw_transaction`, `get_raw_transaction_by_block`, `get_storage_at`, `get_storage_at_munger`, `get_transaction_by_block`, `get_transaction_count`, `get_transaction_receipt`, `icap_namereg`, `is_async`, `max_priority_fee`, `modify_transaction`, `namereg`, `replace_transaction`, `send_raw_transaction`, `send_transaction`, `send_transaction_munger`, `set_contract_factory`, `set_gas_price_strategy`, `sign`, `sign_munger`, `sign_transaction`, `sign_typed_data`, `simulate_v1`, `syncing`, `uninstall_filter`.

### Chain presets are slotted dataclasses

**Affects:** Code that sets extra attributes on a chain preset object.

On `main` the chain dataclasses use `__slots__`. Existing fields can still be set (`dataclasses.replace` works), but new attributes cannot. Keep your own metadata beside the preset.

Before (runs on 0.19.2 and 0.20.0rc1):

```python
import copy
tagged = copy.copy(chain)
tagged.my_label = "studio"
print({"label": tagged.my_label})
```

On `main` this raises `AttributeError: 'GenLayerChain' object has no attribute 'my_label' and no __dict__ for setting new attributes`

After (runs on 0.19.2, 0.20.0rc1 and `main`):

```python
labels = {chain.id: "studio"}
print({"label": labels[chain.id]})
```

API diff entries: `genlayer_py.types.chain.GenLayerChain.is_studio`.

## New in 0.20.0rc1

- `genlayer_py.abi.calldata` exports `Raw`, `DataclassMixin`, `CalldataEncodable`, `EncodingError`, `DecodingError` and `make_calldata_object`; dataclass instances encode as maps.
- `calldata.to_str` accepts tuples, `bytearray` and `memoryview`.
- `genlayer_py.generate_contract_types` and `genlayer_py.contracts.codegen` generate typed contract reads from a schema.
- `CalldataAddress` is importable from `genlayer_py`. The package ships `py.typed`.

## How this page was checked

- A public-API diff generated with `inspect` and cross-checked against an AST scan of both wheels (each wheel is byte-identical to its git tag).
- Each "before" snippet passed on 0.19.2 and failed on 0.20.0rc1 with the error shown; each "after" snippet passed on 0.19.2, 0.20.0rc1 and `main` @ `38dc2be`.
- Live Studionet runs: the bytearray write finished `FINISHED_WITH_ERROR` on 0.19.2 (tx `0x0919ceaa1e71ac5f6db7eadfcd14421acbf3dfaa67483dddc62078b2a30a7ddb`) and `FINISHED_WITH_RETURN` on 0.20.0rc1 (tx `0x0586c585466fad830541200dbde36d168e39923590571aa3683ef9b714a3b0d4`).
- Evidence, scripts and transaction hashes: [yoyoblair333-wq/clarke-validator-kit/tree/main/docs/genlayer-py-0.20-migration](https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/docs/genlayer-py-0.20-migration).
