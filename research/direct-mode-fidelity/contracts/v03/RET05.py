# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case RET05: return a plain object"""
import genlayer as gl
from genlayer import *
class Box:
    def __init__(self, v):
        self.v = v


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> object:
        return Box(1)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
