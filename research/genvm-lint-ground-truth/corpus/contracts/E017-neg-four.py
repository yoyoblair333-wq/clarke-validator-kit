# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from typing import Literal
from genlayer import *


class C(gl.Contract):
    state: str
    a: Array[u8, Literal[4]]

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        self.a[1] = u8(7)
        self.state = str(self.a[1])

    @gl.public.view
    def get(self) -> str:
        return self.state
