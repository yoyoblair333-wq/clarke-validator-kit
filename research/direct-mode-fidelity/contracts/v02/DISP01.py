# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case DISP01: call an undecorated method"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    def helper(self) -> str:
        self.log = "helper-ran"
        return "helper"

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
