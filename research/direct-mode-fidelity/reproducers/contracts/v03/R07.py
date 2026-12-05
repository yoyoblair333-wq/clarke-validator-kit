# { "Depends": "py-genlayer:1zr6nqk597d97kg0dyxg0shhrykx5v02zjgnyrajapy4wlqvfvwh" }
import genlayer as gl
from genlayer import *
import datetime
import time

class R(gl.contract.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> bool:
        return abs(time.time() - datetime.datetime.now().timestamp()) < 5

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
