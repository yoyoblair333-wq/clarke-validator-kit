from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B31 import C_B31


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B31(client, addr)
    print(CalldataAddress, cast)
