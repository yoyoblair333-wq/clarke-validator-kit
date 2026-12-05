# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case OVF02: u256 arithmetic leaves the range in a return"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> int:
        self.n = u256(2 ** 256 - 1)
        return self.n + 1

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
