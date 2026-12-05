# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""GLSim probe: one call that succeeds and one that raises, to see how each client reads GLSim's FAILED."""
from genlayer import *


class GlsimProbe(gl.Contract):
    n: u256

    def __init__(self):
        self.n = u256(0)

    @gl.public.write
    def ok(self) -> int:
        self.n = u256(int(self.n) + 1)
        return int(self.n)

    @gl.public.write
    def boom(self) -> int:
        raise gl.vm.UserError("boom")
