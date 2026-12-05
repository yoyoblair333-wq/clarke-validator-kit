# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 14-16: require and revert, rollback, try/catch."""
from genlayer import *


class Errors(gl.Contract):
    balance_left: u256
    audit: DynArray[str]

    def __init__(self):
        self.balance_left = u256(100)

    # --8<-- [start:p14-require]
    @gl.public.write
    def withdraw(self, amount: u256) -> None:
        if amount > self.balance_left:
            raise gl.vm.UserError("insufficient balance")  # like require(cond, "msg")
        self.balance_left -= amount

    @gl.public.write
    def withdraw_with_assert(self, amount: u256) -> None:
        assert amount <= self.balance_left, "insufficient balance"  # the text does not reach the caller
        self.balance_left -= amount
    # --8<-- [end:p14-require]

    # --8<-- [start:p15-revert]
    @gl.public.write
    def write_then_revert(self) -> None:
        self.balance_left = u256(0)
        self.audit.append("drained")
        raise gl.vm.UserError("rolled back")  # both writes above are discarded
    # --8<-- [end:p15-revert]

    # --8<-- [start:p16-trycatch]
    @gl.public.write
    def write_then_catch(self) -> None:
        try:
            self.balance_left = u256(1)  # written before the failure...
            self._risky()
        except gl.vm.UserError:
            self.audit.append("caught")  # ...and still there after the except

    def _risky(self) -> None:
        raise gl.vm.UserError("inner failure")
    # --8<-- [end:p16-trycatch]

    @gl.public.view
    def state(self) -> str:
        return str(self.balance_left) + "|" + ",".join(self.audit)
