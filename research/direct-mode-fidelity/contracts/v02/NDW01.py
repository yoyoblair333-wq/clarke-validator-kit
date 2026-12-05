# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Direct Mode fidelity suite, case NDW01: body of a pinned file"""
from genlayer import *
URL = 'https://raw.githubusercontent.com/genlayerlabs/genvm/abb71bf891695b737e6a4f5211f4740a3b25543d/LICENSE'
import hashlib


class Case(gl.Contract):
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
