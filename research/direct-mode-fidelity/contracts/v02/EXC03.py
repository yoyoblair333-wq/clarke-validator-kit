# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case EXC03: custom Exception subclass"""
from genlayer import *
class DmfError(Exception):
    pass


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> None:
        raise DmfError("dmf-custom")

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
