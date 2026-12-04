# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: OBJECT_ID / DEFAULT_REPR. Memory addresses leak into results.
from genlayer import *


class Ident(gl.Contract):
    note: str

    def __init__(self):
        self.note = ""

    @gl.public.write
    def remember(self, text: str) -> str:
        marker = object()
        self.note = f"{text}#{id(marker) % 100000}"        # hazard: id() is an address
        return repr(marker)                                  # hazard: <object object at 0x...>
