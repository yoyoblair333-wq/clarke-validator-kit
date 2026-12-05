# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case FLT03: transcendental functions as text"""
from genlayer import *
import math


class Case(gl.Contract):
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
