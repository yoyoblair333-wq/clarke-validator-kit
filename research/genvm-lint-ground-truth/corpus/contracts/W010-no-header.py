
from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        self.state = "ok"

    @gl.public.view
    def get(self) -> str:
        return self.state
