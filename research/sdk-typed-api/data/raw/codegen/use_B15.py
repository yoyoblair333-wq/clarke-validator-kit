from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B15 import C_B15


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B15(client, addr)
    print(CalldataAddress, cast)
    c.get_account_storage('', 0)  # PLANT-a
    c.get_account_storage(0)  # PLANT-b
