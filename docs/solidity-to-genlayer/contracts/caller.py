# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 12, 26, 27: the contract that calls."""
from genlayer import *


# --8<-- [start:p26-interface]
@gl.contract_interface
class CalleeInterface:
    class View:
        def get_hits(self) -> int: ...

    class Write:
        def hit(self) -> None: ...
        def fail(self) -> None: ...
# --8<-- [end:p26-interface]


class Caller(gl.Contract):
    target: Address
    pokes: u256
    log: str

    def __init__(self, target: Address):
        self.target = target

    # --8<-- [start:p26-view]
    @gl.public.view
    def callee_hits(self) -> int:
        return CalleeInterface(self.target).view().get_hits()  # runs now, read-only
    # --8<-- [end:p26-view]

    @gl.public.view
    def callee_sees(self) -> dict:
        return gl.get_contract_at(self.target).view().who_called_view()

    # --8<-- [start:p27-emit]
    @gl.public.write
    def poke(self, make_it_fail: bool) -> None:
        callee = CalleeInterface(self.target)
        before = callee.view().get_hits()
        if make_it_fail:
            returned = callee.emit().fail()  # queued; runs later as its own transaction
        else:
            returned = callee.emit().hit()
        after = callee.view().get_hits()     # unchanged: the callee has not run yet
        self.pokes += 1
        self.log = f"before={before} after={after} returned={returned!r}"
    # --8<-- [end:p27-emit]

    @gl.public.view
    def get_log(self) -> dict:
        return {"pokes": self.pokes, "log": self.log}
