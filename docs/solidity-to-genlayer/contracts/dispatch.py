# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 09, 11, 13, 17-20: constructor, callers, access control, call surface, value."""
import functools

from genlayer import *


# --8<-- [start:p13-modifier]
def only_owner(fn):
    @functools.wraps(fn)  # copies the public marker set by @gl.public.write
    def wrapper(self, *args, **kwargs):
        if gl.message.sender_address != self.owner:
            raise gl.vm.UserError("caller is not the owner")
        return fn(self, *args, **kwargs)
    return wrapper


def only_owner_without_wraps(fn):
    def wrapper(self, *args, **kwargs):  # the public marker is lost
        if gl.message.sender_address != self.owner:
            raise gl.vm.UserError("caller is not the owner")
        return fn(self, *args, **kwargs)
    return wrapper
# --8<-- [end:p13-modifier]


class Dispatch(gl.Contract):
    owner: Address
    fee_bps: u256
    touches: u256
    deposits: TreeMap[Address, u256]
    balance_seen_after_send: u256

    # --8<-- [start:p09-ctor]
    def __init__(self, fee_bps: u256):
        self.owner = gl.message.sender_address
        self.fee_bps = fee_bps
    # --8<-- [end:p09-ctor]

    # --8<-- [start:p11-sender]
    @gl.public.view
    def whoami(self) -> str:
        return gl.message.sender_address.as_hex

    @gl.public.view
    def is_owner(self) -> bool:
        return gl.message.sender_address == self.owner

    @gl.public.view
    def is_owner_by_string(self, owner_hex: str) -> bool:
        return gl.message.sender_address == owner_hex  # an Address never equals a str
    # --8<-- [end:p11-sender]

    # --8<-- [start:p13-use]
    @only_owner
    @gl.public.write
    def set_fee(self, fee_bps: u256) -> None:
        self.fee_bps = fee_bps

    @only_owner_without_wraps
    @gl.public.write
    def set_fee_broken(self, fee_bps: u256) -> None:
        self.fee_bps = fee_bps
    # --8<-- [end:p13-use]

    @gl.public.view
    def get_fee(self) -> int:
        return self.fee_bps

    # --8<-- [start:p17-view]
    @gl.public.view
    def get_touches(self) -> int:
        return self.touches

    @gl.public.view
    def touch_in_view(self) -> int:
        self.touches += 1  # a write inside a view
        return self.touches
    # --8<-- [end:p17-view]

    # --8<-- [start:p18-private]
    def _fee_for(self, amount: int) -> int:  # no decorator: internal
        return amount * self.fee_bps // 10_000

    @gl.public.view
    def quote(self, amount: u256) -> int:
        return amount - self._fee_for(amount)
    # --8<-- [end:p18-private]

    # --8<-- [start:p19-payable]
    @gl.public.write.payable
    def deposit(self) -> None:
        who = gl.message.sender_address
        self.deposits[who] = self.deposits.get(who, u256(0)) + gl.message.value

    @gl.public.write
    def register(self) -> None:  # not payable
        pass

    @gl.public.view
    def contract_balance(self) -> int:
        return self.balance
    # --8<-- [end:p19-payable]

    @gl.public.view
    def deposit_of(self, who: Address) -> int:
        return self.deposits.get(who, u256(0))

    # --8<-- [start:p20-send]
    @gl.public.write
    def withdraw(self, amount: u256) -> None:
        who = gl.message.sender_address
        held = self.deposits.get(who, u256(0))
        if amount > held:
            raise gl.vm.UserError("insufficient deposit")
        self.deposits[who] = held - amount  # effects first, as in Solidity
        gl.get_contract_at(who).emit_transfer(value=amount)
        self.balance_seen_after_send = self.balance  # still the old balance
    # --8<-- [end:p20-send]

    @gl.public.view
    def get_balance_seen_after_send(self) -> int:
        return self.balance_seen_after_send
