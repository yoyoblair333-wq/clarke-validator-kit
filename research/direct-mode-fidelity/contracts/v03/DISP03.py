# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case DISP03: view method that writes storage, called as a read"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.view
    def peek(self) -> int:
        self.n = u256(self.n + 1)
        return int(self.n)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
