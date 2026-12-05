from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B03 import C_B03


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B03(client, addr)
    print(CalldataAddress, cast)
    c.show_content(0)  # PLANT-a
