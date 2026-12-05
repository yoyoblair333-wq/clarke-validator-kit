# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case STO02: return the TreeMap object"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str
    k: TreeMap[str, u64]

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> dict:
        self.k["a"] = u64(1)
        self.k["b"] = u64(2)
        return self.k

    @gl.public.view
    def dump(self) -> str:
        return "|".join(f"{a}={b}" for a, b in self.k.items())
