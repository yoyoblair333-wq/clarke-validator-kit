from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B32 import C_B32


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B32(client, addr)
    print(CalldataAddress, cast)
    c.read_method(0)  # PLANT-a
