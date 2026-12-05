# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case CTL05: DynArray append"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str
    a: DynArray[u64]

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> list:
        for x in (3, 4, 5):
            self.a.append(u64(x))
        return [len(self.a), sum(int(x) for x in self.a)]

    @gl.public.view
    def dump(self) -> str:
        return ",".join(str(x) for x in self.a)
