# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
# Minimal reproducer: SET_ORDER. The stored tag list follows set iteration order, which follows str hash().
from genlayer import *


class SetOrder(gl.Contract):
    tags: str

    def __init__(self):
        self.tags = ""

    @gl.public.write
    def add(self, words: list[str]) -> str:
        uniq = set(w.strip().lower() for w in words)      # hazard: order of str members depends on the hash function
        self.tags = ",".join(uniq)
        return self.tags

    @gl.public.write
    def add_safe(self, words: list[str]) -> str:
        uniq = sorted(set(w.strip().lower() for w in words))   # fix: impose an order before it can escape
        self.tags = ",".join(uniq)
        return self.tags
