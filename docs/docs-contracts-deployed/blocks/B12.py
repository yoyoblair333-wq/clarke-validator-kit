# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


@gl.contract_interface
class Token:
    class View:
        def get_balance_of(self, owner: str) -> int: ...

    class Write:
        pass


class BalanceReader(gl.Contract):
    token: Address
    last_balance: u256

    def __init__(self, token: str):
        self.token = Address(token)
        self.last_balance = u256(0)

    @gl.public.write
    def record_balance(self, owner: str) -> None:
        balance = Token(self.token).view().get_balance_of(owner)
        self.last_balance = u256(balance)

    @gl.public.view
    def get_balance(self, owner: str) -> int:
        return gl.get_contract_at(self.token).view().get_balance_of(owner)
