# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Fixed twin: the write happens after run_nondet returns"""
from genlayer import *

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> None:
        def leader():
            return 1
        r = gl.vm.run_nondet(leader, lambda _r: True)
        self.n = u256(r)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
