# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

import asyncio
from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        async def f():
            return 7
        self.state = str(asyncio.run(f()))

    @gl.public.view
    def get(self) -> str:
        return self.state
