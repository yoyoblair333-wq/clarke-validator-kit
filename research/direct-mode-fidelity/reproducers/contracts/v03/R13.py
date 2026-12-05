# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
import genlayer as gl
from genlayer import *
URL = 'https://raw.githubusercontent.com/genlayerlabs/genvm/abb71bf891695b737e6a4f5211f4740a3b25543d/LICENSE'
import hashlib

class R(gl.contract.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> str:
        return gl.vm.run_nondet(lambda: hashlib.sha256(gl.nondet.web.render(URL, mode='text').encode()).hexdigest(), lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
