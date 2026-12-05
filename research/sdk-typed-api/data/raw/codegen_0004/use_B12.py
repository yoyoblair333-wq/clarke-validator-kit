from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B12 import C_B12


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B12(client, addr)
    print(CalldataAddress, cast)
    c.get_balance('', 0)  # PLANT-a
    c.get_balance(0)  # PLANT-b
