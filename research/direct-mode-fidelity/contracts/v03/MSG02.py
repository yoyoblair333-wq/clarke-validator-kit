# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case MSG02: emit a message inside a nondet block"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> str:
        def leader():
            gl.contract.get_at(Address("0x" + "de" * 20)).emit(on="finalized").ping(1)
            return "emitted"
        return gl.vm.run_nondet(leader, lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
