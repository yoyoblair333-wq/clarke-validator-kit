# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case MSG01: emit_transfer more than the contract holds"""
from genlayer import *


class Case(gl.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> str:
        gl.get_contract_at(Address("0x" + "de" * 20)).emit_transfer(value=u256(10 ** 18))
        self.log = "sent"
        return "sent"

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
