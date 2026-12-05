# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case REC01: recursion 5000 deep at the default limit"""
from genlayer import *
def _down(k):
    return 0 if k == 0 else 1 + _down(k - 1)


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> int:
        return _down(5000)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
