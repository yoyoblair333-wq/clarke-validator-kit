from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B17 import C_B17


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B17(client, addr)
    print(CalldataAddress, cast)
    c.get_have_coin(0)  # PLANT-a
