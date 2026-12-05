# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case CTL05: DynArray append"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str
    a: DynArray[u64]

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> list:
        for x in (3, 4, 5):
            self.a.append(u64(x))
        return [len(self.a), sum(int(x) for x in self.a)]

    @gl.public.view
    def dump(self) -> str:
        return ",".join(str(x) for x in self.a)
