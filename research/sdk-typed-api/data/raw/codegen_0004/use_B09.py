from typing import Any, cast
from eth_typing import ChecksumAddress
from genlayer_py.client.genlayer_client import GenLayerClient
from genlayer_py.types import CalldataAddress
from gen_B09 import C_B09


def use(client: GenLayerClient, addr: ChecksumAddress) -> None:
    c = C_B09(client, addr)
    print(CalldataAddress, cast)
