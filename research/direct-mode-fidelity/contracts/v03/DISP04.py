# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case DISP04: call a @gl.private method"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.private
    def secret(self) -> str:
        self.log = "secret-ran"
        return "secret"

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
