# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: EXC_TEXT. CPython's own error wording is stored; it changes between Python versions.
from genlayer import *


class Parse(gl.Contract):
    last_error: str

    def __init__(self):
        self.last_error = ""

    @gl.public.write
    def parse(self, s: str) -> int:
        try:
            return int(s)
        except ValueError as e:
            self.last_error = str(e)                         # hazard: interpreter-owned text
            return -1
