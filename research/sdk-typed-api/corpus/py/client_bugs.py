"""Fixed client corpus B: 12 planted misuses, one per line tagged BUG-NN.

Type-checked only; never executed. A checker "catches" BUG-NN when it reports
an error on the tagged line.
"""

from eth_typing import ChecksumAddress, HexStr

from genlayer_py import create_account, create_client
from genlayer_py.abi import calldata
from genlayer_py.chains import studionet
from genlayer_py.types import CalldataAddress


def misuse(code: str, addr: ChecksumAddress, tx: HexStr, who: CalldataAddress) -> None:
    account = create_account()
    client = create_client(chain=studionet, account=account)
    client.read_contract(address=addr, function_name=42)  # BUG-01
    client.write_contract(address=addr, function_name="set", args="42")  # BUG-02
    client.wait_for_transaction_receipt(transaction_hash=tx, wait_until="accepted")  # BUG-03
    create_client(chain="studionet")  # BUG-04
    create_account(account_private_key=12345)  # BUG-05
    calldata.encode(1.5)  # BUG-06
    client.deploy_contract(code=code, leader_only="yes")  # BUG-07
    as_text: str = client.read_contract(address=addr, function_name="get")  # BUG-08
    receipt = client.wait_for_transaction_receipt(transaction_hash=tx)
    receipt["no_such_field"]  # BUG-09
    client.get_contract_schema(address=addr, extra=1)  # BUG-10
    client.read_contrat(address=addr, function_name="get")  # BUG-11
    client.write_contract(address=addr, function_name="set", value="1 GEN")  # BUG-12
    print(as_text, who.as_hex)
