# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Fixed twin: hashlib instead of hash()"""
from genlayer import *
import hashlib

class R(gl.Contract):
    n: u256

    def __init__(self):
        pass

    @gl.public.write
    def f(self) -> str:
        return hashlib.sha256(b"a").hexdigest()

    @gl.public.view
    def dump(self) -> str:
        return str(self.n)
