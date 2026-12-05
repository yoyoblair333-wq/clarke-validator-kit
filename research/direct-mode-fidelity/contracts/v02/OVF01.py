# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case OVF01: store u256(2**256)"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> None:
        self.n = u256(2 ** 256)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
