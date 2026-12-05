"""Fixed client corpus A (correct, typical genlayer-py usage).

Type-checked only; never executed. Uses only names present in genlayer-py
0.19.2, 0.20.0rc1 and main @ 38dc2be.
"""

from genlayer_py import create_account, create_client
from genlayer_py.abi import calldata
from genlayer_py.chains import studionet
from genlayer_py.exceptions import GenLayerError
from genlayer_py.types import CalldataAddress, ContractSchema, GenLayerTransaction


def deploy_and_use(code: str) -> int:
    account = create_account()
    client = create_client(chain=studionet, account=account)
    tx_id = client.deploy_contract(code=code, args=[1])
    receipt: GenLayerTransaction = client.wait_for_transaction_receipt(
        transaction_hash=tx_id, wait_until="decided", retries=5
    )
    address = receipt.get("recipient") or receipt.get("to_address")
    if address is None:
        raise RuntimeError("no contract address in receipt")
    schema: ContractSchema = client.get_contract_schema(address=address)
    methods = sorted(schema["methods"])
    value = client.read_contract(address=address, function_name="get", args=[])
    write_id = client.write_contract(address=address, function_name="set", args=[42])
    final = client.wait_for_transaction_receipt(
        transaction_hash=write_id, wait_until="finalized"
    )
    outcome = final.get("result_name") or ""
    blob = calldata.encode({"n": 1, "who": CalldataAddress(address), "tags": ["a"]})
    text: str = calldata.to_str(calldata.decode(blob))
    try:
        client.read_contract(address=address, function_name="missing")
    except GenLayerError as exc:
        text += str(exc)
    if isinstance(value, int):
        return value + len(methods) + len(text) + len(outcome)
    return len(methods) + len(outcome)
