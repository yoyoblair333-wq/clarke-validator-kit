# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
import genlayer as gl
from genlayer import *

class R(gl.contract.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> None:
        gl.contract.get_at(Address("0x" + "de" * 20)).emit_transfer(value=u256(1))

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
