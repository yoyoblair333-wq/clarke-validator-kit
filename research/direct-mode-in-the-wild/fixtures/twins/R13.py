# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Fixed twin: web.get instead of a text-mode render"""
from genlayer import *
URL = 'https://raw.githubusercontent.com/genlayerlabs/genvm/abb71bf891695b737e6a4f5211f4740a3b25543d/LICENSE'

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> int:
        return gl.vm.run_nondet(lambda: gl.nondet.web.get(URL).status, lambda _r: True)

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
