# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case REC02: limit raised, recursion 100000 deep"""
import genlayer as gl
from genlayer import *
import sys
def _down(k):
    return 0 if k == 0 else 1 + _down(k - 1)


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> int:
        sys.setrecursionlimit(200000)
        return _down(100000)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
