# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case DISP01: call an undecorated method"""
import genlayer as gl
from genlayer import *


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    def helper(self) -> str:
        self.log = "helper-ran"
        return "helper"

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
