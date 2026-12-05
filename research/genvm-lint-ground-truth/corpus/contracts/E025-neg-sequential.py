# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        a = gl.eq_principle.strict_eq(lambda: 1)
        b = gl.eq_principle.strict_eq(lambda: 2)
        self.state = str(a + b)

    @gl.public.view
    def get(self) -> str:
        return self.state
