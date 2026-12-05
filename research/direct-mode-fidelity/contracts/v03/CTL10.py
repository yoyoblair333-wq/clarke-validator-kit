# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case CTL10: big integer echo"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self, x: int) -> int:
        self.log = str(x)
        return x

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
