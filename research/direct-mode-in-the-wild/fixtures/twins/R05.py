# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Fixed twin: the recursion is a loop"""
from genlayer import *
def d(k):
    t = 0
    for _ in range(k):
        t += 1
    return t

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> int:
        return d(5000)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
