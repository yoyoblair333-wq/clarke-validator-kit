# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case MSG01: emit_transfer more than the contract holds"""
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
        gl.contract.get_at(Address("0x" + "de" * 20)).emit_transfer(value=u256(10 ** 18))
        self.log = "sent"
        return "sent"

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
