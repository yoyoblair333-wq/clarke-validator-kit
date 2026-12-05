# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""DemoVault v2 (patched: only the owner can add): the contract whose source glsourcify checks in the demonstrations.

Deterministic only: no web access, no LLM calls.
"""
import typing

from genlayer import *


class DemoVault(gl.Contract):
    owner: Address
    label: str
    limit: u256
    total: u256

    def __init__(self, owner: str, label: str, limit: int):
        # The owner is passed as a hex string and stored as an Address.
        self.owner = Address(owner)
        self.label = label
        self.limit = u256(limit)
        self.total = u256(0)

    @gl.public.write
    def add(self, amount: int) -> None:
        if gl.message.sender_address != self.owner:
            raise gl.vm.UserError("only the owner can add")
        if amount <= 0:
            raise gl.vm.UserError("amount must be positive")
        if int(self.total) + amount > int(self.limit):
            raise gl.vm.UserError(f"limit {int(self.limit)} reached")
        self.total = u256(int(self.total) + amount)

    @gl.public.view
    def describe(self) -> dict[str, typing.Any]:
        return {
            "owner": self.owner.as_hex,
            "label": self.label,
            "limit": int(self.limit),
            "total": int(self.total),
        }
