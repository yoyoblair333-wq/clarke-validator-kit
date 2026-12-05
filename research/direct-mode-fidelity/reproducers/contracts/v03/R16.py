# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
import genlayer as gl
from genlayer import *

class R(gl.contract.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> str:
        return gl.vm.run_nondet(lambda: type(gl.nondet.exec_prompt('Reply with exactly the number 7 and nothing else.')).__name__, lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
