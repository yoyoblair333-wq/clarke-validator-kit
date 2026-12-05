# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


CHILD_CODE = """
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Market(gl.Contract):
    question: str
    owner: Address

    def __init__(self, question: str, owner: str):
        self.question = question
        self.owner = Address(owner)

    @gl.public.view
    def get_question(self) -> str:
        return self.question
"""


class MarketFactory(gl.Contract):
    markets: DynArray[Address]

    def __init__(self):
        pass

    @gl.public.write
    def create_market(self, question: str) -> None:
        child_address = gl.deploy_contract(
            code=CHILD_CODE.encode("utf-8"),
            args=[question, gl.message.sender_address.as_hex],
            salt_nonce=u256(len(self.markets) + 1),
            on="accepted",
        )
        self.markets.append(child_address)

    @gl.public.view
    def get_markets(self) -> list[str]:
        return [address.as_hex for address in self.markets]
