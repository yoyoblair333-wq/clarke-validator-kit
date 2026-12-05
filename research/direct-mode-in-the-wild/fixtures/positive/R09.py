# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Positive form of R09: a non-payable write method reads message.value"""
from genlayer import *

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> int:
        return int(gl.message.value)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
