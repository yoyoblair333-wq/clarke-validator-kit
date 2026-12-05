# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""B1: a nondet call, a float return and a raise inside a nested leader function are not the method's own code"""
from genlayer import *

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> str:
        self.n = u256(1)
        def leader() -> str:
            if len("x") > 5:
                raise Exception("leader failed")
            return gl.nondet.exec_prompt("say hi", response_format="json").get("a", "")
        def helper():
            return 0.5
        return gl.eq_principle.strict_eq(leader)
