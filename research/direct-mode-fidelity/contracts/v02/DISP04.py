# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case DISP04: call a @gl.private method"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.private
    def secret(self) -> str:
        self.log = "secret-ran"
        return "secret"

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
