# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case ROLL03: TreeMap insert then UserError"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str
    k: TreeMap[str, str]

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> None:
        self.k["paid"] = "yes"
        raise gl.vm.UserError("dmf-rollback-map")

    @gl.public.view
    def dump(self) -> str:
        return "|".join(f"{a}={b}" for a, b in self.k.items())
