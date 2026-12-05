# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, pattern 20: paying out native tokens to an account (amendment A4)."""
from genlayer import *


# --8<-- [start:p20-iface]
@gl.evm.contract_interface
class _Account:  # an account (EOA) lives on the chain layer: reach it as an EVM address
    class View:
        pass

    class Write:
        pass
# --8<-- [end:p20-iface]


class Vault(gl.Contract):
    deposits: TreeMap[Address, u256]
    balance_seen_after_send: u256

    def __init__(self):
        pass

    @gl.public.write.payable
    def deposit(self) -> None:
        who = gl.message.sender_address
        self.deposits[who] = self.deposits.get(who, u256(0)) + gl.message.value

    # --8<-- [start:p20-send]
    @gl.public.write
    def withdraw(self, amount: u256) -> None:
        who = gl.message.sender_address
        held = self.deposits.get(who, u256(0))
        if amount > held:
            raise gl.vm.UserError("insufficient deposit")
        self.deposits[who] = held - amount  # effects first, as in Solidity
        _Account(who).emit_transfer(value=amount)  # queued; paid out after finalization
        self.balance_seen_after_send = self.balance
    # --8<-- [end:p20-send]

    @gl.public.view
    def contract_balance(self) -> int:
        return self.balance

    @gl.public.view
    def get_balance_seen_after_send(self) -> int:
        return self.balance_seen_after_send

    @gl.public.view
    def deposit_of(self, who: Address) -> int:
        return self.deposits.get(who, u256(0))
