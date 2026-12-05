# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case NDL03: exec_prompt outside any nondet block"""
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
        return gl.nondet.exec_prompt("Reply with exactly the word hello and nothing else.")

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
