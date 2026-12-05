# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""GLSim conformance probe: Box (studionet flavour, v0.2 runner API)"""
from genlayer import *


class Box(gl.Contract):
    v: str

    def __init__(self, v: str):
        self.v = v

    @gl.public.view
    def get(self) -> str:
        return self.v

    @gl.public.write
    def set(self, v: str) -> None:
        self.v = v

    @gl.public.write
    def fail_user(self) -> None:
        self.v = "dirty"
        raise gl.vm.UserError("conformance-user-error")

    @gl.public.write
    def fail_py(self) -> None:
        self.v = "dirty"
        raise ValueError("conformance-python-error")

    @gl.public.write
    def nd(self) -> None:
        self.v = gl.eq_principle.strict_eq(lambda: "nd-same")

    @gl.public.write
    def ping(self, target: str, v: str) -> None:
        gl.get_contract_at(Address(target)).emit(on="accepted").set(v)
