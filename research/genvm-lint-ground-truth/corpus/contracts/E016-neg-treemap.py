# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str
    m: TreeMap[str, str]

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        self.m["k" + str(len(self.m))] = "v"
        self.state = str(len(self.m))

    @gl.public.view
    def get(self) -> str:
        return self.state
