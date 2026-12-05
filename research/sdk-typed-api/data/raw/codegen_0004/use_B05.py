from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B05 import C_B05


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B05(client, addr)
    print(CalldataAddress, cast)
    c.show_github_profiles(0)  # PLANT-a
