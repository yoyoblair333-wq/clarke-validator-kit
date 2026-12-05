# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case DEP01: float storage field"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str
    f: float

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
