# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case STO04: return a stored dataclass"""
import genlayer as gl
from genlayer import *
import dataclasses
@gl.storage.allow
@dataclasses.dataclass
class P:
    x: u64
    s: str


class Case(gl.contract.Contract):
    n: u256
    log: str
    p: P

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> dict:
        self.p = P(x=u64(3), s="q")
        return self.p

    @gl.public.view
    def dump(self) -> str:
        return f"{self.p.x}|{self.p.s}"
