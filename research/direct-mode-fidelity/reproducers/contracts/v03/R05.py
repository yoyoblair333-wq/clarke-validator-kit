# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
import genlayer as gl
from genlayer import *
def d(k):
    return 0 if k == 0 else 1 + d(k - 1)

class R(gl.contract.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> int:
        return d(5000)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
