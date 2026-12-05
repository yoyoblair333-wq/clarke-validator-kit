# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case RET05: return a plain object"""
from genlayer import *
class Box:
    def __init__(self, v):
        self.v = v


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> object:
        return Box(1)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
