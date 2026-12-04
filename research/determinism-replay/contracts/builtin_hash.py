# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: BUILTIN_HASH. hash() is salted on standard CPython and FNV-32 inside GenVM.
import hashlib

from genlayer import *


class Bucket(gl.Contract):
    last: u256

    def __init__(self):
        self.last = u256(0)

    @gl.public.write
    def bucket(self, name: str) -> int:
        b = hash(name) % 16                                # hazard
        self.last = u256(b)
        return b

    @gl.public.write
    def bucket_safe(self, name: str) -> int:
        b = hashlib.sha256(name.encode()).digest()[0] % 16  # fix: a specified hash
        self.last = u256(b)
        return b
