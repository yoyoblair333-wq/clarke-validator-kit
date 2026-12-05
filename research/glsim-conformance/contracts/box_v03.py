# { "Depends": "py-genlayer:latest" }
"""GLSim conformance probe: Box (GLSim flavour, v0.3 runner API)"""
import genlayer as gl
from genlayer import *


class Box(gl.contract.Contract):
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
        gl.contract.get_at(Address(target)).emit(on="decided").set(v)
