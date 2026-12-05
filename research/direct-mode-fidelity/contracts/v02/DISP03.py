# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case DISP03: view method that writes storage, called as a read"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.view
    def peek(self) -> int:
        self.n = u256(self.n + 1)
        return int(self.n)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
