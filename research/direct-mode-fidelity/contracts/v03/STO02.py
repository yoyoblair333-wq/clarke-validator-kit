# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case STO02: return the TreeMap object"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str
    k: TreeMap[str, u64]

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> dict:
        self.k["a"] = u64(1)
        self.k["b"] = u64(2)
        return self.k

    @gl.public.view
    def dump(self) -> str:
        return "|".join(f"{a}={b}" for a, b in self.k.items())
