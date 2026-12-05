# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case NDL02: type of a JSON-looking reply without response_format"""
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
        def leader():
            return type(gl.nondet.exec_prompt('Reply with exactly {"a": 1} and nothing else.')).__name__
        return gl.vm.run_nondet(leader, lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
