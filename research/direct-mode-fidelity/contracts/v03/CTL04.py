# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case CTL04: u256 storage arithmetic"""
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
        self.n = u256(self.n + 41)
        self.n = u256(self.n * 3)
        return int(self.n)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
