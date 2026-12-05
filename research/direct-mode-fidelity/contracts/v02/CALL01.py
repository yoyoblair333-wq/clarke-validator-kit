# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case CALL01: 2**256+5 passed to a u256 parameter"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self, x: u256) -> int:
        self.log = str(x)
        return x

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
