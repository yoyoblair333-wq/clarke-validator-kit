# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
import genlayer as gl
from genlayer import *
import sys

class R(gl.contract.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> str:
        return sys.platform

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
