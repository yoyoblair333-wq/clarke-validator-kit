# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""GLSim conformance probe: constructor raises (studionet flavour)"""
from genlayer import *


class BadCtor(gl.Contract):
    v: str

    def __init__(self, v: str):
        raise gl.vm.UserError("conformance-ctor-error")

    @gl.public.view
    def get(self) -> str:
        return self.v
