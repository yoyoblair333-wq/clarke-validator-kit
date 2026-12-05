# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case FLT03: transcendental functions as text"""
import genlayer as gl
from genlayer import *
import math


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> str:
        xs = [math.exp(1.1), math.sin(0.5), math.log(3.7), math.sqrt(2.0), math.atan2(1.0, 3.0), 1.7 ** 0.3]
        return "|".join(repr(x) for x in xs)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
