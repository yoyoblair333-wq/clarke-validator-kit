# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str
    xs: DynArray[str]

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        def f() -> bool:
            self.xs.append("a")
            return True
        gl.eq_principle.strict_eq(f)
        self.state = str(len(self.xs))

    @gl.public.view
    def get(self) -> str:
        return self.state
