# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        def f() -> bool:
            gl.get_contract_at(gl.message.contract_address).emit(on="accepted").ping()
            return True
        self.state = str(gl.eq_principle.strict_eq(f))

    @gl.public.write
    def ping(self) -> None:
        self.state = "pinged"

    @gl.public.view
    def get(self) -> str:
        return self.state
