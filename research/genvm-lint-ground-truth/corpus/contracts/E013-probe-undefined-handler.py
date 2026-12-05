# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class C(gl.Contract):
    state: str

    def __init__(self):
        self.state = "init"

    @gl.public.write
    def run(self) -> None:
        self.state = "ok"

    @gl.public.write
    def __handle_undefined_method__(self, method_name: str, args: list, kwargs: dict) -> None:
        self.state = "fallback:" + method_name

    @gl.public.view
    def get(self) -> str:
        return self.state
