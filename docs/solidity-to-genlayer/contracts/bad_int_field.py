# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, pattern 01 (counter-example): a storage field typed as plain `int`."""
from genlayer import *


class BadIntField(gl.Contract):
    # --8<-- [start:p01-bad]
    total: int  # refused: storage needs a sized integer (u256, i64, ...) or bigint
    # --8<-- [end:p01-bad]

    def __init__(self):
        self.total = 0

    @gl.public.view
    def get_total(self) -> int:
        return self.total
