# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from dataclasses import dataclass
from genlayer import *


@allow_storage
@dataclass
class P:
    x: u256


class C(gl.Contract):
    state: str
    p: P

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        self.state = "ok"

    @gl.public.view
    def get(self) -> str:
        return self.state
