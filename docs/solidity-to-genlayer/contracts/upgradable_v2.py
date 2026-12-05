# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, pattern 28: native upgrades, version 2 (installed over version 1)."""
from genlayer import *


class Registry(gl.Contract):
    # --8<-- [start:p28-v2]
    note: str        # same first field as v1, so the stored value is read back unchanged
    edits: u256      # new fields go after the old ones

    def __init__(self, note: str):  # not run by an upgrade
        self.note = note

    @gl.public.write
    def upgrade(self, new_code: bytes) -> None:
        code = gl.storage.Root.get().code.get()
        code.truncate()
        code.extend(new_code)

    @gl.public.view
    def version(self) -> str:
        return "v2"
    # --8<-- [end:p28-v2]

    @gl.public.view
    def get_note(self) -> str:
        return self.note

    @gl.public.view
    def get_edits(self) -> int:
        return self.edits
