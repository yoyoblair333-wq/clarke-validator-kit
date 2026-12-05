# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""MigrationProbe: the smallest contract that shows the genlayer-py 0.19.2 -> 0.20.0rc1 calldata changes.

  set_blob / get_blob   store and return raw bytes (shows what type `read_contract` hands back)
  type_of               returns the Python type name the contract received (shows how an argument
                        was encoded on the wire)
Deterministic only: no web access, no LLM calls.
"""
import typing

from genlayer import *


class MigrationProbe(gl.Contract):
    blob: bytes
    note: str

    def __init__(self, note: str):
        self.note = note
        self.blob = b""

    @gl.public.write
    def set_blob(self, b: bytes) -> None:
        self.blob = b

    @gl.public.view
    def get_blob(self) -> bytes:
        return self.blob

    @gl.public.view
    def get_note(self) -> str:
        return self.note

    @gl.public.view
    def type_of(self, x: typing.Any) -> str:
        return type(x).__name__
