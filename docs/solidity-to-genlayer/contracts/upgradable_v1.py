# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, pattern 28: native upgrades, version 1."""
from genlayer import *


class Registry(gl.Contract):
    # --8<-- [start:p28-v1]
    note: str  # storage layout: keep this field first in every later version

    def __init__(self, note: str):
        self.note = note
        root = gl.storage.Root.get()
        root.upgraders.get().append(gl.message.sender_address)  # who may replace the code

    @gl.public.write
    def upgrade(self, new_code: bytes) -> None:
        code = gl.storage.Root.get().code.get()
        code.truncate()        # fails for anyone who is not an upgrader
        code.extend(new_code)

    @gl.public.view
    def version(self) -> str:
        return "v1"
    # --8<-- [end:p28-v1]

    @gl.public.view
    def get_note(self) -> str:
        return self.note
