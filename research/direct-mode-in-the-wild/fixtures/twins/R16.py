# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Fixed twin: response_format='json', which both runtimes parse"""
from genlayer import *

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> str:
        return gl.vm.run_nondet(lambda: type(gl.nondet.exec_prompt('Reply with {"a": 7}.', response_format="json")).__name__, lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
