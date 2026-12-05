# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        def inner() -> int:
            return 1
        def outer() -> int:
            return gl.eq_principle.strict_eq(inner) + 1
        self.state = str(gl.eq_principle.strict_eq(outer))

    @gl.public.view
    def get(self) -> str:
        return self.state
