from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B02 import C_B02


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B02(client, addr)
    print(CalldataAddress, cast)
    c.show_github_profile(0)  # PLANT-a
