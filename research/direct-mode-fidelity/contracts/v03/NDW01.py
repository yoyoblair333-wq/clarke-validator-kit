# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
"""Direct Mode fidelity suite, case NDW01: body of a pinned file"""
import genlayer as gl
from genlayer import *
URL = 'https://raw.githubusercontent.com/genlayerlabs/genvm/abb71bf891695b737e6a4f5211f4740a3b25543d/LICENSE'
import hashlib


class Case(gl.contract.Contract):
    n: u256
    log: str

    def __init__(self):
        self.n = u256(0)
        self.log = ""

    @gl.public.write
    def run(self) -> str:
        def leader():
            r = gl.nondet.web.get(URL)
            return hashlib.sha256(r.body).hexdigest()
        return gl.vm.run_nondet(leader, lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n) + "|" + self.log
