# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case STO01: dataclass in storage"""
from genlayer import *
import dataclasses
@allow_storage
@dataclasses.dataclass
class P:
    x: u64
    s: str


class Case(gl.Contract):
    n: u256
    log: str
    p: P

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> str:
        self.p = P(x=u64(3), s="q")
        return f"{self.p.x}{self.p.s}"

    @gl.public.view
    def dump(self) -> str:
        return f"{self.p.x}|{self.p.s}"
