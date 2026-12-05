# { "Depends": "py-genlayer:latest" }
"""GLSim conformance probe: constructor raises (GLSim flavour)"""
import genlayer as gl
from genlayer import *


class BadCtor(gl.contract.Contract):
    v: str

    def __init__(self, v: str):
        raise gl.vm.UserError("conformance-ctor-error")

    @gl.public.view
    def get(self) -> str:
        return self.v
